# Aaniin Automations

E-commerce inventory automation suite for syncing product data between **Shopify**, **Katana MRP**, and **Darwynn 3PL**.

## Overview

This repository contains scripts that automate inventory management across three systems:

- **Shopify** — source of truth for products (via GraphQL API)
- **Katana MRP** — manufacturing resource planning (via REST API)
- **Darwynn** — third-party logistics / warehouse management (via CSV/Excel import/export)

### Data Flow

```
Shopify (GraphQL API)
   │
   ├──► Katana MRP       (sync_shopify_to_katana.py / new_shopify_skus_to_katana.py)
   ├──► Darwynn 3PL      (new_shopify_sku_to_darwynn.py)
   └──► Discrepancy CSV  (compare_shopify_darwynn.py)
```

## Project Structure

```
automations/
├── shopify_katana_sync/            # Modular Shopify → Katana sync package
│   ├── __init__.py
│   ├── config.py                   # Configuration and environment variables
│   ├── shopify_client.py           # Shopify GraphQL API client
│   ├── katana_client.py            # Katana REST API client
│   ├── normalizers.py              # SKU / product name normalization
│   ├── filters.py                  # Product filtering and duplicate detection
│   ├── payload_builders.py         # Katana API payload construction
│   ├── sync.py                     # Upload / update operations
│   ├── rate_limiter.py             # Katana API rate limiting (60 req/60s)
│   ├── utils.py                    # Display, reporting, vendor mapping helpers
│   └── main.py                     # Orchestration entry point
├── tests/                          # Unit tests
│   ├── __init__.py
│   ├── test_normalizers.py
│   ├── test_payload_builders.py
│   └── test_filters.py
├── data/
│   ├── darwynn/                    # Darwynn import/export files
│   │   ├── existing_skus.csv       # Reference file of SKUs already in Darwynn
│   │   ├── current_inventory.xlsx  # Current Darwynn inventory snapshot
│   │   ├── new_skus_*.csv          # Generated: new SKUs for Darwynn import
│   │   └── inventory_discrepancies_*.csv  # Generated: comparison reports
│   └── katana/                     # Katana-related data files (if any)
├── logs/                           # Runtime log files
│   ├── variants_without_sku_*.log  # Shopify variants missing SKUs
│   └── variants_with_duplicate_barcodes_*.log  # Duplicate barcode warnings
├── sync_shopify_to_katana.py       # Entry point: modular Shopify → Katana sync
├── new_shopify_skus_to_katana.py   # Standalone Shopify → Katana sync (single file)
├── compare_shopify_darwynn.py      # Compare Shopify vs Darwynn inventory
├── new_shopify_sku_to_darwynn.py   # Export new Shopify SKUs to Darwynn CSV format
├── run_tests.py                    # Test runner script
├── requirements.txt
└── .env                            # Environment variables (not committed)
```

## Installation

1. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and fill in your credentials:
```bash
cp .env.example .env
```

## Environment Variables

```
# Shopify API
SHOPIFY_STORE_URL=your-store.myshopify.com
SHOPIFY_ACCESS_TOKEN=your-access-token
SHOPIFY_API_VERSION=2024-01
SHOPIFY_STATUS=active             # active | archived | draft
SHOPIFY_VENDOR=                   # Optional — leave empty for all vendors

# Katana MRP API
KATANA_API_URL=https://api.katanamrp.com/v1
KATANA_API_KEY=your-api-key
```

## Usage

### Sync Shopify → Katana (modular)

Uses the `shopify_katana_sync` package. Fetches products from Shopify, compares against Katana, and creates/updates products.

```bash
python sync_shopify_to_katana.py
```

### Sync Shopify → Katana (standalone)

Self-contained single-file version with the same Shopify → Katana sync logic.

```bash
python new_shopify_skus_to_katana.py
```

### Export New SKUs to Darwynn

Fetches products from Shopify, filters out SKUs already in `data/darwynn/existing_skus.csv`, and generates a 39-column CSV matching the Darwynn import format.

```bash
python new_shopify_sku_to_darwynn.py
```

Output: `data/darwynn/new_skus_<timestamp>.csv`

### Compare Shopify vs Darwynn Inventory

Loads the Darwynn inventory snapshot (`data/darwynn/current_inventory.xlsx`) and cross-references it with active Shopify products. Produces a discrepancy report of Darwynn items with no matching Shopify product.

```bash
python compare_shopify_darwynn.py
```

Output: `data/darwynn/inventory_discrepancies_<timestamp>.csv`

## Data Files

All data files are gitignored. Place input files manually before running scripts.

| Directory | Purpose |
|---|---|
| `data/darwynn/existing_skus.csv` | Reference list of SKUs already in Darwynn. Used by `new_shopify_sku_to_darwynn.py` to filter out existing SKUs. |
| `data/darwynn/current_inventory.xlsx` | Current Darwynn inventory export. Used by `compare_shopify_darwynn.py`. |
| `data/darwynn/new_skus_*.csv` | Generated output — new SKUs formatted for Darwynn import. |
| `data/darwynn/inventory_discrepancies_*.csv` | Generated output — items in Darwynn not found in Shopify. |
| `logs/` | Runtime logs for data quality issues (missing SKUs, duplicate barcodes). |

## Running Tests

Using pytest:
```bash
python -m pytest tests/ -v
```

Or the built-in test runner:
```bash
python run_tests.py
```

## Module Descriptions (`shopify_katana_sync/`)

### `config.py`
- Environment variable loading
- Shopify and Katana API configuration
- Vendor → Katana supplier ID mapping

### `shopify_client.py`
- Shopify GraphQL query building
- Paginated product fetching
- GraphQL response normalization
- Vendor extraction

### `katana_client.py`
- Fetching variants and suppliers from Katana
- Extracting existing SKUs, barcodes, and product index

### `normalizers.py`
- SKU normalization (whitespace, casing)
- Product name normalization

### `filters.py`
- Filtering new products vs existing
- Duplicate detection (SKU and barcode)
- Separating new products from products needing variant updates

### `payload_builders.py`
- Building Katana product and variant payloads
- Config attribute construction
- Single default variant handling

### `sync.py`
- Uploading new products to Katana
- Updating existing products with new variants

### `rate_limiter.py`
- Katana API throttling (60 requests per 60 seconds)
- 429 error handling with Retry-After support
- Proactive throttling based on X-Ratelimit-Remaining headers

### `utils.py`
- Console display helpers
- Reporting functions
- Vendor/supplier mapping guide output

