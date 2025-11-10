#!/usr/bin/env python3
"""
Конвертер выписок Wirex в формат YNAB
Исключает транзакции с префиксом CRV* (дубликаты из Curve)
Поддерживает все типы транзакций: Card Payment, Exchange, Fee, Rewards, Money Received
"""

import csv
import sys
from datetime import datetime
from pathlib import Path


def parse_wirex_date(date_str):
    """Конвертирует дату Wirex в формат YNAB (MM/DD/YYYY)"""
    try:
        # Формат Wirex: 01-01-2025 22:50:11
        dt = datetime.strptime(date_str, '%d-%m-%Y %H:%M:%S')
        return dt.strftime('%m/%d/%Y')
    except ValueError:
        print(f"⚠️  Не удалось распарсить дату: {date_str}")
        return date_str


def is_crv_duplicate(description):
    """Проверяет, является ли транзакция дубликатом из Curve (CRV*)"""
    return 'CRV*' in description.upper()


def clean_payee(description, transaction_type):
    """Извлекает понятное имя получателя из описания"""
    # Для Card Payment убираем префикс "Card XXXX : "
    if transaction_type == 'Card Payment':
        if ':' in description:
            parts = description.split(':', 1)
            if len(parts) == 2:
                return parts[1].strip()

    # Для Exchange транзакций
    if transaction_type == 'Exchange':
        if 'Bought' in description:
            # "Bought EUR with USDT" -> "Currency Exchange (Buy EUR)"
            parts = description.split()
            if len(parts) >= 2:
                currency = parts[1]
                return f"Currency Exchange (Buy {currency})"
        elif 'Sold' in description:
            # "Sold USDT for EUR" -> "Currency Exchange (Sell USDT)"
            parts = description.split()
            if len(parts) >= 2:
                currency = parts[1]
                return f"Currency Exchange (Sell {currency})"
        return "Currency Exchange"

    # Для других типов используем описание или тип
    if transaction_type in ['Fee', 'Rewards', 'Money Received']:
        if 'Subscription Fee' in description:
            return 'Wirex Subscription Fee'
        elif 'Cryptoback' in description:
            return 'Wirex Cryptoback Rewards'
        elif 'Crypto Transfer' in description:
            return 'Crypto Transfer'
        return description if description else transaction_type

    return description


def should_include_transaction(row):
    """Определяет, нужно ли включать транзакцию"""
    description = row['Description']
    currency = row['Account Currency']
    transaction_type = row['Transaction Type']

    crypto_currencies = ['WXT', 'USDT', 'BTC', 'ETH', 'XRP', 'LTC', 'TRX', 'DOGE', 'ADA']

    # 1. ВСЕГДА исключаем CRV* транзакции (Curve карта)
    # Это покупки через Curve, которые пользователю не нужны
    if is_crv_duplicate(description):
        return False

    # 2. Оставляем Exchange транзакции (обмены валют)
    if transaction_type == 'Exchange':
        return True

    # 3. Оставляем Bank Transfer и Money Received (переводы)
    if transaction_type in ['Bank Transfer', 'Money Received', 'Crypto Transfer']:
        return True

    # 4. Оставляем ATM Withdrawal
    if 'ATM' in transaction_type or 'Withdrawal' in description:
        return True

    # 5. Оставляем Fee транзакции (комиссии)
    if transaction_type == 'Fee':
        return True

    # 6. Оставляем Card Payment с фиатных валют (EUR и т.д.)
    if transaction_type == 'Card Payment' and currency not in crypto_currencies:
        return True

    # 7. ВАЖНО: Оставляем Card Payment с КРИПТО-счетов (покупки напрямую криптой)
    # Это то, что интересует пользователя
    if transaction_type == 'Card Payment' and currency in crypto_currencies:
        return True

    # 8. Исключаем остальные крипто-транзакции (Rewards, Interest и т.д.)
    if currency in crypto_currencies:
        return False

    return True


def process_wirex_transaction(row):
    """Обрабатывает одну транзакцию Wirex"""
    transaction_type = row['Transaction Type']
    date = parse_wirex_date(row['Completed Date'])
    description = row['Description']
    amount_str = row['Amount']
    currency = row['Account Currency']

    # Парсим сумму
    try:
        amount = float(amount_str)
    except ValueError:
        print(f"⚠️  Ошибка парсинга суммы: {amount_str}")
        return None

    # Определяем Payee
    payee = clean_payee(description, transaction_type)

    # Создаём Memo
    memo_parts = []

    # Добавляем тип транзакции если это не Card Payment
    if transaction_type != 'Card Payment':
        memo_parts.append(transaction_type)

    # Добавляем валюту если не EUR
    if currency != 'EUR':
        memo_parts.append(currency)

    # Для Exchange добавляем детали
    if transaction_type == 'Exchange':
        foreign_amount = row.get('Foreign Amount', '')
        foreign_currency = row.get('Foreign Currency', '')
        if foreign_amount and foreign_currency:
            memo_parts.append(f"{foreign_amount} {foreign_currency}")

    memo = ' - '.join(memo_parts) if memo_parts else ''

    # Определяем Inflow/Outflow
    if amount >= 0:
        inflow = f'{amount:.2f}'
        outflow = ''
    else:
        inflow = ''
        outflow = f'{abs(amount):.2f}'

    return {
        'Date': date,
        'Payee': payee,
        'Memo': memo,
        'Outflow': outflow,
        'Inflow': inflow
    }


def convert_wirex_to_ynab(input_file):
    """Конвертирует файл Wirex CSV в формат YNAB"""
    input_path = Path(input_file)

    if not input_path.exists():
        print(f"❌ Файл не найден: {input_file}")
        return

    print(f"Обработка файла: {input_path.name}")
    print(f"Кодировка: UTF-16-LE")

    # Читаем CSV с кодировкой UTF-16-LE и разделителем ;
    transactions = []
    skipped_crv = 0
    skipped_crypto = 0

    try:
        with open(input_file, 'r', encoding='utf-16-le') as f:
            reader = csv.DictReader(f, delimiter=';')

            for row in reader:
                # Пропускаем пустые строки
                if not row.get('Transaction Type'):
                    continue

                # Проверяем, нужно ли включать транзакцию
                if not should_include_transaction(row):
                    if is_crv_duplicate(row['Description']):
                        skipped_crv += 1
                    else:
                        skipped_crypto += 1
                    continue

                transaction = process_wirex_transaction(row)
                if transaction:
                    transactions.append(transaction)

    except Exception as e:
        print(f"❌ Ошибка при чтении файла: {e}")
        import traceback
        traceback.print_exc()
        return

    if not transactions:
        print("⚠️  Не найдено транзакций для обработки")
        print(f"   Пропущено CRV* транзакций: {skipped_crv}")
        print(f"   Пропущено крипто-транзакций: {skipped_crypto}")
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
        if skipped_crv > 0:
            print(f"🚫 Исключено CRV* транзакций (дубликаты): {skipped_crv}")
        if skipped_crypto > 0:
            print(f"⏭️  Пропущено крипто-транзакций: {skipped_crypto}")
        print(f"Результат сохранен в: {output_file.name}")
        print(f"Формат: YNAB (inflow_outflow)")

        # Показываем примеры
        print("\nПример первых 3 транзакций:")
        for i, trans in enumerate(transactions[:3], 1):
            print(f"\n{i}. {trans}")

    except Exception as e:
        print(f"❌ Ошибка при записи файла: {e}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 wirex_to_ynab.py <wirex_csv_file>")
        print("\nПример:")
        print('  python3 wirex_to_ynab.py "Wirex/Statement_All_accounts_1_1_2025 12_00_00 AM_10_16_2025 11_59_59 PM.csv"')
        print("\nИли для всех файлов в папке Wirex:")
        print('  python3 wirex_to_ynab.py Wirex/*.csv')
        sys.exit(1)

    # Обрабатываем все файлы из командной строки
    for input_file in sys.argv[1:]:
        convert_wirex_to_ynab(input_file)
        print()  # Пустая строка между файлами


if __name__ == '__main__':
    main()
