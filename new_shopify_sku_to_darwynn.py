#!/usr/bin/env python3
"""
Script to fetch products from Shopify GraphQL API and generate a CSV file in Darwynn format.

This script:
1. Connects to Shopify GraphQL API using filters (status and vendor)
2. Checks against existing SKUs in darwynn_skus.csv to only include new SKUs
3. Generates a CSV file with 39 columns matching the Darwynn import format

Uses GraphQL for efficient data fetching with precise field selection.
"""

import os
import csv
import sys
from typing import Set, List, Dict, Optional
from datetime import datetime
import requests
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

# File paths
EXISTING_SKUS_FILE = "darwynn_skus.csv"
OUTPUT_FILE = f"new_skus_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

# Shopify to Darwynn category mapping
CATEGORY_MAPPING = {
    # Exact matches (case-insensitive)
    "t-shirt": "Clothing, Shoes & Jewelry",
    "tote bags": "Clothing, Shoes & Jewelry",
    "accessories": "Clothing, Shoes & Jewelry",
    "apparel": "Clothing, Shoes & Jewelry",
    "clothing": "Clothing, Shoes & Jewelry",
    "shoes": "Clothing, Shoes & Jewelry",
    "jewelry": "Clothing, Shoes & Jewelry",
    "fashion": "Clothing, Shoes & Jewelry",
    
    # Other potential categories
    "appliances": "Appliances",
    "arts, crafts & sewing": "Arts, Crafts & Sewing",
    "arts and crafts": "Arts, Crafts & Sewing",
    "craft": "Arts, Crafts & Sewing",
    "automotive": "Automotive",
    "baby products": "Baby Products",
    "baby": "Baby Products",
    "beauty & personal care": "Beauty & Personal Care",
    "beauty": "Beauty & Personal Care",
    "personal care": "Beauty & Personal Care",
    "books": "Books",
    "cds & vinyl": "CDs & Vinyl",
    "music": "CDs & Vinyl",
    "vinyl": "CDs & Vinyl",
    "cell phones & accessories": "Cell Phones & Accessories",
    "phone accessories": "Cell Phones & Accessories",
    "mobile accessories": "Cell Phones & Accessories",
    "collectibles & fine art": "Collectibles & Fine Art",
    "collectibles": "Collectibles & Fine Art",
    "fine art": "Collectibles & Fine Art",
    "art": "Collectibles & Fine Art",
    "electronics": "Electronics",
    "grocery & gourmet food": "Grocery & Gourmet Food",
    "grocery": "Grocery & Gourmet Food",
    "food": "Grocery & Gourmet Food",
    "gourmet": "Grocery & Gourmet Food",
    "handmade products": "Handmade Products",
    "handmade": "Handmade Products",
    "health & nutrition": "Health & Nutrition",
    "health": "Health & Nutrition",
    "nutrition": "Health & Nutrition",
    "supplements": "Health & Nutrition",
    "home & household": "Home & Household",
    "household": "Home & Household",
    "home & kitchen": "Home & Kitchen",
    "home": "Home & Kitchen",
    "kitchen": "Home & Kitchen",
    "industrial & scientific": "Industrial & Scientific",
    "industrial": "Industrial & Scientific",
    "scientific": "Industrial & Scientific",
    "musical instruments": "Musical Instruments",
    "instruments": "Musical Instruments",
    "office products": "Office Products",
    "office": "Office Products",
    "patio, lawn & garden": "Patio, Lawn & Garden",
    "patio": "Patio, Lawn & Garden",
    "lawn & garden": "Patio, Lawn & Garden",
    "garden": "Patio, Lawn & Garden",
    "pet supplies": "Pet Supplies",
    "pets": "Pet Supplies",
    "sports & outdoors": "Sports & Outdoors",
    "sports": "Sports & Outdoors",
    "outdoors": "Sports & Outdoors",
    "tools & home improvement": "Tools & Home Improvement",
    "tools": "Tools & Home Improvement",
    "home improvement": "Tools & Home Improvement",
    "toys & games": "Toys & Games",
    "toys": "Toys & Games",
    "games": "Toys & Games",
    "video games": "Video Games",
    "gaming": "Video Games",
}

# Default category when no mapping is found
DEFAULT_CATEGORY = "Clothing, Shoes & Jewelry"


def map_category_to_darwynn(shopify_category: str) -> str:
    """
    Map Shopify product_type to darwynn accepted category.
    
    Args:
        shopify_category: Product type from Shopify
        
    Returns:
        Darwynn category code
    """
    if not shopify_category:
        return DEFAULT_CATEGORY
    
    # Check for exact match (case-insensitive)
    category_lower = shopify_category.strip().lower()
    if category_lower in CATEGORY_MAPPING:
        return CATEGORY_MAPPING[category_lower]
    
    # Check for partial matches in product type string
    for key, value in CATEGORY_MAPPING.items():
        if key in category_lower:
            return value
    
    # Return default if no match found
    return DEFAULT_CATEGORY


# Darwynn CSV column headers (39 columns)
DARWYNN_COLUMNS = [
    "SKU",
    "SKU Alias",
    "Product Name",
    "HS Code",
    "HTS Code",
    "SIOC Flag",
    "Product State*",
    "Is Fragile*",
    "Is Dangerous*",
    "Category Code*",
    "Is Active*",
    "ProductOriginCountry",
    "Attribute1",
    "Attribute2",
    "Shelf Life Flag",
    "Package Description",
    "Default Unit",
    "Each Max Length (IN)",
    "Each Second Max Length (IN)",
    "Each Min Length (IN)",
    "Each Weight (LB)",
    "Case Quantity",
    "Case Max Length (IN)",
    "Case Second Max Length (IN)",
    "Case Min Length (IN)",
    "Case Weight (LB)",
    "Pallet Quantity",
    "Pallet Max Length (IN)",
    "Pallet Second Max Length (IN)",
    "Pallet Min Length (IN)",
    "Pallet Weight (LB)",
    "Is Battery",
    "Is Refrigirate",
    "Is Sync",
    "Cost",
    "Product Specification",
]


def load_existing_skus(file_path: str) -> Set[str]:
    """
    Load existing SKUs from darwynn_skus.csv.
    
    Args:
        file_path: Path to the CSV file containing existing SKUs
        
    Returns:
        Set of existing SKU strings
    """
    existing_skus = set()
    
    if not os.path.exists(file_path):
        print(f"Warning: {file_path} not found. All SKUs will be considered new.")
        return existing_skus
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Extract SKU from "SKU (Barcode)" column
                sku = row.get("SKU (Barcode)", "").strip()
                if sku:
                    existing_skus.add(sku)
        
        print(f"Loaded {len(existing_skus)} existing SKUs from {file_path}")
        return existing_skus
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return existing_skus


def build_graphql_query(cursor: Optional[str] = None, status: str = "ACTIVE", vendor: Optional[str] = None, first: int = 250) -> str:
    """
    Build GraphQL query for fetching products.
    
    Args:
        cursor: Pagination cursor
        status: Product status (ACTIVE, ARCHIVED, DRAFT)
        vendor: Vendor filter
        first: Number of products per page
        
    Returns:
        GraphQL query string
    """
    # Build query filter - escape quotes in vendor name
    query_filter_parts = [f"status:{status}"]
    if vendor:
        # Escape quotes in vendor name for GraphQL query string
        vendor_escaped = vendor.replace('"', '\\"')
        query_filter_parts.append(f'vendor:{vendor_escaped}')
    
    query_filter = " ".join(query_filter_parts)
    
    # Build pagination argument
    pagination_args = [f"first: {first}"]
    if cursor:
        # Escape quotes in cursor for GraphQL
        cursor_escaped = cursor.replace('"', '\\"')
        pagination_args.append(f'after: "{cursor_escaped}"')
    pagination = ", ".join(pagination_args)
    
    query = f"""
    {{
      products(query: "{query_filter}", {pagination}) {{
        pageInfo {{
          hasNextPage
          endCursor
        }}
        edges {{
          node {{
            id
            title
            status
            vendor
            productType
            tags
            bodyHtml
            variants(first: 250) {{
              edges {{
                node {{
                  id
                  sku
                  barcode
                  title
                  inventoryItem {{
                    unitCost {{
                      amount
                    }}
                    countryCodeOfOrigin
                    measurement {{
                      weight {{
                        value
                        unit
                      }}
                    }}
                  }}
                  price
                  compareAtPrice
                }}
              }}
            }}
          }}
        }}
      }}
    }}
    """
    return query


def normalize_graphql_product(graphql_product: Dict) -> Dict:
    """
    Normalize GraphQL product structure to match REST API format.
    
    Args:
        graphql_product: Product node from GraphQL response
        
    Returns:
        Normalized product dictionary matching REST API format
    """
    variants = []
    for variant_edge in graphql_product.get("variants", {}).get("edges", []):
        variant_node = variant_edge.get("node", {})
        inventory_item = variant_node.get("inventoryItem", {})
        unit_cost = inventory_item.get("unitCost", {})
        
        # Try to get weight from variant first, then from inventoryItem.measurement
        weight = variant_node.get("weight")
        weight_unit = variant_node.get("weightUnit", "")
        
        # If weight is not on variant, try inventoryItem.measurement
        if weight is None:
            measurement = inventory_item.get("measurement", {})
            weight_data = measurement.get("weight", {})
            if weight_data:
                weight = weight_data.get("value")
                weight_unit = weight_data.get("unit", "")
        
        variants.append({
            "id": variant_node.get("id", ""),
            "sku": variant_node.get("sku", ""),
            "barcode": variant_node.get("barcode", ""),
            "title": variant_node.get("title", ""),
            "weight": weight,
            "weight_unit": weight_unit,
            "length": None,
            "width": None,
            "height": None,
            "price": variant_node.get("price", ""),
            "compare_at_price": variant_node.get("compareAtPrice"),
            "origin_country_code": inventory_item.get("countryCodeOfOrigin", ""),
            "cost": unit_cost.get("amount") if unit_cost else None,
        })
    
    return {
        "id": graphql_product.get("id", ""),
        "title": graphql_product.get("title", ""),
        "status": graphql_product.get("status", "").lower(),
        "vendor": graphql_product.get("vendor", ""),
        "product_type": graphql_product.get("productType", ""),
        "tags": graphql_product.get("tags", []),
        "body_html": graphql_product.get("bodyHtml", ""),
        "variants": variants,
    }


def fetch_shopify_products(
    store_url: str,
    access_token: str,
    api_version: str,
    status: str = "active",
    vendor: Optional[str] = None,
    limit: int = 250,
) -> List[Dict]:
    """
    Fetch products from Shopify GraphQL API with filters.
    
    Args:
        store_url: Shopify store URL (without https://)
        access_token: Shopify API access token
        api_version: Shopify API version
        status: Product status filter (active, archived, draft)
        vendor: Vendor filter (None means all vendors)
        limit: Number of products per page (max 250)
        
    Returns:
        List of product dictionaries from Shopify API (normalized to REST format)
    """
    graphql_url = f"https://{store_url}/admin/api/{api_version}/graphql.json"
    headers = {
        "X-Shopify-Access-Token": access_token,
        "Content-Type": "application/json",
    }
    
    # Convert status to GraphQL enum format
    status_map = {
        "active": "ACTIVE",
        "archived": "ARCHIVED",
        "draft": "DRAFT",
    }
    graphql_status = status_map.get(status.lower(), "ACTIVE")
    
    all_products = []
    cursor = None
    
    print(f"Fetching products from Shopify GraphQL API (status: {status}, vendor: {vendor or 'all'})...")
    
    while True:
        query = build_graphql_query(
            cursor=cursor,
            status=graphql_status,
            vendor=vendor,
            first=limit,
        )
        
        payload = {"query": query}
        
        try:
            response = requests.post(
                graphql_url,
                headers=headers,
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            
            data = response.json()
            
            # Check for GraphQL errors
            if "errors" in data:
                error_messages = [err.get("message", "") for err in data["errors"]]
                raise Exception(f"GraphQL errors: {', '.join(error_messages)}")
            
            products_data = data.get("data", {}).get("products", {})
            page_info = products_data.get("pageInfo", {})
            edges = products_data.get("edges", [])
            
            if not edges:
                break
            
            # Normalize GraphQL response to REST API format
            for edge in edges:
                product_node = edge.get("node", {})
                normalized_product = normalize_graphql_product(product_node)
                all_products.append(normalized_product)
            
            print(f"  Fetched {len(edges)} products (total: {len(all_products)})")
            
            # Check for next page
            if not page_info.get("hasNextPage", False):
                break
            
            cursor = page_info.get("endCursor")
            if not cursor:
                break
                
        except requests.exceptions.RequestException as e:
            print(f"Error fetching products from Shopify: {e}")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"Response: {e.response.text}")
                except:
                    pass
            raise
        except Exception as e:
            print(f"Error processing GraphQL response: {e}")
            raise
    
    print(f"Total products fetched: {len(all_products)}")
    return all_products


def extract_variant_skus(product: Dict) -> List[str]:
    """
    Extract all SKUs from a product's variants.
    
    Args:
        product: Shopify product dictionary
        
    Returns:
        List of SKU strings
    """
    skus = []
    variants = product.get("variants", [])
    for variant in variants:
        sku = variant.get("sku", "").strip()
        if sku:
            skus.append(sku)
    return skus


def map_shopify_to_darwynn(product: Dict, variant: Dict) -> Dict[str, str]:
    """
    Map Shopify product/variant data to Darwynn CSV format.
    
    Args:
        product: Shopify product dictionary
        variant: Shopify variant dictionary
        
    Returns:
        Dictionary with Darwynn column names as keys
    """
    # Extract product and variant data
    sku = variant.get("sku", "").strip()
    product_name = product.get("title", "")
    variant_title = variant.get("title", "")
    
    # Combine product name with variant if variant title is not "Default Title"
    if variant_title and variant_title != "Default Title":
        full_product_name = f"{product_name} / {variant_title}"
    else:
        full_product_name = product_name
    
    # Get product metafields/metadata for additional fields
    metafields = product.get("metafields_global", {})
    
    # Extract weight (convert based on unit)
    weight = variant.get("weight", 0)
    weight_unit = variant.get("weight_unit", "kg").lower()
    
    # Convert to pounds
    if weight:
        if weight_unit == "kg":
            weight_lb = weight * 2.20462
        elif weight_unit == "g" or weight_unit == "grams":
            weight_lb = weight / 453.592
        elif weight_unit == "lb" or weight_unit == "lbs" or weight_unit == "pounds":
            weight_lb = weight
        elif weight_unit == "oz" or weight_unit == "ounces":
            weight_lb = weight / 16
        else:
            # Default assume grams if unit unknown
            weight_lb = weight / 453.592
    else:
        weight_lb = ""
    
    # Extract dimensions (convert from cm to inches if needed)
    # Note: Shopify stores dimensions in cm, but we'll assume they might be in different units
    # This may need adjustment based on your actual data
    length = variant.get("length", "")
    width = variant.get("width", "")
    height = variant.get("height", "")
    
    # Check product tags for fragile/dangerous/battery/refrigeration flags
    # Handle both array (GraphQL) and comma-separated string (REST) formats
    tags_raw = product.get("tags", [])
    if isinstance(tags_raw, str):
        tags = [tag.strip().lower() for tag in tags_raw.split(",") if tag.strip()]
    else:
        tags = [tag.strip().lower() for tag in tags_raw if tag.strip()]
    
    # Map to Darwynn format
    row = {
        "SKU": sku,
        "SKU Alias": variant.get("barcode", "") or "",
        "Product Name": full_product_name,
        "HS Code": "",  
        "HTS Code": "",  
        "SIOC Flag": "",  
        "Product State*": "Solid",
        "Is Fragile*": "Yes" if any("fragile" in tag for tag in tags) else "No",
        "Is Dangerous*": "Yes" if any("dangerous" in tag or "hazardous" in tag for tag in tags) else "No",
        "Category Code*": map_category_to_darwynn(product.get("product_type", "")),
        "Is Active*": "Yes" if product.get("status") == "active" else "No",
        "ProductOriginCountry": variant.get("origin_country_code", "").upper() if variant.get("origin_country_code") else "",
        "Attribute1": "",  
        "Attribute2": "",  
        "Shelf Life Flag": "Yes" if any("shelf life" in tag for tag in tags) else "No", 
        "Package Description": "",  
        "Default Unit": "EA",  # Default to Each
        "Each Max Length (IN)": str(max([d for d in [length, width, height] if d])) if any([length, width, height]) else "",
        "Each Second Max Length (IN)": "",  # Needs calculation if needed
        "Each Min Length (IN)": str(min([d for d in [length, width, height] if d])) if any([length, width, height]) else "",
        "Each Weight (LB)": f"{weight_lb:.2f}" if weight_lb else "",
        "Case Quantity": "",  
        "Case Max Length (IN)": "",  
        "Case Second Max Length (IN)": "",  
        "Case Min Length (IN)": "",  
        "Case Weight (LB)": "",  
        "Pallet Quantity": "",  
        "Pallet Max Length (IN)": "",  
        "Pallet Second Max Length (IN)": "",  
        "Pallet Min Length (IN)": "",  
        "Pallet Weight (LB)": "",
        "Is Battery": "Yes" if any("battery" in tag for tag in tags) else "",
        "Is Refrigirate": "Yes" if any("refrigerat" in tag or "cold" in tag for tag in tags) else "",
        "Is Sync": "", 
        "Cost": variant.get("cost", "") if variant.get("cost") else "",
        "Product Specification": product.get("body_html", "").replace("\n", " ").replace("\r", "")[:500] if product.get("body_html") else "",
    }
    
    return row


def filter_new_products(products: List[Dict], existing_skus: Set[str]) -> List[Dict]:
    """
    Filter products to only include variants with new SKUs.
    
    Args:
        products: List of Shopify product dictionaries
        existing_skus: Set of existing SKU strings
        
    Returns:
        List of tuples (product, variant) for new SKUs only
    """
    new_products = []
    
    for product in products:
        variants = product.get("variants", [])
        for variant in variants:
            raw_sku = variant.get("sku")
            sku = raw_sku.strip() if raw_sku is not None else ""
            if sku and sku not in existing_skus:
                new_products.append((product, variant))
    
    print(f"Found {len(new_products)} new SKUs (variants) to export")
    return new_products


def write_darwynn_csv(products_variants: List[tuple], output_file: str) -> None:
    """
    Write products to Darwynn format CSV file.
    
    Args:
        products_variants: List of (product, variant) tuples
        output_file: Output CSV file path
    """
    if not products_variants:
        print("No new products to export.")
        return
    
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=DARWYNN_COLUMNS)
        writer.writeheader()
        
        for product, variant in products_variants:
            row = map_shopify_to_darwynn(product, variant)
            writer.writerow(row)
    
    print(f"Exported {len(products_variants)} products to {output_file}")


def main():
    """Main execution function."""
    # Validate configuration
    if not SHOPIFY_STORE_URL:
        print("Error: SHOPIFY_STORE_URL environment variable is not set.")
        sys.exit(1)
    
    if not SHOPIFY_ACCESS_TOKEN:
        print("Error: SHOPIFY_ACCESS_TOKEN environment variable is not set.")
        sys.exit(1)
    
    print("=" * 60)
    print("Shopify to Darwynn SKU Export Script")
    print("=" * 60)
    print(f"Shopify Store: {SHOPIFY_STORE_URL}")
    print(f"Status Filter: {SHOPIFY_STATUS}")
    print(f"Vendor Filter: {SHOPIFY_VENDOR or 'All'}")
    print(f"Output File: {OUTPUT_FILE}")
    print("=" * 60)
    print()
    
    try:
        # Step 1: Load existing SKUs
        existing_skus = load_existing_skus(EXISTING_SKUS_FILE)
        
        # Step 2: Fetch products from Shopify
        products = fetch_shopify_products(
            store_url=SHOPIFY_STORE_URL,
            access_token=SHOPIFY_ACCESS_TOKEN,
            api_version=SHOPIFY_API_VERSION,
            status=SHOPIFY_STATUS,
            vendor=SHOPIFY_VENDOR if SHOPIFY_VENDOR else None,
        )
        
        if not products:
            print("No products found matching the criteria.")
            return
        
        # Step 3: Filter to only new SKUs
        new_products_variants = filter_new_products(products, existing_skus)
        
        # Step 4: Write to CSV
        if new_products_variants:
            write_darwynn_csv(new_products_variants, OUTPUT_FILE)
            print(f"\n✓ Successfully exported {len(new_products_variants)} new SKUs to {OUTPUT_FILE}")
        else:
            print("\n✓ No new SKUs found. All products already exist in darwynn_skus.csv")
    
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

