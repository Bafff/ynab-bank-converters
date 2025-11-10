#!/usr/bin/env python3
"""
Генератор транзакций по аренде квартиры для YNAB
- Предоплата 9000 EUR наличкой (ноябрь 2022)
- 6 месяцев выплат из предоплаты (1500 EUR/месяц)
- С мая 2023 - выплаты от компании (1450 EUR/месяц)
"""

import csv
from datetime import datetime
from pathlib import Path


def add_months(date, months):
    """Добавляет месяцы к дате"""
    month = date.month - 1 + months
    year = date.year + month // 12
    month = month % 12 + 1
    day = min(date.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return datetime(year, month, day)


def generate_landlord_transactions():
    """Генерирует все транзакции по аренде"""
    transactions = []

    # Шаг 1: Предоплата наличкой 9000 EUR (01.11.2022)
    prepayment_date = datetime(2022, 11, 1)
    transactions.append({
        'Date': prepayment_date.strftime('%m/%d/%Y'),
        'Payee': 'Cash Deposit',
        'Memo': 'Apartment prepayment',
        'Outflow': '',
        'Inflow': '9000.00'
    })

    # Шаг 2: 6 месяцев выплат из предоплаты (1500 EUR/месяц)
    # Ноябрь 2022 - Апрель 2023
    prepay_amount = 1500.00
    for month in range(6):
        payment_date = add_months(prepayment_date, month)
        transactions.append({
            'Date': payment_date.strftime('%m/%d/%Y'),
            'Payee': 'Landlord',
            'Memo': 'Rent (from prepayment)',
            'Outflow': f'{prepay_amount:.2f}',
            'Inflow': ''
        })

    # Шаг 3: Выплаты от компании (1450 EUR/месяц)
    # С 01.05.2023 по 01.03.2024
    company_start = datetime(2023, 5, 1)
    company_end = datetime(2024, 3, 1)
    company_amount = 1450.00

    # Май 2023 - Март 2024 = 11 месяцев
    months_count = 0
    current_date = company_start
    while current_date <= company_end:
        # Доход от компании
        transactions.append({
            'Date': current_date.strftime('%m/%d/%Y'),
            'Payee': 'ARKADIUM PORTUGAL',
            'Memo': 'Relocation bonus to Landlord account',
            'Outflow': '',
            'Inflow': f'{company_amount:.2f}'
        })

        # Выплата арендодателю
        transactions.append({
            'Date': current_date.strftime('%m/%d/%Y'),
            'Payee': 'Landlord',
            'Memo': 'Rent (company paid)',
            'Outflow': f'{company_amount:.2f}',
            'Inflow': ''
        })

        months_count += 1
        current_date = add_months(company_start, months_count)

    return transactions


def main():
    output_file = Path('landlord_payments_ynab.csv')

    # Генерируем транзакции
    transactions = generate_landlord_transactions()

    # Записываем в CSV
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        fieldnames = ['Date', 'Payee', 'Memo', 'Outflow', 'Inflow']
        writer = csv.DictWriter(f, fieldnames=fieldnames)

        writer.writeheader()
        writer.writerows(transactions)

    print(f"✅ Создан файл: {output_file}")
    print(f"📊 Всего транзакций: {len(transactions)}")

    # Статистика
    prepay_count = 6
    company_months = 11  # Май 2023 - Март 2024
    total_expected = 1 + prepay_count + (company_months * 2)  # 1 предоплата + 6 расходов + 11*2 (доход+расход)

    print(f"\n📝 Детализация:")
    print(f"   - Предоплата: 1 транзакция (9000.00 EUR)")
    print(f"   - Расходы из предоплаты: {prepay_count} транзакций (по 1500.00 EUR)")
    print(f"   - Выплаты компанией: {company_months} месяцев × 2 = {company_months * 2} транзакций (по 1450.00 EUR)")
    print(f"   - ИТОГО: {total_expected} транзакций")

    # Показываем примеры
    print(f"\n🔍 Первые 5 транзакций:")
    for i, trans in enumerate(transactions[:5], 1):
        flow = f"OUT {trans['Outflow']}" if trans['Outflow'] else f"IN {trans['Inflow']}"
        print(f"   {i}. {trans['Date']} | {trans['Payee']:25} | {flow:12} | {trans['Memo']}")

    print(f"\n🔍 Последние 5 транзакций:")
    for i, trans in enumerate(transactions[-5:], len(transactions)-4):
        flow = f"OUT {trans['Outflow']}" if trans['Outflow'] else f"IN {trans['Inflow']}"
        print(f"   {i}. {trans['Date']} | {trans['Payee']:25} | {flow:12} | {trans['Memo']}")


if __name__ == '__main__':
    main()
