# YNAB Bank Statement Converters

A collection of Python scripts to convert bank and payment service exports into YNAB (You Need A Budget) compatible CSV format. Supports multiple Portuguese banks and international payment services with intelligent deduplication and category mapping.

**🇷🇺 Русская версия:** [README.md](README.md)

## 📋 Supported Services

| Service | Script | Description |
|---------|--------|-------------|
| **Caixa Geral de Depósitos** | `caixa_to_ynab.py` | Portuguese national bank converter with automatic Curve transaction filtering |
| **Revolut** | `revolut_to_ynab.py` | Multi-currency payment service and exchange |
| **Curve Card** | `curve_to_ynab.py` | Virtual payment card with refund handling |
| **Coverflex** | `coverflex_to_ynab.py` | Meal card and food voucher service |
| **Wirex** | `wirex_to_ynab.py` | Crypto-friendly multi-currency card |

## ✨ Key Features

- **No External Dependencies** - Uses only Python standard library
- **Smart Duplicate Prevention** - Automatically excludes duplicate transactions when using multiple linked cards
- **Automatic Category Mapping** - Maps bank categories to YNAB categories using customizable rules
- **Multiple Encoding Support** - Handles Windows-1252, UTF-8, and other encodings
- **Date Format Conversion** - Converts various date formats to YNAB-compatible MM/DD/YYYY
- **Refund Handling** - Identifies and filters refunded transactions in Curve exports

## 🚀 Quick Start

### Prerequisites

- Python 3.6 or higher (no additional packages required)
- Bank/service export files in CSV or text format
- YNAB account (free or paid)

### Basic Usage

1. **Export your transactions** from your bank/service
2. **Run the appropriate converter:**

```bash
# Caixa bank
python3 caixa_to_ynab.py statement.csv

# Revolut
python3 revolut_to_ynab.py account-statement.csv

# Curve Card
python3 curve_to_ynab.py Transactions.csv

# Coverflex
python3 coverflex_to_ynab.py coverflex_transactions.txt

# Wirex
python3 wirex_to_ynab.py Statement_All_accounts.csv
```

3. **Import into YNAB:**
   - Open YNAB
   - Go to your account
   - Click "Import" → "File Import"
   - Select the generated `*_ynab.csv` file

## 📖 Detailed Converter Documentation

### Caixa Geral de Depósitos (`caixa_to_ynab.py`)

Converts CaixaDirect CSV/TSV exports to YNAB format.

**Export Instructions:**
1. Log into CaixaDirect
2. Go to "Movimentos" (Transactions)
3. Select date range
4. Download as CSV or TSV

**Features:**
- Automatic detection of CSV/TSV format
- Supports Windows-1252 and UTF-8 encoding
- Excludes Curve Card transactions (patterns: `CAR WAL`, `COMPRAS C.DEB`, `CR VCHER`)
- Maps Portuguese bank categories to YNAB categories
- Converts Portuguese date format (DD-MM-YYYY) to YNAB format
- Handles debit/credit columns properly

**Usage:**
```bash
python3 caixa_to_ynab.py comprovativo.csv
# Creates: comprovativo_ynab.csv
```

**Optional Category Mapping:**
Create a `category_mapping.json` file in the same directory:
```json
{
  "caixa_categories": {
    "COMPRAS": "Groceries",
    "COMBUSTIVEL": "Transportation",
    "RESTAURACAO / BARES": "Dining Out"
  }
}
```

---

### Revolut (`revolut_to_ynab.py`)

Converts Revolut CSV exports to YNAB format.

**Export Instructions:**
1. Open Revolut app/web
2. Go to "Accounts" → Select account
3. Tap "Statement" → "Export"
4. Choose CSV format

**Features:**
- Handles all transaction types (Card Payment, Transfer, ATM, Deposit, Fee, Refund)
- Automatically filters REVERTED (cancelled) transactions
- Excludes savings pocket transactions
- Combines fees with transaction amounts
- Includes fees in memo field for transparency

**Usage:**
```bash
python3 revolut_to_ynab.py account-statement.csv
# Creates: account-statement_ynab.csv
```

---

### Curve Card (`curve_to_ynab.py`)

Converts Curve CSV exports to YNAB format with refund handling.

**Export Instructions:**
1. Open Curve app
2. Go to "Transactions"
3. Tap "Export" icon
4. Select date range and download CSV

**Features:**
- Excludes Curve Points (CPT) by default
- Handles Curve Cash (cashback) as inflow
- Preserves Curve's built-in categories
- Can filter refunded transactions using `refunded_originals.json`

**Usage:**
```bash
# Basic conversion
python3 curve_to_ynab.py Transactions.csv
# Creates: Transactions_ynab.csv

# Include Curve Points transactions
python3 curve_to_ynab.py Transactions.csv --include-cpt

# Skip Curve Cash transactions
python3 curve_to_ynab.py Transactions.csv --skip-cash
```

**Refund Handling:**
First, identify refunded transactions:
```bash
python3 utils/find_refunds.py Transactions.csv
# Creates: refunded_originals.json
```

Then run the converter - it will automatically exclude refunded original transactions.

---

### Coverflex (`coverflex_to_ynab.py`)

Converts Coverflex transaction text files to YNAB format.

**Export Instructions:**
1. Open Coverflex app/web
2. Go to transaction history
3. Copy transaction text or export to file

**Input Format:**
```
Pingo Doce 02/08/2025 -10.50€
Continente 05/08/2025 -25.30€
Top-up 01/08/2025 +100.00€
```

**Usage:**
```bash
python3 coverflex_to_ynab.py coverflex_2025.txt
# Creates: coverflex_2025_ynab.csv
```

---

### Wirex (`wirex_to_ynab.py`)

Converts Wirex CSV exports to YNAB format.

**Export Instructions:**
1. Log into Wirex app/web
2. Go to "Statements"
3. Select "All accounts" and date range
4. Download CSV

**Features:**
- Handles multiple transaction types (Card Payment, Exchange, Fee, Rewards)
- Excludes CRV*** transactions (Curve duplicates)
- Processes cryptocurrency exchanges
- Handles cryptoback rewards

**Usage:**
```bash
python3 wirex_to_ynab.py Statement_All_accounts.csv
# Creates: Statement_All_accounts_ynab.csv
```

## 🛠️ Utility Scripts

### Find Refunds (`utils/find_refunds.py`)

Analyzes Curve transactions to identify refunded purchases and their original transactions.

**Usage:**
```bash
python3 utils/find_refunds.py Transactions.csv
```

**Output:**
- `refunded_originals.json` - List of refunded transaction IDs
- `refund_analysis.txt` - Detailed analysis report

### Generate Landlord Payments (`utils/generate_landlord_payments.py`)

Example script showing how to programmatically generate YNAB transactions. Useful for creating recurring payments or one-time transaction batches.

**Usage:**
```bash
python3 utils/generate_landlord_payments.py
# Creates: landlord_payments_ynab.csv
```

You can modify this script as a template for your own custom transaction generators.

## 🎯 Category Mapping

All converters support automatic category mapping using `category_mapping.json`. This file maps bank categories and payee names to your YNAB categories.

**Setup:**
1. Copy `category_mapping.example.json` to `category_mapping.json`
2. Edit the categories to match your YNAB setup
3. Place the file in the same directory as the converter scripts

**Example:**
```json
{
  "caixa_categories": {
    "COMPRAS": "Needs: Groceries",
    "COMBUSTIVEL": "Transport: Fuel"
  },
  "payee_rules": {
    "BOLT": "Transport: Taxi",
    "PINGO DOCE": "Needs: Groceries"
  }
}
```

## 🔒 Privacy & Security

- **No data is sent anywhere** - All processing happens locally on your computer
- **No external dependencies** - Uses only Python standard library
- **Git-ignored data** - The `.gitignore` file prevents accidental commits of financial data
- **Example configuration only** - No personal data included in the repository

### What's Ignored by Git:
- All CSV, TSV, TXT files (transaction exports)
- All PDF files (bank statements)
- Generated YNAB output files
- Transaction analysis files
- Personal configuration files

## 📁 Repository Structure

```
ynab-converter/
├── README.md                      # Russian documentation
├── README_EN.md                   # This file (English)
├── .gitignore                     # Prevents committing personal data
├── caixa_to_ynab.py              # Caixa bank converter
├── revolut_to_ynab.py            # Revolut converter
├── curve_to_ynab.py              # Curve Card converter
├── coverflex_to_ynab.py          # Coverflex converter
├── wirex_to_ynab.py              # Wirex converter
├── category_mapping.example.json  # Example category configuration
└── utils/
    ├── find_refunds.py           # Refund detection tool
    └── generate_landlord_payments.py  # Example transaction generator
```

## 💡 Tips & Best Practices

1. **Prevent Duplicates:**
   - Use Caixa converter for your bank account
   - Use Curve/Wirex converters for card transactions
   - The Caixa converter automatically excludes Curve transactions

2. **Category Mapping:**
   - Set up categories in YNAB first
   - Use exact category names in `category_mapping.json`
   - Categories can include emojis if you use them in YNAB

3. **Handle Refunds:**
   - Run `find_refunds.py` on Curve exports before converting
   - This prevents duplicate entries when both original and refund are imported

4. **Date Ranges:**
   - Export one month at a time for easier reconciliation
   - Use consistent date ranges across all services

5. **Backup:**
   - Keep original export files as backup
   - YNAB allows re-importing with duplicate detection

## 🐛 Troubleshooting

**Problem:** "No module named 'csv'"
- **Solution:** Update to Python 3.6 or higher

**Problem:** Encoding errors when opening CSV
- **Solution:** The script auto-detects encoding. If issues persist, check the bank export format.

**Problem:** Categories not applying in YNAB
- **Solution:** Make sure category names in `category_mapping.json` match exactly with your YNAB categories (including emojis)

**Problem:** Duplicate transactions in YNAB
- **Solution:**
  - Make sure you're using the Caixa converter for bank transactions (it excludes Curve)
  - Run `find_refunds.py` before converting Curve transactions
  - Use YNAB's built-in duplicate detection during import

**Problem:** Wrong date format
- **Solution:** All converters output MM/DD/YYYY format. Check your YNAB date format settings.

## 🤝 Contributing

Contributions are welcome! Feel free to:
- Add support for new banks/services
- Improve existing converters
- Fix bugs
- Improve documentation

## 📄 License

This project is provided as-is for personal use. Feel free to modify and adapt to your needs.

## ⚠️ Disclaimer

This tool is not affiliated with YNAB, Caixa Geral de Depósitos, Revolut, Curve, Coverflex, Wirex, or any other financial institution. Use at your own risk. Always verify converted data before importing into YNAB.

---

**Made with ❤️ for the YNAB community**
