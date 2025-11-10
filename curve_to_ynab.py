#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Конвертер выгрузок Curve в формат YNAB
Поддерживает CSV файлы из Curve Card
"""

import csv
import sys
import os
from datetime import datetime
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

def load_refunded_originals(exclusions_file='refunded_originals.json'):
    """Загрузка списка оригинальных транзакций для исключения (были возвращены)"""
    if not os.path.exists(exclusions_file):
        return None

    try:
        with open(exclusions_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Предупреждение: не удалось загрузить {exclusions_file}: {e}")
        return None

def should_exclude_transaction(transaction, exclusions):
    """Проверка, нужно ли исключить транзакцию (была возвращена)"""
    if not exclusions:
        return False

    t_date = transaction.get('date', '')
    t_merchant = transaction.get('merchant', '')
    t_amount = transaction.get('amount_funding', '')

    # Приводим к одному формату для сравнения
    try:
        t_amount_float = float(t_amount) if t_amount else 0.0
    except:
        t_amount_float = 0.0

    for exc in exclusions:
        exc_date = exc.get('date', '')
        exc_merchant = exc.get('merchant', '')
        exc_amount_str = exc.get('amount', '')

        try:
            exc_amount_float = float(exc_amount_str)
        except:
            continue

        # Проверяем совпадение: дата, merchant, сумма
        if (t_date == exc_date and
            t_merchant == exc_merchant and
            abs(t_amount_float - exc_amount_float) < 0.01):  # Допуск 1 цент
            return True

    return False

def determine_category(curve_category, payee, category_mapping):
    """
    Определение категории YNAB на основе:
    1. Категории из Curve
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

    # Если не нашли по payee, используем маппинг категории Curve
    curve_categories = category_mapping.get('curve_categories', {})
    return curve_categories.get(curve_category, '')

def deduplicate_transactions(transactions):
    """
    Удаление дубликатов транзакций

    Дубликаты определяются по ключу: дата + merchant + сумма + карта
    Оставляется самая ранняя транзакция по времени

    Returns: (уникальные_транзакции, список_удаленных_дубликатов)
    """
    from collections import defaultdict

    seen = defaultdict(list)
    duplicates_removed = []

    # Группируем по ключу
    for t in transactions:
        key = (
            t['date'],
            t['merchant'],
            t['amount_funding'],
            t['card_last4']
        )
        seen[key].append(t)

    # Оставляем только самую раннюю транзакцию из каждой группы
    unique_transactions = []

    for key, group in seen.items():
        if len(group) > 1:
            # Сортируем по времени
            group_sorted = sorted(group, key=lambda x: x['time'])
            # Оставляем первую (самую раннюю)
            unique_transactions.append(group_sorted[0])
            # Остальные считаем дубликатами
            for dup in group_sorted[1:]:
                duplicates_removed.append({
                    'date': dup['date'],
                    'time': dup['time'],
                    'merchant': dup['merchant'],
                    'amount': dup['amount_funding'],
                    'currency': dup['currency_funding']
                })
        else:
            # Уникальная транзакция
            unique_transactions.append(group[0])

    return unique_transactions, duplicates_removed

def parse_curve_csv(file_path):
    """
    Парсинг CSV файла из Curve

    Формат Curve:
    Export Format, Date (YYYY-MM-DD as UTC), Time (HH:MM:SS), Merchant,
    Txn Amount (Funding Card), Txn Currency (Funding Card),
    Txn Amount (Foreign Spend), Txn Currency (Foreign Spend),
    Card Name, Card Last 4 Digits, Type, Category, Notes
    """
    transactions = []

    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            # Используем DictReader для автоматического парсинга заголовков
            reader = csv.DictReader(file)

            # Очистка заголовков от лишних пробелов
            reader.fieldnames = [name.strip() for name in reader.fieldnames]

            for row in reader:
                # Пропускаем пустые строки
                if not row.get('Date (YYYY-MM-DD as UTC)'):
                    continue

                # Убираем кавычки из значений
                merchant = row.get('Merchant', '').strip().strip('"')

                transactions.append({
                    'date': row.get('Date (YYYY-MM-DD as UTC)', '').strip(),
                    'time': row.get('Time (HH:MM:SS)', '').strip(),
                    'merchant': merchant,
                    'amount_funding': row.get('Txn Amount (Funding Card)', '').strip(),
                    'currency_funding': row.get('Txn Currency (Funding Card)', '').strip(),
                    'amount_foreign': row.get('Txn Amount (Foreign Spend)', '').strip(),
                    'currency_foreign': row.get('Txn Currency (Foreign Spend)', '').strip(),
                    'card_name': row.get('Card Name', '').strip(),
                    'card_last4': row.get('Card Last 4 Digits', '').strip(),
                    'type': row.get('Type', '').strip(),
                    'category': row.get('Category', '').strip(),
                    'notes': row.get('Notes', '').strip()
                })

        print(f"Успешно прочитано {len(transactions)} транзакций")
        return transactions

    except Exception as e:
        print(f"Ошибка при чтении файла: {e}")
        return []

def convert_date(date_str, from_format='%Y-%m-%d', to_format='%m/%d/%Y'):
    """Конвертация формата даты"""
    try:
        date_obj = datetime.strptime(date_str, from_format)
        return date_obj.strftime(to_format)
    except:
        return date_str

def is_curve_cash(merchant):
    """Проверка, является ли транзакция Curve Cash (возврат наличных)"""
    return merchant.startswith('Curve Cash:')

def is_curve_points(currency):
    """Проверка, является ли транзакция в Curve Points"""
    return currency == 'CPT'

def extract_payee_memo(merchant, category, currency, amount_foreign, currency_foreign):
    """
    Извлечение Payee и Memo

    - Для Curve Cash: убираем префикс и помечаем как возврат
    - Для обычных: используем merchant как payee
    - В memo добавляем категорию и инфо о валюте
    """
    # Обработка Curve Cash
    if is_curve_cash(merchant):
        actual_merchant = merchant.replace('Curve Cash: ', '')
        payee = actual_merchant
        memo = 'Cash back'
        if category and category != 'General':
            memo = f"{memo} - {category}"
        return payee, memo

    # Обычная транзакция
    payee = merchant
    memo_parts = []

    # Добавляем категорию если она есть и не Generic
    if category and category not in ['General', '']:
        memo_parts.append(category)

    # Если была конвертация валюты, добавляем информацию
    if amount_foreign and float(amount_foreign or 0) > 0:
        memo_parts.append(f"Foreign: {amount_foreign} {currency_foreign}")

    memo = ' - '.join(memo_parts) if memo_parts else ''

    return payee, memo

def convert_to_ynab_format(transactions, output_format='inflow_outflow',
                          skip_curve_points=True, skip_curve_cash=False,
                          skip_refunded=True,
                          with_category=False, category_mapping=None,
                          refunded_originals=None):
    """
    Конвертация транзакций в формат YNAB

    output_format: 'inflow_outflow' или 'amount'
    skip_curve_points: пропускать транзакции в Curve Points (CPT)
    skip_curve_cash: пропускать транзакции Curve Cash
    skip_refunded: пропускать возвращённые транзакции (REFUNDED)
    with_category: добавлять колонку Category
    category_mapping: маппинг категорий из JSON файла
    refunded_originals: список оригинальных транзакций для исключения (были возвращены)
    """
    ynab_transactions = []
    skipped_cpt = 0
    skipped_cash = 0
    skipped_refunded = 0
    excluded_originals = []

    for t in transactions:
        # Пропускаем Curve Points если указано
        if skip_curve_points and is_curve_points(t['currency_funding']):
            skipped_cpt += 1
            continue

        # Пропускаем Curve Cash если указано
        if skip_curve_cash and is_curve_cash(t['merchant']):
            skipped_cash += 1
            continue

        # Пропускаем возвраты (REFUNDED) если указано
        if skip_refunded and t.get('type', '').strip().upper() == 'REFUNDED':
            skipped_refunded += 1
            continue

        # Исключаем оригинальные транзакции которые были возвращены
        if refunded_originals and should_exclude_transaction(t, refunded_originals):
            excluded_originals.append({
                'date': t['date'],
                'merchant': t['merchant'],
                'amount': t['amount_funding'],
                'currency': t['currency_funding']
            })
            continue

        date = convert_date(t['date'])
        payee, memo = extract_payee_memo(
            t['merchant'],
            t['category'],
            t['currency_funding'],
            t['amount_foreign'],
            t['currency_foreign']
        )

        # Определяем категорию YNAB
        ynab_category = ''
        if with_category and category_mapping:
            ynab_category = determine_category(t['category'], payee, category_mapping)

        # Определяем сумму
        try:
            amount = float(t['amount_funding']) if t['amount_funding'] else 0.0
        except:
            amount = 0.0

        # Curve Cash - это возврат (inflow), остальное - расход (outflow)
        is_inflow = is_curve_cash(t['merchant'])

        if output_format == 'inflow_outflow':
            if is_inflow:
                outflow = ''
                inflow = str(amount)
            else:
                outflow = str(amount)
                inflow = ''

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
            # В формате Amount: отрицательные для расходов, положительные для доходов
            amount_str = str(amount) if is_inflow else f"-{amount}"

            transaction = {
                'Date': date,
                'Payee': payee,
                'Memo': memo,
                'Amount': amount_str
            }

            # Добавляем Category в конец (если используем)
            if with_category:
                transaction['Category'] = ynab_category

            ynab_transactions.append(transaction)

    if skipped_cpt > 0:
        print(f"Пропущено {skipped_cpt} транзакций с Curve Points (CPT)")
    if skipped_cash > 0:
        print(f"Пропущено {skipped_cash} транзакций Curve Cash")
    if skipped_refunded > 0:
        print(f"Пропущено {skipped_refunded} возвратов (REFUNDED) с нулевой суммой")
    if excluded_originals:
        print(f"🚫 Исключено {len(excluded_originals)} оригинальных транзакций (были возвращены)")

    return ynab_transactions, excluded_originals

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
    parser = argparse.ArgumentParser(description='Конвертер выгрузок Curve в формат YNAB')
    parser.add_argument('input_file', help='Входной файл CSV из Curve')
    parser.add_argument('-o', '--output', help='Выходной файл (по умолчанию: input_file_ynab.csv)')
    parser.add_argument('-f', '--format', choices=['inflow_outflow', 'amount'],
                       default='inflow_outflow',
                       help='Формат вывода: inflow_outflow (раздельные колонки) или amount (одна колонка)')
    parser.add_argument('--include-cpt', action='store_true',
                       help='Включить транзакции с Curve Points (по умолчанию: пропускаются)')
    parser.add_argument('--skip-cash', action='store_true',
                       help='Пропустить транзакции Curve Cash (кэшбек)')
    parser.add_argument('--include-refunded', action='store_true',
                       help='Включить возвраты REFUNDED с нулевой суммой (по умолчанию: пропускаются)')

    # Категории - ВКЛЮЧЕНО ПО УМОЛЧАНИЮ
    parser.add_argument('--no-category', action='store_true',
                       help='Отключить автоматическое назначение категорий (по умолчанию: включено)')
    parser.add_argument('--category-config', default='category_mapping.json',
                       help='Файл конфигурации категорий (по умолчанию: category_mapping.json)')

    # Исключение возвратов - ВКЛЮЧЕНО ПО УМОЛЧАНИЮ
    parser.add_argument('--include-refunded-originals', action='store_true',
                       help='НЕ исключать возвращённые транзакции (по умолчанию: исключаются автоматически)')
    parser.add_argument('--refunded-file', default='refunded_originals.json',
                       help='Файл со списком возвращённых транзакций (по умолчанию: refunded_originals.json)')

    # Дедупликация - ВКЛЮЧЕНО ПО УМОЛЧАНИЮ
    parser.add_argument('--no-deduplicate', action='store_true',
                       help='НЕ удалять дубликаты транзакций (по умолчанию: дубликаты удаляются автоматически)')

    args = parser.parse_args()

    # Определяем имя выходного файла
    if args.output:
        output_file = args.output
    else:
        base_name = os.path.splitext(args.input_file)[0]
        output_file = f"{base_name}_ynab.csv"

    print(f"Обработка файла: {args.input_file}")

    # Загружаем маппинг категорий (ПО УМОЛЧАНИЮ ВКЛЮЧЕНО)
    with_category = not args.no_category
    category_mapping = None
    if with_category:
        category_mapping = load_category_mapping(args.category_config)
        if category_mapping:
            print(f"✓ Загружен маппинг категорий из: {args.category_config}")
        else:
            print(f"⚠️  Предупреждение: файл {args.category_config} не найден. Категории не будут назначены.")
            print(f"   Создайте файл {args.category_config} для автоматического маппинга категорий.")
    else:
        print("⚠️  Категории отключены (--no-category)")

    # Загружаем список возвращённых транзакций для исключения (ПО УМОЛЧАНИЮ ВКЛЮЧЕНО)
    exclude_refunded = not args.include_refunded_originals
    refunded_originals = None
    if exclude_refunded:
        refunded_originals = load_refunded_originals(args.refunded_file)
        if refunded_originals:
            print(f"✓ Загружен список возвращённых транзакций: {args.refunded_file}")
            print(f"  Будет исключено оригиналов: {len(refunded_originals)}")
        else:
            print(f"⚠️  Предупреждение: файл {args.refunded_file} не найден!")
            print(f"   Запустите: python3 find_refunds.py {args.input_file}")
            print(f"   Или используйте --include-refunded-originals для отключения фильтра")
    else:
        print("⚠️  Исключение возвратов отключено (--include-refunded-originals)")

    # Парсим транзакции
    transactions = parse_curve_csv(args.input_file)

    if not transactions:
        print("Ошибка: не удалось прочитать транзакции из файла")
        sys.exit(1)

    print(f"Найдено транзакций: {len(transactions)}")

    # Дедупликация (если не отключена)
    deduplicate = not args.no_deduplicate
    if deduplicate:
        transactions, duplicates = deduplicate_transactions(transactions)
        if duplicates:
            print(f"🔄 Удалено дубликатов: {len(duplicates)}")
            print(f"   Осталось уникальных транзакций: {len(transactions)}")
    else:
        print("⚠️  Дедупликация отключена (--no-deduplicate)")

    # Конвертируем в формат YNAB
    ynab_transactions, excluded_list = convert_to_ynab_format(
        transactions,
        args.format,
        skip_curve_points=not args.include_cpt,
        skip_curve_cash=args.skip_cash,
        skip_refunded=not args.include_refunded,
        with_category=with_category,
        category_mapping=category_mapping,
        refunded_originals=refunded_originals
    )

    # Сохраняем результат
    save_ynab_csv(ynab_transactions, output_file, args.format)

    print(f"\n✅ Результат сохранен в: {output_file}")
    print(f"📊 Конвертировано транзакций: {len(ynab_transactions)}")
    print(f"📝 Формат: {args.format}")

    if with_category:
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

    # Выводим список исключенных транзакций (оригиналы возвратов)
    if excluded_list:
        print(f"\n{'='*80}")
        print("🚫 ИСКЛЮЧЁННЫЕ ТРАНЗАКЦИИ (были возвращены)")
        print(f"{'='*80}\n")

        total_excluded = 0.0
        for i, exc in enumerate(excluded_list, 1):
            amount = float(exc['amount']) if exc['amount'] else 0.0
            total_excluded += amount
            print(f"{i:2}. {exc['date']} | {exc['merchant']:40} | {amount:>10.2f} {exc['currency']}")

        print(f"\n{'─'*80}")
        print(f"Всего исключено транзакций: {len(excluded_list)}")
        print(f"Общая сумма исключённых: {total_excluded:,.2f} EUR")
        print(f"{'─'*80}")
        print("\n💡 Эти транзакции НЕ попадут в YNAB (они были возвращены)")
        print(f"{'='*80}\n")

    # Показываем пример первых транзакций
    print("Пример первых 3 транзакций:")
    for i, t in enumerate(ynab_transactions[:3], 1):
        print(f"\n{i}. {t}")

if __name__ == '__main__':
    main()
