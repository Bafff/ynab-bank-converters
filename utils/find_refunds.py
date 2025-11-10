#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Утилита для поиска возвратов и соответствующих оригинальных транзакций в Curve
"""

import csv
from datetime import datetime, timedelta

def parse_curve_csv(file_path):
    """Парсинг CSV файла из Curve"""
    transactions = []

    with open(file_path, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        reader.fieldnames = [name.strip() for name in reader.fieldnames]

        for row in reader:
            if not row.get('Date (YYYY-MM-DD as UTC)'):
                continue

            merchant = row.get('Merchant', '').strip().strip('"')

            transactions.append({
                'date': row.get('Date (YYYY-MM-DD as UTC)', '').strip(),
                'time': row.get('Time (HH:MM:SS)', '').strip(),
                'merchant': merchant,
                'amount': row.get('Txn Amount (Funding Card)', '').strip(),
                'currency': row.get('Txn Currency (Funding Card)', '').strip(),
                'card': row.get('Card Last 4 Digits', '').strip(),
                'type': row.get('Type', '').strip(),
                'category': row.get('Category', '').strip(),
            })

    return transactions

def find_refund_matches(transactions):
    """
    Находит возвраты и соответствующие им оригинальные транзакции

    Логика поиска:
    1. Для каждого REFUNDED ищем транзакцию с:
       - Тем же merchant
       - Той же картой
       - В предыдущие 90 дней
    2. Берём самую близкую по дате
    """
    refunds = []
    matches = []
    unmatched_refunds = []

    # Находим все возвраты
    for i, t in enumerate(transactions):
        if t['type'].upper() == 'REFUNDED':
            refunds.append((i, t))

    print(f"Найдено возвратов: {len(refunds)}\n")

    # Для каждого возврата ищем оригинал
    for refund_idx, refund in refunds:
        refund_date = datetime.strptime(refund['date'], '%Y-%m-%d')
        best_match = None
        best_match_idx = None
        min_days_diff = 999

        # Ищем транзакции перед возвратом
        for i, t in enumerate(transactions):
            # Пропускаем сам возврат и другие возвраты
            if i == refund_idx or t['type'].upper() == 'REFUNDED':
                continue

            # Проверяем критерии
            if (t['merchant'] == refund['merchant'] and
                t['card'] == refund['card'] and
                t['currency'] == refund['currency']):

                try:
                    t_date = datetime.strptime(t['date'], '%Y-%m-%d')
                    days_diff = (refund_date - t_date).days

                    # Ищем в пределах 90 дней до возврата
                    if 0 <= days_diff <= 90:
                        if days_diff < min_days_diff:
                            min_days_diff = days_diff
                            best_match = t
                            best_match_idx = i
                except:
                    continue

        if best_match:
            matches.append({
                'refund': refund,
                'refund_idx': refund_idx,
                'original': best_match,
                'original_idx': best_match_idx,
                'days_diff': min_days_diff
            })
        else:
            unmatched_refunds.append(refund)

    return matches, unmatched_refunds

def print_matches(matches):
    """Вывод найденных соответствий"""
    print("=" * 80)
    print("НАЙДЕННЫЕ СООТВЕТСТВИЯ (возврат ← оригинал)")
    print("=" * 80)

    for m in matches:
        orig = m['original']
        ref = m['refund']

        print(f"\n{'─' * 80}")
        print(f"📅 ОРИГИНАЛ: {orig['date']} | {orig['merchant']}")
        print(f"   💰 Сумма: {orig['amount']} {orig['currency']} | Карта: {orig['card']}")
        print(f"   📂 Категория: {orig['category']}")
        print()
        print(f"🔄 ВОЗВРАТ:   {ref['date']} (через {m['days_diff']} дн.)")
        print(f"   ⚠️  REFUNDED - эта транзакция была отменена/возвращена")

    print(f"\n{'═' * 80}")
    print(f"Всего найдено пар: {len(matches)}")
    print(f"{'═' * 80}\n")

def print_unmatched(unmatched):
    """Вывод несопоставленных возвратов"""
    if not unmatched:
        return

    print("\n" + "=" * 80)
    print("НЕСОПОСТАВЛЕННЫЕ ВОЗВРАТЫ (оригинал не найден)")
    print("=" * 80)

    for ref in unmatched:
        print(f"\n📅 {ref['date']} | {ref['merchant']}")
        print(f"   Карта: {ref['card']} | Категория: {ref['category']}")
        print(f"   ⚠️  Возможно, оригинальная транзакция была >90 дней назад")

    print(f"\n{'═' * 80}")
    print(f"Всего несопоставленных: {len(unmatched)}")
    print(f"{'═' * 80}\n")

def create_exclusion_list(matches, output_file='refunded_transactions.txt'):
    """Создание списка транзакций для исключения"""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# Транзакции для исключения (были возвращены)\n")
        f.write("# Формат: Дата | Merchant | Сумма | Причина\n\n")

        for m in matches:
            orig = m['original']
            ref = m['refund']
            f.write(f"{orig['date']} | {orig['merchant']} | {orig['amount']} {orig['currency']} | ")
            f.write(f"Возврат {ref['date']} (через {m['days_diff']} дн.)\n")

    print(f"✅ Список создан: {output_file}")

def main():
    import sys

    if len(sys.argv) < 2:
        print("Использование: python3 find_refunds.py Transactions.csv")
        sys.exit(1)

    file_path = sys.argv[1]

    print("Анализ возвратов в Curve...\n")

    # Парсим транзакции
    transactions = parse_curve_csv(file_path)
    print(f"Всего транзакций: {len(transactions)}\n")

    # Находим соответствия
    matches, unmatched = find_refund_matches(transactions)

    # Выводим результаты
    print_matches(matches)
    print_unmatched(unmatched)

    # Создаём список для исключения
    if matches:
        create_exclusion_list(matches)

        print("\n💡 РЕКОМЕНДАЦИИ:")
        print("=" * 80)
        print("1. Проверьте список refunded_transactions.txt")
        print("2. Эти транзакции нужно ИСКЛЮЧИТЬ из импорта в YNAB")
        print("3. Запустите конвертер с опцией для исключения этих транзакций")
        print("=" * 80)

if __name__ == '__main__':
    main()
