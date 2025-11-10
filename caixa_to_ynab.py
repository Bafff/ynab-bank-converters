#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Конвертер выгрузок Caixa (португальский банк) в формат YNAB
Поддерживает CSV/TSV файлы из Caixadirecta
"""

import csv
import sys
import os
from datetime import datetime
import re
import argparse
import json

def load_category_mapping(config_file='category_mapping.json'):
    """Загрузка маппинга категорий из JSON файла"""
    if not os.path.exists(config_file):
        return None

    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Предупреждение: не удалось загрузить {config_file}: {e}")
        return None

def determine_category(bank_category, payee, category_mapping):
    """
    Определение категории YNAB на основе:
    1. Категории из банка
    2. Правил для payee
    """
    if not category_mapping:
        return ''

    # Сначала проверяем правила по payee (приоритет)
    payee_rules = category_mapping.get('payee_rules', {})
    payee_upper = payee.upper() if payee else ''

    for keyword, ynab_category in payee_rules.items():
        if keyword and keyword.upper() in payee_upper:
            return ynab_category

    # Если не нашли по payee, используем маппинг категории банка
    caixa_categories = category_mapping.get('caixa_categories', {})
    return caixa_categories.get(bank_category, '')

def detect_encoding(file_path):
    """Определение кодировки файла"""
    # Пробуем определить кодировку простым способом
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            f.read()
        return 'utf-8'
    except:
        # Если UTF-8 не работает, вероятно Windows-1252 (стандарт для португальских банков)
        return 'windows-1252'

def parse_caixa_csv(file_path, delimiter=';'):
    """
    Парсинг CSV файла из Caixa

    Формат Caixa:
    - Data mov. ;Data valor ;Descrição ;Débito ;Crédito ;Saldo contabilístico ;Saldo disponível ;Categoria ;
    """
    encoding = detect_encoding(file_path)
    print(f"Обнаружена кодировка: {encoding}")

    transactions = []

    # Попробуем разные кодировки если автоопределение не сработает
    encodings_to_try = [encoding, 'windows-1252', 'iso-8859-1', 'utf-8', 'cp1252']

    for enc in encodings_to_try:
        try:
            with open(file_path, 'r', encoding=enc) as file:
                content = file.read()
                lines = content.split('\n')

                # Найдем строку с заголовками
                header_line = -1
                for i, line in enumerate(lines):
                    if 'Data mov.' in line and 'Data valor' in line and 'Descrição' in line:
                        header_line = i
                        break

                if header_line == -1:
                    print(f"Не найдена строка с заголовками в кодировке {enc}")
                    continue

                # Парсим транзакции
                for line in lines[header_line + 1:]:
                    if not line.strip():
                        continue

                    # Пропускаем итоговую строку с балансом
                    if 'Saldo contabilístico' in line and 'EUR' in line:
                        continue

                    parts = line.split(delimiter)
                    if len(parts) >= 8:
                        date_mov = parts[0].strip()
                        date_val = parts[1].strip()
                        description = parts[2].strip()
                        debit = parts[3].strip()
                        credit = parts[4].strip()
                        balance = parts[5].strip()
                        available = parts[6].strip()
                        category = parts[7].strip()

                        # Пропускаем строки без даты
                        if not date_mov or not re.match(r'\d{2}-\d{2}-\d{4}', date_mov):
                            continue

                        transactions.append({
                            'date_mov': date_mov,
                            'date_val': date_val,
                            'description': description,
                            'debit': debit,
                            'credit': credit,
                            'balance': balance,
                            'available': available,
                            'category': category
                        })

                if transactions:
                    print(f"Успешно прочитано {len(transactions)} транзакций с кодировкой {enc}")
                    return transactions

        except Exception as e:
            print(f"Ошибка при чтении с кодировкой {enc}: {e}")
            continue

    return []

def convert_date(date_str, from_format='%d-%m-%Y', to_format='%m/%d/%Y'):
    """Конвертация формата даты"""
    try:
        date_obj = datetime.strptime(date_str, from_format)
        return date_obj.strftime(to_format)
    except:
        return date_str

def convert_amount(amount_str):
    """Конвертация суммы из португальского формата (запятая как десятичный разделитель)"""
    if not amount_str:
        return ""
    # Удаляем пробелы и заменяем запятую на точку
    amount_str = amount_str.strip().replace('.', '').replace(',', '.')
    try:
        return str(float(amount_str))
    except:
        return ""

def extract_payee_memo(description, category):
    """
    Извлечение Payee и Memo из описания транзакции

    Примеры описаний:
    - COMPRAS C.DEB CRV PIN -> Payee: PIN, Memo: COMPRAS C.DEB CRV
    - TRF MBWAY 919XXX168 -> Payee: MBWAY, Memo: Transfer 919XXX168
    - AGUAS DE GAIA ENTIDAD -> Payee: AGUAS DE GAIA, Memo: ENTIDAD
    """

    # Очистка описания
    description = description.strip()

    # Специальные случаи
    patterns = [
        # Покупки через карту Curve
        (r'COMPRAS C\.DEB CRV (\w+)', lambda m: (m.group(1), 'Card purchase via Curve')),
        (r'CAR WAL CRT DEB CRV (\w+)', lambda m: (m.group(1), 'Card withdrawal via Curve')),

        # Переводы
        (r'TRF MBWAY ([\dXx]+)', lambda m: ('MBWAY', f'Transfer {m.group(1)}')),
        (r'TRF CXDAPP', lambda m: ('Caixa App', 'Transfer via app')),
        (r'TRF (.+)', lambda m: (m.group(1), 'Transfer')),

        # Коммунальные услуги
        (r'AGUAS DE GAIA.*', lambda m: ('Aguas de Gaia', 'Water service')),
        (r'INDAQUA.*', lambda m: ('Indaqua', 'Water service')),
        (r'EDP COMERCIAL.*', lambda m: ('EDP', 'Electricity')),
        (r'NOS Comunicacoes.*', lambda m: ('NOS', 'Telecom/Internet')),

        # Платежи и сборы
        (r'COBRANCA PRESTACAO', lambda m: ('Bank', 'Loan payment')),
        (r'MANUT CONTA.*', lambda m: ('Caixa', 'Account maintenance fee')),
        (r'BX VALOR.*TRANSACCO.*', lambda m: ('Via Verde', 'Toll payment')),

        # Прочее
        (r'COMPRAS C\.DEB (.+)', lambda m: (m.group(1), 'Card purchase')),
        (r'COMPRA (.+)', lambda m: (m.group(1), 'Purchase')),
    ]

    for pattern, extractor in patterns:
        match = re.match(pattern, description, re.IGNORECASE)
        if match:
            payee, memo = extractor(match)
            # Добавляем категорию к memo если она есть и не "Diversos"
            if category and category != 'Diversos':
                memo = f"{memo} - {category}"
            return payee, memo

    # Если паттерн не найден, используем простое разделение
    parts = description.split()
    if len(parts) > 0:
        # Берем последнее слово как Payee, остальное как Memo
        if len(parts) > 2:
            payee = ' '.join(parts[-2:])  # Последние 2 слова
            memo = ' '.join(parts[:-2])
        else:
            payee = description
            memo = category if category and category != 'Diversos' else ''
    else:
        payee = description
        memo = category if category else ''

    return payee, memo

def convert_to_ynab_format(transactions, output_format='inflow_outflow',
                          with_category=False, category_mapping=None,
                          exclude_curve=True):
    """
    Конвертация транзакций в формат YNAB

    output_format: 'inflow_outflow' или 'amount'
    with_category: добавлять колонку Category
    category_mapping: маппинг категорий из JSON файла
    exclude_curve: исключать транзакции через Curve карту (по умолчанию: True)
    """
    ynab_transactions = []
    skipped_curve = 0

    for t in transactions:
        # Исключаем транзакции через Curve карту (если включен фильтр)
        if exclude_curve and ' CRV ' in t['description']:
            skipped_curve += 1
            continue

        date = convert_date(t['date_mov'])
        payee, memo = extract_payee_memo(t['description'], t['category'])

        # Определяем категорию YNAB
        ynab_category = ''
        if with_category and category_mapping:
            ynab_category = determine_category(t['category'], payee, category_mapping)

        if output_format == 'inflow_outflow':
            outflow = convert_amount(t['debit'])
            inflow = convert_amount(t['credit'])

            transaction = {
                'Date': date,
                'Payee': payee,
                'Memo': memo,
                'Outflow': outflow,
                'Inflow': inflow
            }

            # Добавляем Category в конец (если используем)
            if with_category:
                transaction['Category'] = ynab_category

            ynab_transactions.append(transaction)

        else:  # amount format
            # В формате Amount: отрицательные значения для расходов, положительные для доходов
            if t['debit']:
                amount = '-' + convert_amount(t['debit'])
            elif t['credit']:
                amount = convert_amount(t['credit'])
            else:
                amount = ''

            transaction = {
                'Date': date,
                'Payee': payee,
                'Memo': memo,
                'Amount': amount
            }

            # Добавляем Category в конец (если используем)
            if with_category:
                transaction['Category'] = ynab_category

            ynab_transactions.append(transaction)

    # Выводим статистику
    if skipped_curve > 0:
        print(f"🔄 Пропущено транзакций через Curve: {skipped_curve}")

    return ynab_transactions

def save_ynab_csv(transactions, output_file, output_format='inflow_outflow'):
    """Сохранение транзакций в CSV файл формата YNAB"""
    if not transactions:
        print("Предупреждение: нет транзакций для сохранения")
        return

    # Определяем fieldnames динамически из первой транзакции
    fieldnames = list(transactions[0].keys())

    with open(output_file, 'w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(transactions)

def main():
    parser = argparse.ArgumentParser(description='Конвертер выгрузок Caixa в формат YNAB')
    parser.add_argument('input_file', help='Входной файл CSV/TSV из Caixa')
    parser.add_argument('-o', '--output', help='Выходной файл (по умолчанию: input_file_ynab.csv)')
    parser.add_argument('-f', '--format', choices=['inflow_outflow', 'amount'],
                       default='inflow_outflow',
                       help='Формат вывода: inflow_outflow (раздельные колонки) или amount (одна колонка)')
    parser.add_argument('-d', '--delimiter', default=';',
                       help='Разделитель во входном файле (по умолчанию: ;)')
    parser.add_argument('--tsv', action='store_true',
                       help='Входной файл в формате TSV (табуляция как разделитель)')
    parser.add_argument('--with-category', action='store_true',
                       help='Добавить колонку Category с автоматическим маппингом')
    parser.add_argument('--category-config', default='category_mapping.json',
                       help='Файл конфигурации категорий (по умолчанию: category_mapping.json)')

    # Фильтр Curve транзакций - ВКЛЮЧЕНО ПО УМОЛЧАНИЮ
    parser.add_argument('--include-curve', action='store_true',
                       help='НЕ исключать транзакции через Curve карту (по умолчанию: исключаются автоматически)')

    args = parser.parse_args()

    # Определяем разделитель
    if args.tsv:
        delimiter = '\t'
    else:
        delimiter = args.delimiter

    # Определяем имя выходного файла
    if args.output:
        output_file = args.output
    else:
        base_name = os.path.splitext(args.input_file)[0]
        output_file = f"{base_name}_ynab.csv"

    print(f"Обработка файла: {args.input_file}")
    delimiter_name = 'TAB' if delimiter == '\t' else repr(delimiter)
    print(f"Разделитель: {delimiter_name}")

    # Загружаем маппинг категорий если нужно
    category_mapping = None
    if args.with_category:
        category_mapping = load_category_mapping(args.category_config)
        if category_mapping:
            print(f"Загружен маппинг категорий из: {args.category_config}")
        else:
            print(f"Предупреждение: файл {args.category_config} не найден. Категории не будут назначены.")
            print(f"Создайте файл {args.category_config} для автоматического маппинга категорий.")

    # Парсим транзакции
    transactions = parse_caixa_csv(args.input_file, delimiter)

    if not transactions:
        print("Ошибка: не удалось прочитать транзакции из файла")
        sys.exit(1)

    print(f"Найдено транзакций: {len(transactions)}")

    # Конвертируем в формат YNAB
    # Исключаем Curve транзакции (если не указан --include-curve)
    exclude_curve = not args.include_curve

    ynab_transactions = convert_to_ynab_format(
        transactions,
        args.format,
        with_category=args.with_category,
        category_mapping=category_mapping,
        exclude_curve=exclude_curve
    )

    # Сохраняем результат
    save_ynab_csv(ynab_transactions, output_file, args.format)

    print(f"Результат сохранен в: {output_file}")
    print(f"Формат: {args.format}")
    if args.with_category:
        print("✓ Колонка Category добавлена")

        # Показываем статистику по категориям
        categories_used = set()
        for t in ynab_transactions:
            if t.get('Category'):
                categories_used.add(t['Category'])

        if categories_used:
            print(f"Найдено категорий: {len(categories_used)}")
            print("Категории:", ', '.join(sorted(categories_used)))
        else:
            print("⚠ Категории не назначены. Проверьте файл маппинга.")

    # Показываем пример первых транзакций
    print("\nПример первых 3 транзакций:")
    for i, t in enumerate(ynab_transactions[:3], 1):
        print(f"\n{i}. {t}")

if __name__ == '__main__':
    main()