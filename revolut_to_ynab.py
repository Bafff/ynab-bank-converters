#!/usr/bin/env python3
"""
Конвертер выписок Revolut в формат YNAB
Поддерживает все типы транзакций: Card Payment, Transfer, ATM, Deposit, Fee, Card Refund
"""

import csv
import sys
from datetime import datetime
from pathlib import Path


def detect_encoding(file_path):
    """Определяет кодировку файла"""
    encodings = ['utf-8', 'utf-8-sig', 'windows-1252', 'iso-8859-1']

    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                f.read()
            return encoding
        except (UnicodeDecodeError, UnicodeError):
            continue

    return 'utf-8'


def parse_revolut_date(date_str):
    """Конвертирует дату Revolut в формат YNAB (MM/DD/YYYY)"""
    try:
        # Формат Revolut: 2023-04-23 18:18:54
        dt = datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%m/%d/%Y')
    except ValueError:
        print(f"⚠️  Не удалось распарсить дату: {date_str}")
        return date_str


def clean_payee(description, transaction_type):
    """Извлекает понятное имя получателя из описания"""
    # Убираем префиксы для переводов
    prefixes = [
        'Transfer from ',
        'Transfer to ',
        'Payment from ',
        'Payment to ',
    ]

    cleaned = description
    for prefix in prefixes:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
            break

    # Для некоторых типов транзакций используем сам тип
    if transaction_type in ['Fee', 'Deposit', 'ATM']:
        if 'Card Delivery Fee' in description:
            return 'Revolut Card Fee'
        elif 'ATM' in description or transaction_type == 'ATM':
            return 'ATM Withdrawal'
        elif transaction_type == 'Deposit':
            return cleaned if cleaned else 'Deposit'

    return cleaned


def should_skip_transaction(row):
    """Определяет, нужно ли пропустить транзакцию"""
    transaction_type = row['Type']
    state = row['State']
    product = row.get('Product', 'Current')
    description = row.get('Description', '')

    # Пропускаем отменённые транзакции
    if state == 'REVERTED':
        return True, 'REVERTED'

    # Пропускаем все транзакции копилок (Savings)
    if product == 'Savings':
        return True, 'Savings pocket'

    # Пропускаем переводы в/из копилок на основном счёте
    pocket_keywords = ['To pocket', 'Pocket Withdrawal']
    if any(keyword in description for keyword in pocket_keywords):
        return True, 'Pocket transfer'

    # Пропускаем транзакции Curve
    if 'Curve' in description or 'CURVE' in description:
        return True, 'Curve transaction'

    return False, None


def process_revolut_transaction(row):
    """Обрабатывает одну транзакцию Revolut"""
    transaction_type = row['Type']
    state = row['State']

    # Проверяем, нужно ли пропустить
    should_skip, skip_reason = should_skip_transaction(row)
    if should_skip:
        return None

    # Используем Completed Date если есть, иначе Started Date
    date_str = row['Completed Date'] if row['Completed Date'] else row['Started Date']
    date = parse_revolut_date(date_str)

    description = row['Description']
    amount_str = row['Amount']
    fee_str = row['Fee']

    # Парсим суммы
    try:
        amount = float(amount_str)
        fee = float(fee_str) if fee_str else 0.0
    except ValueError:
        print(f"⚠️  Ошибка парсинга суммы: Amount={amount_str}, Fee={fee_str}")
        return None

    # Вычисляем итоговую сумму с учётом комиссии
    total_amount = amount + fee

    # Определяем Payee
    payee = clean_payee(description, transaction_type)

    # Создаём Memo
    memo_parts = []
    if transaction_type != 'Card Payment':
        memo_parts.append(transaction_type)
    if fee != 0:
        memo_parts.append(f'Fee: {abs(fee):.2f}')

    memo = ' - '.join(memo_parts) if memo_parts else ''

    # Определяем Inflow/Outflow
    if total_amount >= 0:
        inflow = f'{total_amount:.2f}'
        outflow = ''
    else:
        inflow = ''
        outflow = f'{abs(total_amount):.2f}'

    return {
        'Date': date,
        'Payee': payee,
        'Memo': memo,
        'Outflow': outflow,
        'Inflow': inflow
    }


def find_full_refund_pairs(rows):
    """Находит пары: Card Payment + полный Card Refund"""
    payments = []
    refunds = []

    for i, row in enumerate(rows):
        if row['Type'] == 'Card Payment':
            payments.append((i, row))
        elif row['Type'] == 'Card Refund':
            refunds.append((i, row))

    skip_indices = set()

    for refund_idx, refund in refunds:
        refund_amount = abs(float(refund['Amount']))
        refund_payee = clean_payee(refund['Description'], 'Card Refund')

        # Ищем соответствующий payment
        for payment_idx, payment in payments:
            if payment_idx in skip_indices:
                continue

            payment_amount = abs(float(payment['Amount']))
            payment_payee = clean_payee(payment['Description'], 'Card Payment')

            # Проверяем совпадение мерчанта и суммы
            if (payment_payee == refund_payee and
                abs(payment_amount - refund_amount) < 0.01):  # Допуск на округление
                skip_indices.add(payment_idx)
                skip_indices.add(refund_idx)
                break

    return skip_indices


def convert_revolut_to_ynab(input_file):
    """Конвертирует файл Revolut CSV в формат YNAB"""
    input_path = Path(input_file)

    if not input_path.exists():
        print(f"❌ Файл не найден: {input_file}")
        return

    # Определяем кодировку
    encoding = detect_encoding(input_file)
    print(f"Обработка файла: {input_path.name}")
    print(f"Обнаружена кодировка: {encoding}")

    # Читаем все строки сначала для анализа
    all_rows = []
    try:
        with open(input_file, 'r', encoding=encoding) as f:
            reader = csv.DictReader(f)
            all_rows = [row for row in reader if row.get('Type')]
    except Exception as e:
        print(f"❌ Ошибка при чтении файла: {e}")
        return

    # Находим полные возвраты
    refund_pairs = find_full_refund_pairs(all_rows)

    # Обрабатываем транзакции
    transactions = []
    skip_stats = {
        'REVERTED': 0,
        'Savings pocket': 0,
        'Pocket transfer': 0,
        'Curve transaction': 0,
        'Full refund pair': 0
    }

    try:
        for i, row in enumerate(all_rows):
            # Пропускаем пары полных возвратов
            if i in refund_pairs:
                skip_stats['Full refund pair'] += 1
                continue

            # Проверяем другие условия пропуска
            should_skip, skip_reason = should_skip_transaction(row)
            if should_skip:
                skip_stats[skip_reason] = skip_stats.get(skip_reason, 0) + 1
                continue

            transaction = process_revolut_transaction(row)
            if transaction:
                transactions.append(transaction)

    except Exception as e:
        print(f"❌ Ошибка при обработке транзакций: {e}")
        return

    if not transactions:
        print("⚠️  Не найдено транзакций для обработки")
        return

    # Создаём имя выходного файла
    output_file = input_path.parent / f"{input_path.stem}_ynab.csv"

    # Записываем результат
    try:
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            fieldnames = ['Date', 'Payee', 'Memo', 'Outflow', 'Inflow']
            writer = csv.DictWriter(f, fieldnames=fieldnames)

            writer.writeheader()
            writer.writerows(transactions)

        print(f"✅ Успешно обработано транзакций: {len(transactions)}")

        # Показываем статистику пропущенных
        total_skipped = sum(skip_stats.values())
        if total_skipped > 0:
            print(f"\n⏭️  Пропущено транзакций: {total_skipped}")
            for reason, count in skip_stats.items():
                if count > 0:
                    print(f"   - {reason}: {count}")

        print(f"\nРезультат сохранен в: {output_file.name}")
        print(f"Формат: YNAB (inflow_outflow)")

        # Показываем примеры
        print("\nПример первых 3 транзакций:")
        for i, trans in enumerate(transactions[:3], 1):
            print(f"\n{i}. {trans}")

    except Exception as e:
        print(f"❌ Ошибка при записи файла: {e}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 revolut_to_ynab.py <revolut_csv_file>")
        print("\nПример:")
        print("  python3 revolut_to_ynab.py account-statement_2023-04-01_2025-10-12_en-us_0aec3a.csv")
        sys.exit(1)

    input_file = sys.argv[1]
    convert_revolut_to_ynab(input_file)


if __name__ == '__main__':
    main()
