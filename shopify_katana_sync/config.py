"""
Configuration module for Shopify to Katana sync.

Contains environment variables, API configuration, and vendor-to-supplier mappings.
"""

import os
from typing import Dict
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Shopify API configuration
SHOPIFY_STORE_URL = os.getenv("SHOPIFY_STORE_URL", "").rstrip("/")
SHOPIFY_ACCESS_TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN", "")
SHOPIFY_API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2024-01")

# Filter configuration
SHOPIFY_STATUS = os.getenv("SHOPIFY_STATUS", "active")  # active, archived, draft
SHOPIFY_VENDOR = os.getenv("SHOPIFY_VENDOR", "")  # Empty means all vendors

# Katana API configuration
KATANA_API_URL = os.getenv("KATANA_API_URL", "").rstrip("/")
KATANA_API_KEY = os.getenv("KATANA_API_KEY", "")

# Vendor to Supplier mapping
# This dictionary maps Shopify vendor names to Katana supplier IDs
# Format: "Shopify Vendor Name": Katana Supplier ID (integer)
# Example: "Acme Corp": 123
# This should be manually configured based on your actual vendor/supplier relationships
VENDOR_TO_SUPPLIER_MAP: Dict[str, int] = {
    # Direct matches (exact or very close name matches)
    "Cheekbone Beauty": 1464475,  # Cheekbone Beauty Cosmetics Inc.
    "FutureKokum": 1464468,  # Future Kokum
    "Jack59": 1464472,  # Jack59 Inc.
    "Keya": 1464464,  # Keya
    "Kokom Scrunchies": 1464466,  # Kokom Scrunchies
    "Lesley Hampton": 1464465,  # Lesley Hampton
    "Mini Tipi": 1464462,  # Mini Tipi
    "MINO ODE DESIGNS": 1464872,  # Mino Ode Ceramics
    "Moccasin Joe": 1464471,  # Moccasin Joe Coffee Roasters
    "Outlier Leather": 1464463,  # Outlier Leather Co.
    "Pre&Peri": 1464470,  # Pre&Peri
    "RASHELLE": 1464474,  # RASHELLE
    "Rashelle": 1464474,  # RASHELLE (duplicate vendor, same supplier)
    "Ravensong Soap and Candle": 1464460,  # Raven Song - Soap and Candle
    "Roots and Patterns": 1464467,  # Roots and Patterns
    "Skwalwen Botanicals": 1464473,  # Sḵwálwen Botanicals
    "Sḵwálwen Botanicals": 1464473,  # Sḵwálwen Botanicals (duplicate with different spelling)
    "Tanshi Clay": 1464461,  # Tanshi Clay
    "mitsoh": 1464469,  # Mitosh
    
    # Chinese supplier matches (generic products)
    "manidoo": 1450745,  # Manidoo - Shanghai Liucare Sports Goods Co.,Ltd
    "Cindy Marie Martin Designs": 1450743,  # Cindy B - Guangzhou Yudi Clothing Co., Ltd.
}

