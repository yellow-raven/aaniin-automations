# Shopify to Katana Sync

This project synchronizes product SKUs from Shopify to Katana MRP.

## Project Structure

```
automations/
├── shopify_katana_sync/          # Main package
│   ├── __init__.py
│   ├── config.py                 # Configuration and environment variables
│   ├── shopify_client.py         # Shopify API interactions
│   ├── katana_client.py          # Katana API interactions
│   ├── normalizers.py            # Data normalization functions
│   ├── filters.py                # Product filtering logic
│   ├── payload_builders.py       # Katana API payload builders
│   ├── sync.py                   # Sync operations (upload/update)
│   ├── utils.py                  # Utility functions (display, reporting)
│   └── main.py                  # Main orchestration logic
├── tests/                        # Unit tests
│   ├── __init__.py
│   ├── test_normalizers.py
│   ├── test_payload_builders.py
│   └── test_filters.py
├── sync_shopify_to_katana.py    # Entry point script
├── compare_shopify_darwynn.py   # Compare Shopify vs Darwynn inventory
├── new_shopify_sku_to_darwynn.py # Export new SKUs to Darwynn format
└── requirements.txt
```

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up environment variables in `.env`:
```
SHOPIFY_STORE_URL=your-store.myshopify.com
SHOPIFY_ACCESS_TOKEN=your-access-token
SHOPIFY_API_VERSION=2024-01
SHOPIFY_STATUS=active
SHOPIFY_VENDOR=  # Optional, leave empty for all vendors
KATANA_API_URL=https://api.katanamrp.com/v1
KATANA_API_KEY=your-api-key
```

## Usage

Run the sync script:
```bash
python sync_shopify_to_katana.py
```

Or use the module directly:
```python
from shopify_katana_sync.main import main
main()
```

## Running Tests

Run all tests:
```bash
python -m pytest tests/
```

Or run specific test files:
```bash
python -m pytest tests/test_normalizers.py
python -m pytest tests/test_payload_builders.py
python -m pytest tests/test_filters.py
```

Run with verbose output:
```bash
python -m pytest tests/ -v
```

## Module Descriptions

### `config.py`
Configuration module containing:
- Environment variable loading
- API configuration (Shopify and Katana)
- Vendor to supplier mapping

### `shopify_client.py`
Shopify API client for:
- Building GraphQL queries
- Fetching products from Shopify
- Normalizing GraphQL responses
- Extracting vendor information

### `katana_client.py`
Katana API client for:
- Fetching variants from Katana
- Fetching suppliers from Katana
- Extracting existing SKUs, barcodes, and product index

### `normalizers.py`
Data normalization utilities:
- SKU normalization
- Product name normalization

### `filters.py`
Product filtering logic:
- Filtering new products vs existing products
- Duplicate detection (SKU and barcode)
- Separating new products from products to update

### `payload_builders.py`
Katana API payload builders:
- Building product payloads
- Building variant payloads
- Building config attributes
- Handling single default variants

### `sync.py`
Sync operations:
- Uploading new products to Katana
- Updating existing products
- Creating new variants

### `utils.py`
Utility functions:
- Display functions
- Reporting functions
- Vendor/supplier mapping guides

## Testing

The project includes comprehensive unit tests for:
- Normalizers (SKU and product name normalization)
- Payload builders (product and variant payloads)
- Filters (product filtering and duplicate detection)

To add new tests, create test files in the `tests/` directory following the naming convention `test_*.py`.

