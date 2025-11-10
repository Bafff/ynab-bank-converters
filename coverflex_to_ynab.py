#!/usr/bin/env python3
"""
Конвертер транзакций Coverflex в формат YNAB
Читает текстовый файл с транзакциями из Coverflex
"""

import csv
import re
import sys
from datetime import datetime
from pathlib import Path


def parse_transaction_line(line):
    """
    Парсит строку транзакции вида:
    'pingo doce canidelo 02/08/2025 -109,93€'
    'Lisbon Office Visits: Meals top-up 01/10/2025 +250,00€'
    'Meal top-up 26/09/2025 +167,86€'
    """
    # Удаляем лишние пробелы
    line = ' '.join(line.split())

    # Паттерн: название дата сумма
    pattern = r'^(.+?)\s+(\d{2}/\d{2}/\d{4})\s+([-+])([\d.,]+)€$'
    match = re.match(pattern, line)

    if not match:
        return None

    description = match.group(1).strip()
    date_str = match.group(2)
    sign = match.group(3)
    amount_str = match.group(4).replace('.', '').replace(',', '.')

    try:
        amount = float(amount_str)
    except ValueError:
        return None

    # Конвертируем дату из DD/MM/YYYY в MM/DD/YYYY для YNAB
    try:
        date_obj = datetime.strptime(date_str, '%d/%m/%Y')
        ynab_date = date_obj.strftime('%m/%d/%Y')
    except ValueError:
        return None

    # Определяем Payee и Memo
    payee, memo = clean_description(description)

    # Определяем Inflow/Outflow
    if sign == '+':
        inflow = f'{amount:.2f}'
        outflow = ''
    else:
        inflow = ''
        outflow = f'{amount:.2f}'

    return {
        'Date': ynab_date,
        'Payee': payee,
        'Memo': memo,
        'Outflow': outflow,
        'Inflow': inflow
    }


def clean_description(description):
    """Извлекает Payee и Memo из описания"""

    # Top-ups (пополнения бюджетов)
    if 'top-up' in description.lower():
        if ':' in description:
            # "Lisbon Office Visits: Meals top-up" или "Lisbon Office Visits: Public Transportation top-up"
            parts = description.split(':')
            category = parts[0].strip()
            benefit_type = parts[1].replace('top-up', '').strip()

            # Сокращаем длинные названия
            if 'Lisbon Office Visits' in category:
                category = 'Office Benefits'

            return 'Coverflex Top-up', f'{benefit_type} - {category}'
        else:
            # "Meal top-up", "Benefits top-up"
            benefit_type = description.replace('top-up', '').strip()
            return 'Coverflex Top-up', benefit_type

    # Reimbursements (возмещения расходов)
    if 'Reimbursement for' in description:
        # "Reimbursement for Lisbon Office Visits: Meals"
        # "Reimbursement for Expenses Reimbursement (without NIF)"
        reimbursement_detail = description.replace('Reimbursement for ', '')

        if ':' in reimbursement_detail:
            parts = reimbursement_detail.split(':')
            return 'Coverflex Reimbursement', parts[1].strip() if len(parts) > 1 else parts[0].strip()
        else:
            # Упрощаем название
            if 'Expenses Reimbursement' in reimbursement_detail:
                return 'Coverflex Reimbursement', 'Expenses'
            return 'Coverflex Reimbursement', reimbursement_detail

    # Budget changes (изменения бюджета)
    if 'budget change' in description.lower():
        benefit_name = description.replace('- budget change', '').strip()
        return 'Budget Adjustment', benefit_name

    # Обычные покупки - капитализируем и очищаем
    # Удаляем номера в конце (например "lisbon 14/05/2025" может иметь trailing data)
    payee = description.strip()

    # Капитализируем каждое слово
    payee = ' '.join(word.capitalize() for word in payee.split())

    return payee, 'Purchase'


def read_transactions_from_file(file_path):
    """Читает транзакции из текстового файла"""
    try:
        # Пробуем разные кодировки
        for encoding in ['utf-8', 'windows-1252', 'iso-8859-1', 'cp1252']:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue
        else:
            print("❌ Не удалось определить кодировку файла")
            return []
    except FileNotFoundError:
        print(f"❌ Файл не найден: {file_path}")
        return []
    except Exception as e:
        print(f"❌ Ошибка чтения файла: {e}")
        return []

    transactions = []
    lines = content.split('\n')

    for line_num, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue

        # Пропускаем заголовки и служебные строки
        months_2025 = ['october 2025', 'september 2025', 'august 2025', 'july 2025', 'june 2025', 'may 2025',
                       'april 2025', 'march 2025', 'february 2025', 'january 2025']
        months_2024 = ['december 2024', 'november 2024', 'october 2024', 'september 2024', 'august 2024',
                       'july 2024', 'june 2024', 'may 2024', 'april 2024', 'march 2024', 'february 2024', 'january 2024']
        months_2023 = ['december 2023', 'november 2023', 'october 2023', 'september 2023', 'august 2023',
                       'july 2023', 'june 2023', 'may 2023', 'april 2023', 'march 2023', 'february 2023', 'january 2023']

        if any(skip in line.lower() for skip in ['activity', 'filter by'] + months_2025 + months_2024 + months_2023):
            continue

        transaction = parse_transaction_line(line)
        if transaction:
            transactions.append(transaction)
        else:
            # Только для отладки (закомментировано для production)
            # print(f"⚠️  Строка {line_num} не распознана: {line[:50]}...")
            pass

    return transactions


def create_ynab_csv(transactions, output_file):
    """Создаёт CSV файл в формате YNAB"""
    if not transactions:
        print("⚠️  Нет транзакций для записи")
        return False

    try:
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            fieldnames = ['Date', 'Payee', 'Memo', 'Outflow', 'Inflow']
            writer = csv.DictWriter(f, fieldnames=fieldnames)

            writer.writeheader()
            writer.writerows(transactions)

        print(f"✅ Создан файл: {output_file.name}")
        print(f"📊 Всего транзакций: {len(transactions)}")

        # Статистика
        expenses = sum(float(t['Outflow']) for t in transactions if t['Outflow'])
        income = sum(float(t['Inflow']) for t in transactions if t['Inflow'])
        print(f"💸 Расходы: {expenses:.2f}€")
        print(f"💰 Доходы: {income:.2f}€")
        print(f"📈 Баланс: {income - expenses:.2f}€")

        return True

    except Exception as e:
        print(f"❌ Ошибка записи файла: {e}")
        return False


def main():
    """Основная функция"""
    print("=" * 60)
    print("Coverflex → YNAB Converter")
    print("=" * 60)

    if len(sys.argv) < 2:
        print("\nИспользование:")
        print("  python3 coverflex_to_ynab.py <input_file.txt>")
        print("\nПример:")
        print("  python3 coverflex_to_ynab.py coverflex_2025.txt")
        print("\nИнструкция:")
        print("1. Откройте https://my.coverflex.com/_home/activity")
        print("2. Выберите год в фильтре")
        print("3. Выделите все транзакции (Cmd+A / Ctrl+A)")
        print("4. Скопируйте (Cmd+C / Ctrl+C)")
        print("5. Вставьте в текстовый файл и сохраните")
        print("6. Запустите: python3 coverflex_to_ynab.py <файл>")
        return

    input_file = Path(sys.argv[1])

    if not input_file.exists():
        print(f"❌ Файл не найден: {input_file}")
        return

    print(f"\nОбработка файла: {input_file.name}")

    # Читаем транзакции
    transactions = read_transactions_from_file(input_file)

    if not transactions:
        print("⚠️  Не удалось найти транзакции в файле")
        print("\nПроверьте формат данных. Ожидается:")
        print("  pingo doce canidelo 02/08/2025 -109,93€")
        print("  Meal top-up 25/08/2025 +144,97€")
        return

    # Создаём имя выходного файла
    output_file = input_file.parent / f"{input_file.stem}_ynab.csv"

    # Записываем YNAB файл
    if create_ynab_csv(transactions, output_file):
        print(f"\n✅ Файл готов к импорту в YNAB: {output_file}")

        print("\nПример первых 3 транзакций:")
        for i, trans in enumerate(transactions[:3], 1):
            print(f"\n{i}. Date: {trans['Date']}")
            print(f"   Payee: {trans['Payee']}")
            if trans['Memo']:
                print(f"   Memo: {trans['Memo']}")
            if trans['Outflow']:
                print(f"   Outflow: {trans['Outflow']}€")
            if trans['Inflow']:
                print(f"   Inflow: {trans['Inflow']}€")

    print("\n" + "=" * 60)


if __name__ == '__main__':
    main()
