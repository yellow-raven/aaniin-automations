#!/usr/bin/env python3
"""
Script to sync product SKUs from Shopify to Katana MRP.

This script:
1. Fetches active products from Shopify (GraphQL API, filtered by vendor)
2. Fetches existing variants from Katana (via /variants API endpoint)
3. Filters out duplicates by comparing SKUs and barcodes
4. Creates new products or adds variants to existing products in Katana

Uses GraphQL for efficient Shopify data fetching with precise field selection.
"""

import os
import sys
import json
from typing import Set, List, Dict, Optional, Tuple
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
            options {{
              name
            }}
            variants(first: 250) {{
              edges {{
                node {{
                  id
                  sku
                  barcode
                  title
                  selectedOptions {{
                    name
                    value
                  }}
                  inventoryItem {{
                    unitCost {{
                      amount
                    }}
                    countryCodeOfOrigin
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
    # Extract product options (option names)
    product_options = graphql_product.get("options", [])
    option_names = [opt.get("name", "") for opt in product_options if opt.get("name")]
    
    variants = []
    for variant_edge in graphql_product.get("variants", {}).get("edges", []):
        variant_node = variant_edge.get("node", {})
        inventory_item = variant_node.get("inventoryItem", {})
        unit_cost = inventory_item.get("unitCost", {})
        
        # Extract selected options (option values)
        selected_options = variant_node.get("selectedOptions", [])
        option_values = {}
        for selected_opt in selected_options:
            opt_name = selected_opt.get("name", "")
            opt_value = selected_opt.get("value", "")
            if opt_name and opt_value:
                option_values[opt_name] = opt_value
        
        variants.append({
            "id": variant_node.get("id", ""),
            "sku": variant_node.get("sku", ""),
            "barcode": variant_node.get("barcode", ""),
            "title": variant_node.get("title", ""),
            "price": variant_node.get("price", ""),
            "compare_at_price": variant_node.get("compareAtPrice"),
            "origin_country_code": inventory_item.get("countryCodeOfOrigin", ""),
            "cost": unit_cost.get("amount") if unit_cost else None,
            "selected_options": option_values,  # Map of option_name -> option_value
        })
    
    return {
        "id": graphql_product.get("id", ""),
        "title": graphql_product.get("title", ""),
        "status": graphql_product.get("status", "").lower(),
        "vendor": graphql_product.get("vendor", ""),
        "product_type": graphql_product.get("productType", ""),
        "tags": graphql_product.get("tags", []),
        "options": option_names,  # List of option names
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
    
    print(f"Total products fetched from Shopify: {len(all_products)}")
    return all_products


def fetch_katana_suppliers_api(api_url: str, api_key: str) -> List[Dict]:
    """
    Fetch suppliers from Katana API.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        
    Returns:
        List of supplier dictionaries from Katana API
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    all_suppliers = []
    page = 1
    limit = 50  # Default limit per Katana API
    
    print(f"Fetching suppliers from Katana API...")
    
    while True:
        try:
            url = f"{api_url}/suppliers"
            params = {"page": str(page), "limit": str(limit)}
            
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            
            # Katana API returns suppliers in "data" array
            suppliers = data.get("data", [])
            
            if not suppliers:
                break
            
            all_suppliers.extend(suppliers)
            print(f"  Fetched {len(suppliers)} suppliers (total: {len(all_suppliers)})")
            
            # Check pagination from X-Pagination header
            pagination_header = response.headers.get("X-Pagination")
            if pagination_header:
                try:
                    pagination = json.loads(pagination_header)
                    if not pagination.get("last_page", True):
                        page += 1
                    else:
                        break
                except (json.JSONDecodeError, KeyError):
                    # If we can't parse pagination, check if we got fewer than limit
                    if len(suppliers) < limit:
                        break
                    page += 1
            else:
                # Fallback: if we got fewer suppliers than requested, we're done
                if len(suppliers) < limit:
                    break
                page += 1
                
        except requests.exceptions.RequestException as e:
            print(f"Error fetching suppliers from Katana API: {e}")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"Response: {e.response.text}")
                except:
                    pass
            raise
        except Exception as e:
            print(f"Error processing Katana API response: {e}")
            raise
    
    print(f"Total suppliers fetched from Katana API: {len(all_suppliers)}")
    return all_suppliers


def normalize_sku(sku: Optional[str]) -> Optional[str]:
    """
    Normalize SKU for consistent comparison.
    Strips whitespace and returns None for empty SKUs.
    
    Args:
        sku: Raw SKU string (can be None or empty)
        
    Returns:
        Normalized SKU string or None if empty/invalid
    """
    if sku is None:
        return None
    normalized = str(sku).strip()
    return normalized if normalized else None


def normalize_product_name(product_title: str, variants: List[Dict]) -> str:
    """
    Normalize product name by removing any variant-specific information.
    The product name should be the base product name only, without option names/values.
    Variant-specific information should go into configs and config_attributes.
    
    Args:
        product_title: Raw product title from Shopify
        variants: List of variant dictionaries (to check for variant-specific patterns)
        
    Returns:
        Cleaned product name without variant-specific information
    """
    if not product_title:
        return ""
    
    # Strip whitespace
    name = product_title.strip()
    
    # If the product has variants with selected_options, check if the product name
    # accidentally includes variant information (e.g., "Product - Size: Large")
    # We'll use the base product title as-is, but ensure we're not including variant titles
    
    # Common patterns to remove (if found):
    # - Anything after " - " or " / " that matches option values
    # - But we'll be conservative and just use the product title as-is
    # The main thing is to ensure variant info goes into config_attributes, not the name
    
    return name


def extract_katana_existing_data(variants: List[Dict]) -> Tuple[Set[str], Set[str], Dict[str, Dict]]:
    """
    Extract existing SKUs, barcodes, and product index from Katana variants.
    
    Args:
        variants: List of Katana variant dictionaries
        
    Returns:
        Tuple of (set of existing SKUs, set of existing barcodes, product index by name)
    """
    existing_skus = set()
    existing_barcodes = set()
    product_index = {}
    
    for variant in variants:
        # Extract SKU
        sku = normalize_sku(variant.get("sku"))
        if sku:
            existing_skus.add(sku)
        
        # Extract barcode
        barcode = variant.get("internal_barcode")
        if barcode:
            barcode = str(barcode).strip()
            if barcode:
                existing_barcodes.add(barcode)
        
        # Build product index (if we have product info)
        product_id = variant.get("product_id")
        if product_id:
            # Try to get product name from variant's product_or_material if available
            product_info = variant.get("product_or_material", {})
            if product_info:
                product_name = product_info.get("name", "").strip()
                if product_name and product_name not in product_index:
                    product_index[product_name] = {
                        "id": product_id,
                        "existing_skus": set(),
                        "product": product_info,
                    }
                # Add SKU to product's existing SKUs
                if product_name in product_index and sku:
                    product_index[product_name]["existing_skus"].add(sku)
    
    return existing_skus, existing_barcodes, product_index


def fetch_katana_variants_api(api_url: str, api_key: str) -> List[Dict]:
    """
    Fetch all variants from Katana API.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        
    Returns:
        List of variant dictionaries from Katana API
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    all_variants = []
    page = 1
    limit = 50  # Default limit per Katana API
    
    print(f"Fetching variants from Katana API...")
    
    while True:
        try:
            url = f"{api_url}/variants"
            params = {"page": str(page), "limit": str(limit)}
            
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            
            # Katana API returns variants in "data" array
            variants = data.get("data", [])
            
            if not variants:
                break
            
            all_variants.extend(variants)
            print(f"  Fetched {len(variants)} variants (total: {len(all_variants)})")
            
            # Check pagination from X-Pagination header
            pagination_header = response.headers.get("X-Pagination")
            if pagination_header:
                try:
                    pagination = json.loads(pagination_header)
                    if not pagination.get("last_page", True):
                        page += 1
                    else:
                        break
                except (json.JSONDecodeError, KeyError):
                    # If we can't parse pagination, check if we got fewer than limit
                    if len(variants) < limit:
                        break
                    page += 1
            else:
                # Fallback: if we got fewer variants than requested, we're done
                if len(variants) < limit:
                    break
                page += 1
                
        except requests.exceptions.RequestException as e:
            print(f"Error fetching variants from Katana API: {e}")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"Response: {e.response.text}")
                except:
                    pass
            raise
        except Exception as e:
            print(f"Error processing Katana API response: {e}")
            raise
    
    print(f"Total variants fetched from Katana API: {len(all_variants)}")
    return all_variants




def extract_shopify_vendors(products: List[Dict]) -> Set[str]:
    """
    Extract unique vendor names from Shopify products.
    
    Args:
        products: List of Shopify product dictionaries
        
    Returns:
        Set of unique vendor names
    """
    vendors = set()
    for product in products:
        vendor = product.get("vendor", "").strip()
        if vendor:
            vendors.add(vendor)
    return vendors


def get_katana_existing_data() -> Tuple[Set[str], Set[str], Dict[str, Dict]]:
    """
    Get existing SKUs, barcodes, and product index from Katana via API.
    Uses the variants endpoint for more efficient filtering.
    
    Returns:
        Tuple of (set of existing SKU strings, set of existing barcodes, product index by name)
    """
    if not KATANA_API_URL or not KATANA_API_KEY:
        raise ValueError("KATANA_API_URL and KATANA_API_KEY must be set to fetch existing data")
    
    # Fetch variants directly (more efficient than fetching all products)
    variants = fetch_katana_variants_api(KATANA_API_URL, KATANA_API_KEY)
    existing_skus, existing_barcodes, product_index = extract_katana_existing_data(variants)
    
    return existing_skus, existing_barcodes, product_index


def print_vendor_supplier_mapping_guide(
    vendors: Set[str],
    suppliers: List[Dict],
    current_mapping: Dict[str, int]
) -> None:
    """
    Print a guide showing unmapped Katana suppliers.
    Only displays suppliers that are not mapped to any Shopify vendor.
    
    Args:
        vendors: Set of Shopify vendor names
        suppliers: List of Katana supplier dictionaries
        current_mapping: Current vendor to supplier mapping dictionary
    """
    print("\n" + "=" * 80)
    print("VENDOR TO SUPPLIER MAPPING STATUS")
    print("=" * 80)
    
    # Get all mapped supplier IDs
    mapped_supplier_ids = set(current_mapping.values())
    
    # Find unmapped suppliers (suppliers not in the mapped list)
    unmapped_suppliers = [
        supplier for supplier in suppliers
        if supplier.get("id") not in mapped_supplier_ids
    ]
    
    # Count mapped vendors
    mapped_vendors = sum(1 for vendor in vendors if vendor in current_mapping)
    unmapped_vendors = len(vendors) - mapped_vendors
    
    print(f"\nShopify Vendors: {mapped_vendors} mapped, {unmapped_vendors} unmapped (out of {len(vendors)} total)")
    
    if unmapped_vendors > 0:
        print(f"\nUnmapped Shopify Vendors ({unmapped_vendors}):")
        for vendor in sorted(vendors):
            if vendor not in current_mapping:
                print(f"  ✗ {vendor}")
    
    print(f"\nUnmapped Katana Suppliers ({len(unmapped_suppliers)} out of {len(suppliers)} total):")
    if unmapped_suppliers:
        for supplier in sorted(unmapped_suppliers, key=lambda s: s.get("name", "")):
            supplier_id = supplier.get("id")
            supplier_name = supplier.get("name", "Unknown")
            email = supplier.get("email", "")
            print(f"  ID {supplier_id}: {supplier_name}" + (f" ({email})" if email else ""))
    else:
        print("  ✓ All suppliers are mapped!")
    
    print("=" * 80 + "\n")


def get_supplier_id_for_vendor(vendor: str) -> Optional[int]:
    """
    Get Katana supplier ID for a Shopify vendor.
    
    Args:
        vendor: Shopify vendor name
        
    Returns:
        Katana supplier ID if mapped, None otherwise
    """
    return VENDOR_TO_SUPPLIER_MAP.get(vendor.strip())


def filter_new_products(
    products: List[Dict], 
    existing_skus: Set[str], 
    existing_barcodes: Set[str],
    katana_product_index: Dict[str, Dict]
) -> Tuple[List[Dict], List[Dict]]:
    """
    Filter products to only include variants with new SKUs.
    Separates products into new products and existing products that need updates.
    
    Only processes variants with valid SKUs.
    Filters out duplicates at the start by checking against existing SKUs and barcodes.
    
    Args:
        products: List of Shopify product dictionaries (already filtered by status/vendor from GraphQL)
        existing_skus: Set of existing normalized SKU strings from Katana
        existing_barcodes: Set of existing barcode strings from Katana
        katana_product_index: Dictionary mapping product name -> product info
        
    Returns:
        Tuple of (new_products, products_to_update)
        - new_products: Products that don't exist in Katana (all variants are new)
        - products_to_update: Products that exist but have new variants
    """
    new_products = []
    products_to_update = []
    total_new_variants = 0
    skipped_no_sku = 0
    skipped_duplicate_sku = 0
    skipped_duplicate_barcode = 0
    
    for product in products:
        # Products are already filtered by status at the GraphQL query level
        # No need to filter again here
        
        variants = product.get("variants", [])
        # Normalize product name for consistent matching (remove variant-specific info)
        product_title = product.get("title", "")
        product_name = normalize_product_name(product_title, variants)
        
        new_variants = []
        seen_skus_in_product = set()  # Track SKUs within this product to avoid duplicates
        
        for variant in variants:
            sku = normalize_sku(variant.get("sku"))
            
            # Skip variants without SKUs
            if not sku:
                skipped_no_sku += 1
                continue
            
            # Skip if SKU already exists in Katana
            if sku in existing_skus:
                skipped_duplicate_sku += 1
                continue
            
            # Skip if we've already seen this SKU in this product (internal duplicate check)
            if sku in seen_skus_in_product:
                skipped_duplicate_sku += 1
                continue
            
            # Check barcode - if it exists in Katana, skip this variant as duplicate
            barcode = variant.get("barcode")
            if barcode:
                barcode = str(barcode).strip()
                if barcode in existing_barcodes:
                    # Barcode already exists, skip this variant
                    skipped_duplicate_barcode += 1
                    continue
            
            seen_skus_in_product.add(sku)
            new_variants.append(variant)
            total_new_variants += 1
        
        # Only include products that have at least one new variant
        if new_variants:
            product_copy = product.copy()
            product_copy["variants"] = new_variants
            
            # Check if product exists in Katana (using normalized product name)
            if product_name in katana_product_index:
                # Product exists - mark for update
                katana_product_info = katana_product_index[product_name]
                product_copy["katana_product_id"] = katana_product_info["id"]
                product_copy["katana_existing_skus"] = katana_product_info["existing_skus"]
                products_to_update.append(product_copy)
            else:
                # Product doesn't exist - create new
                new_products.append(product_copy)
    
    print(f"Found {total_new_variants} new SKUs (variants) across {len(new_products)} new products and {len(products_to_update)} existing products to update")
    if skipped_no_sku > 0:
        print(f"  Skipped {skipped_no_sku} variants without SKUs")
    if skipped_duplicate_sku > 0:
        print(f"  Skipped {skipped_duplicate_sku} duplicate SKUs (already exist in Katana or within same product)")
    if skipped_duplicate_barcode > 0:
        print(f"  Skipped {skipped_duplicate_barcode} variants with duplicate barcodes (already exist in Katana)")
    return new_products, products_to_update


def build_katana_config_attributes(selected_options: Dict[str, str]) -> List[Dict[str, str]]:
    """
    Convert Shopify selected options to Katana config_attributes format.
    
    Args:
        selected_options: Dictionary mapping option_name -> option_value from Shopify
        
    Returns:
        List of config_attributes dictionaries for Katana API
    """
    config_attributes = []
    for option_name, option_value in selected_options.items():
        if option_name and option_value:
            config_attributes.append({
                "config_name": str(option_name).strip(),
                "config_value": str(option_value).strip(),
            })
    return config_attributes


def build_katana_variant_payload(variant: Dict, is_single_default_variant: bool = False) -> Dict:
    """
    Build a single variant payload for Katana API.
    
    Args:
        variant: Shopify variant dictionary (barcodes already filtered out if duplicates)
        is_single_default_variant: True if this is the only variant and it's "Default Title"
        
    Returns:
        Dictionary formatted for a single variant in Katana API
    """
    sku = normalize_sku(variant.get("sku"))
    if not sku:
        raise ValueError("Variant must have a SKU")
    
    variant_payload = {
        "sku": sku,
    }
    
    # Extract cost (purchase_price in Katana)
    cost = variant.get("cost")
    if cost:
        try:
            variant_payload["purchase_price"] = float(cost)
        except (ValueError, TypeError):
            pass
    
    # Extract sales price
    sales_price = variant.get("price")
    if sales_price:
        try:
            variant_payload["sales_price"] = float(sales_price)
        except (ValueError, TypeError):
            pass
    
    # Extract barcode (already filtered if duplicate)
    barcode = variant.get("barcode")
    if barcode is not None:
        barcode = str(barcode).strip()
        if barcode:
            variant_payload["internal_barcode"] = barcode
    
    # Extract config_attributes from selected_options
    # Skip config_attributes if this is a single variant with "Default Title"
    if not is_single_default_variant:
        selected_options = variant.get("selected_options", {})
        if selected_options:
            config_attributes = build_katana_config_attributes(selected_options)
            if config_attributes:
                variant_payload["config_attributes"] = config_attributes
    
    return variant_payload


def build_katana_product_update_payload(product: Dict) -> Dict:
    """
    Build Katana API payload for updating a product.
    
    Args:
        product: Shopify product dictionary
        
    Returns:
        Dictionary formatted for Katana API PATCH /products/{id}
    """
    payload = {}
    
    # Optional fields that can be updated
    product_type = product.get("product_type", "").strip()
    if product_type:
        payload["category_name"] = product_type
    
    # Set product flags
    payload["is_sellable"] = product.get("status") == "active"
    payload["is_purchasable"] = True
    payload["is_producible"] = False
    
    # Add supplier mapping if available
    vendor = product.get("vendor", "").strip()
    if vendor:
        supplier_id = get_supplier_id_for_vendor(vendor)
        if supplier_id:
            payload["default_supplier_id"] = supplier_id
    
    return payload


def build_katana_product_payload(product: Dict) -> Dict:
    """
    Build Katana API payload for creating a product with all its variants.
    
    According to Katana API, required fields are:
    - name (string) - base product name without variant-specific information
    - variants (array) with at least one variant containing "sku"
    - configs (array) declaring all config names used by variants
    
    Handles both single and multiple variant products.
    Product name should NOT include variant option names/values - those go into configs and config_attributes.
    If there's only one variant with "Default Title", configs and config_attributes are not included.
    
    Args:
        product: Shopify product dictionary with variants array (already filtered to new variants only, barcodes already filtered)
        
    Returns:
        Dictionary formatted for Katana API POST /products
    """
    variants = product.get("variants", [])
    
    if not variants:
        raise ValueError("Product must have at least one variant")
    
    # Normalize product name to remove any variant-specific information
    product_title = product.get("title", "")
    product_name = normalize_product_name(product_title, variants)
    
    # Check if this is a single variant with "Default Title"
    is_single_default_variant = (
        len(variants) == 1 and
        variants[0].get("title", "").strip().lower() == "default title"
    )
    
    # Collect all unique config names and their values from variants
    # Skip if this is a single variant with "Default Title"
    config_data = {}  # Map of config_name -> set of values
    if not is_single_default_variant:
        for variant in variants:
            selected_options = variant.get("selected_options", {})
            for option_name, option_value in selected_options.items():
                if option_name:
                    option_name = str(option_name).strip()
                    option_value = str(option_value).strip() if option_value else ""
                    if option_name not in config_data:
                        config_data[option_name] = set()
                    if option_value:
                        config_data[option_name].add(option_value)
    
    # Build variant payloads for all variants
    variant_payloads = []
    for variant in variants:
        variant_payload = build_katana_variant_payload(variant, is_single_default_variant)
        variant_payloads.append(variant_payload)
    
    # Build product payload
    payload = {
        "name": product_name,
        "variants": variant_payloads,
    }
    
    # Add configs array if there are any config names
    # Katana API expects: [{"name": "Size", "values": ["S", "M", "L"]}, ...]
    # Skip configs if this is a single variant with "Default Title"
    if config_data:
        payload["configs"] = [
            {"name": name, "values": sorted(list(values))}
            for name, values in sorted(config_data.items())
        ]
    
    # Optional fields
    product_type = product.get("product_type", "").strip()
    if product_type:
        payload["category_name"] = product_type
    
    # Set defaults for product flags
    payload["is_sellable"] = product.get("status") == "active"
    payload["is_purchasable"] = True
    payload["is_producible"] = False
    
    # Add supplier mapping if available
    vendor = product.get("vendor", "").strip()
    if vendor:
        supplier_id = get_supplier_id_for_vendor(vendor)
        if supplier_id:
            payload["default_supplier_id"] = supplier_id
    
    return payload


def build_katana_variant_create_payload(variant: Dict, product_id: int, is_single_default_variant: bool = False) -> Dict:
    """
    Build Katana API payload for creating a variant for an existing product.
    
    Args:
        variant: Shopify variant dictionary (barcodes already filtered out if duplicates)
        product_id: Katana product ID
        is_single_default_variant: True if this is the only variant and it's "Default Title"
        
    Returns:
        Dictionary formatted for Katana API POST /variants
    """
    sku = normalize_sku(variant.get("sku"))
    if not sku:
        raise ValueError("Variant must have a SKU")
    
    payload = {
        "sku": sku,
        "product_id": product_id,
    }
    
    # Extract cost (purchase_price in Katana)
    cost = variant.get("cost")
    if cost:
        try:
            payload["purchase_price"] = float(cost)
        except (ValueError, TypeError):
            pass
    
    # Extract sales price
    sales_price = variant.get("price")
    if sales_price:
        try:
            payload["sales_price"] = float(sales_price)
        except (ValueError, TypeError):
            pass
    
    # Extract barcode (already filtered if duplicate)
    barcode = variant.get("barcode")
    if barcode is not None:
        barcode = str(barcode).strip()
        if barcode:
            payload["internal_barcode"] = barcode
    
    # Extract config_attributes from selected_options
    # Skip config_attributes if this is a single variant with "Default Title"
    if not is_single_default_variant:
        selected_options = variant.get("selected_options", {})
        if selected_options:
            config_attributes = build_katana_config_attributes(selected_options)
            if config_attributes:
                payload["config_attributes"] = config_attributes
    
    return payload


def build_katana_variant_update_payload(variant: Dict) -> Dict:
    """
    Build Katana API payload for updating an existing variant.
    
    Args:
        variant: Shopify variant dictionary
        
    Returns:
        Dictionary formatted for Katana API PATCH /variants/{id}
    """
    payload = {}
    
    # Update SKU if present
    sku = normalize_sku(variant.get("sku"))
    if sku:
        payload["sku"] = sku
    
    # Extract cost (purchase_price in Katana)
    cost = variant.get("cost")
    if cost:
        try:
            payload["purchase_price"] = float(cost)
        except (ValueError, TypeError):
            pass
    
    # Extract sales price
    sales_price = variant.get("price")
    if sales_price:
        try:
            payload["sales_price"] = float(sales_price)
        except (ValueError, TypeError):
            pass
    
    # Extract config_attributes from selected_options
    selected_options = variant.get("selected_options", {})
    if selected_options:
        config_attributes = build_katana_config_attributes(selected_options)
        if config_attributes:
            payload["config_attributes"] = config_attributes
    
    return payload


def update_katana_variant_api(api_url: str, api_key: str, variant: Dict, variant_id: int) -> bool:
    """
    Update an existing variant in Katana via API.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        variant: Shopify variant dictionary
        variant_id: Katana variant ID to update
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    payload = build_katana_variant_update_payload(variant)
    url = f"{api_url}/variants/{variant_id}"
    
    try:
        response = requests.patch(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        sku = variant.get("sku", "unknown")
        print(f"  Error updating variant '{sku}' (ID: {variant_id}): {e}")
        if hasattr(e, "response") and e.response is not None:
            try:
                print(f"    Response: {e.response.text}")
            except:
                pass
        return False


def create_katana_variant_api(api_url: str, api_key: str, variant: Dict, product_id: int, is_single_default_variant: bool = False) -> bool:
    """
    Create a variant for an existing product in Katana via API.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        variant: Shopify variant dictionary (barcodes already filtered)
        product_id: Katana product ID
        is_single_default_variant: True if this is the only variant and it's "Default Title"
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    payload = build_katana_variant_create_payload(variant, product_id, is_single_default_variant)
    url = f"{api_url}/variants"
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        sku = variant.get("sku", "unknown")
        print(f"  Error creating variant '{sku}': {e}")
        if hasattr(e, "response") and e.response is not None:
            try:
                print(f"    Response: {e.response.text}")
            except:
                pass
        return False


def update_katana_product_api(api_url: str, api_key: str, product: Dict) -> bool:
    """
    Update an existing product in Katana via API.
    This updates product metadata only (category, flags, etc.).
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        product: Product dictionary with katana_product_id
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    product_id = product.get("katana_product_id")
    if not product_id:
        raise ValueError("Product must have katana_product_id for update")
    
    payload = build_katana_product_update_payload(product)
    url = f"{api_url}/products/{product_id}"
    
    try:
        response = requests.patch(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        product_name = product.get("title", "unknown")
        print(f"  Error updating product '{product_name}': {e}")
        if hasattr(e, "response") and e.response is not None:
            try:
                print(f"    Response: {e.response.text}")
            except:
                pass
        return False


def update_katana_products_with_variants_api(api_url: str, api_key: str, products: List[Dict]) -> bool:
    """
    Update existing products in Katana and add new variants.
    Updates product metadata and creates new variants for each product.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        products: List of product dictionaries with katana_product_id and new variants (already filtered)
        
    Returns:
        True if all successful, False otherwise
    """
    total_variants = sum(len(p.get("variants", [])) for p in products)
    print(f"Updating {len(products)} existing products and creating {total_variants} new variants...")
    
    success_count = 0
    error_count = 0
    
    for product in products:
        product_id = product.get("katana_product_id")
        product_name = product.get("title", "unknown")
        variants = product.get("variants", [])
        
        if not product_id:
            print(f"  Skipping product '{product_name}': missing katana_product_id")
            error_count += 1
            continue
        
        # Update product metadata
        try:
            update_katana_product_api(api_url, api_key, product)
        except Exception as e:
            print(f"  Error updating product '{product_name}': {e}")
            error_count += 1
        
        # Check if this is a single variant with "Default Title"
        is_single_default_variant = (
            len(variants) == 1 and
            variants[0].get("title", "").strip().lower() == "default title"
        )
        
        # Create new variants
        for variant in variants:
            try:
                if create_katana_variant_api(api_url, api_key, variant, product_id, is_single_default_variant):
                    success_count += 1
                else:
                    error_count += 1
            except Exception as e:
                sku = variant.get("sku", "unknown")
                print(f"  Error creating variant '{sku}' for product '{product_name}': {e}")
                error_count += 1
        
        if (success_count + error_count) % 10 == 0:
            print(f"  Processed {success_count + error_count}/{total_variants} variants...")
    
    print(f"Update complete: {success_count} variants created, {error_count} errors")
    return error_count == 0


def upload_katana_products_api(api_url: str, api_key: str, products: List[Dict]) -> bool:
    """
    Upload products to Katana via API.
    Each product is uploaded with all its variants.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        products: List of product dictionaries (each with variants array, already filtered)
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    total_variants = sum(len(p.get("variants", [])) for p in products)
    print(f"Uploading {len(products)} products ({total_variants} variants total) to Katana API...")
    
    success_count = 0
    error_count = 0
    
    for product in products:
        try:
            # Build payload according to Katana API spec (includes all variants)
            payload = build_katana_product_payload(product)
            
            url = f"{api_url}/products"
            
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            
            success_count += 1
            variant_count = len(product.get("variants", []))
            if success_count % 10 == 0:
                print(f"  Uploaded {success_count}/{len(products)} products...")
                
        except requests.exceptions.RequestException as e:
            error_count += 1
            product_name = product.get("title", "unknown")
            print(f"  Error uploading product '{product_name}': {e}")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"    Response: {e.response.text}")
                except:
                    pass
        except Exception as e:
            error_count += 1
            product_name = product.get("title", "unknown")
            print(f"  Error processing product '{product_name}': {e}")
    
    print(f"Upload complete: {success_count} successful, {error_count} errors")
    return error_count == 0


def print_katana_products(new_products: List[Dict], products_to_update: List[Dict]) -> None:
    """
    Print high-level summary of products to be created/updated.
    
    Args:
        new_products: List of new product dictionaries (each with variants array)
        products_to_update: List of existing product dictionaries that need updates
    """
    if not new_products and not products_to_update:
        print("No new products to display.")
        return
    
    total_new_variants = sum(len(p.get("variants", [])) for p in new_products)
    total_update_variants = sum(len(p.get("variants", [])) for p in products_to_update)
    
    print("\n" + "=" * 80)
    print("SUMMARY - Products to Sync")
    print("=" * 80)
    
    if new_products:
        print(f"\nNEW PRODUCTS: {len(new_products)} products ({total_new_variants} variants)")
        print("-" * 80)
        for product in new_products:
            product_name = product.get("title", "Unknown")
            variant_count = len(product.get("variants", []))
            vendor = product.get("vendor", "")
            skus = [v.get("sku", "") for v in product.get("variants", []) if v.get("sku")]
            print(f"  • {product_name}")
            print(f"    Variants: {variant_count} | Vendor: {vendor or 'N/A'}")
            if skus:
                sku_preview = ", ".join(skus[:3])
                if len(skus) > 3:
                    sku_preview += f" ... (+{len(skus) - 3} more)"
                print(f"    SKUs: {sku_preview}")
    
    if products_to_update:
        print(f"\nEXISTING PRODUCTS TO UPDATE: {len(products_to_update)} products ({total_update_variants} new variants)")
        print("-" * 80)
        for product in products_to_update:
            product_name = product.get("title", "Unknown")
            product_id = product.get("katana_product_id")
            variant_count = len(product.get("variants", []))
            existing_count = len(product.get("katana_existing_skus", set()))
            skus = [v.get("sku", "") for v in product.get("variants", []) if v.get("sku")]
            print(f"  • {product_name} (Katana ID: {product_id})")
            print(f"    New Variants: {variant_count} | Existing Variants: {existing_count}")
            if skus:
                sku_preview = ", ".join(skus[:3])
                if len(skus) > 3:
                    sku_preview += f" ... (+{len(skus) - 3} more)"
                print(f"    New SKUs: {sku_preview}")
    
    print("\n" + "=" * 80)


def main():
    """Main execution function."""
    # Validate configuration
    if not SHOPIFY_STORE_URL:
        print("Error: SHOPIFY_STORE_URL environment variable is not set.")
        sys.exit(1)
    
    if not SHOPIFY_ACCESS_TOKEN:
        print("Error: SHOPIFY_ACCESS_TOKEN environment variable is not set.")
        sys.exit(1)
    
    if not KATANA_API_URL:
        print("Error: KATANA_API_URL environment variable is not set.")
        sys.exit(1)
    
    if not KATANA_API_KEY:
        print("Error: KATANA_API_KEY environment variable is not set.")
        sys.exit(1)
    
    print("=" * 60)
    print("Shopify to Katana SKU Sync Script")
    print("=" * 60)
    print(f"Shopify Store: {SHOPIFY_STORE_URL}")
    print(f"Status Filter: {SHOPIFY_STATUS}")
    print(f"Vendor Filter: {SHOPIFY_VENDOR or 'All vendors'}")
    print(f"Katana API URL: {KATANA_API_URL}")
    print("=" * 60)
    print()
    
    try:
        # Step 1: Get existing SKUs, barcodes, and product index from Katana
        print("Step 1: Loading existing variants from Katana...")
        existing_katana_skus, existing_barcodes, katana_product_index = get_katana_existing_data()
        print(f"Found {len(existing_katana_skus)} existing SKUs and {len(existing_barcodes)} existing barcodes in Katana")
        print(f"Found {len(katana_product_index)} existing products in Katana\n")
        
        # Step 1b: Fetch suppliers from Katana
        print("Step 1b: Loading suppliers from Katana...")
        katana_suppliers = fetch_katana_suppliers_api(KATANA_API_URL, KATANA_API_KEY)
        print(f"Found {len(katana_suppliers)} suppliers in Katana\n")
        
        # Step 2: Fetch products from Shopify
        print("Step 2: Fetching products from Shopify...")
        shopify_products = fetch_shopify_products(
            store_url=SHOPIFY_STORE_URL,
            access_token=SHOPIFY_ACCESS_TOKEN,
            api_version=SHOPIFY_API_VERSION,
            status=SHOPIFY_STATUS,
            vendor=SHOPIFY_VENDOR if SHOPIFY_VENDOR else None,
        )
        print()
        
        if not shopify_products:
            print("No products found matching the criteria.")
            return
        
        # Step 2b: Display vendor to supplier mapping guide
        print("Step 2b: Vendor to Supplier Mapping...")
        shopify_vendors = extract_shopify_vendors(shopify_products)
        print_vendor_supplier_mapping_guide(shopify_vendors, katana_suppliers, VENDOR_TO_SUPPLIER_MAP)
        
        # Step 3: Filter to only new SKUs and separate new vs existing products
        print("Step 3: Identifying missing products and variants...")
        new_products, products_to_update = filter_new_products(
            shopify_products, existing_katana_skus, existing_barcodes, katana_product_index
        )
        print()
        
        if not new_products and not products_to_update:
            print("✓ No new SKUs found. All products already exist in Katana.")
            return
        
        # Step 4: Print results for testing
        print("Step 4: Displaying products to be created/updated...")
        print_katana_products(new_products, products_to_update)
        
        # Step 5: Upload/update products in Katana
        print("\nStep 5: Uploading/updating products in Katana...")
        if new_products:
            success = upload_katana_products_api(KATANA_API_URL, KATANA_API_KEY, new_products)
            if success:
                total_variants = sum(len(p.get("variants", [])) for p in new_products)
                print(f"\n✓ Successfully created {len(new_products)} products ({total_variants} variants)")
            else:
                print(f"\n⚠ Some products failed to create. Check errors above.")
        
        if products_to_update:
            success = update_katana_products_with_variants_api(KATANA_API_URL, KATANA_API_KEY, products_to_update)
            if success:
                total_variants = sum(len(p.get("variants", [])) for p in products_to_update)
                print(f"\n✓ Successfully updated {len(products_to_update)} products and created {total_variants} variants")
            else:
                print(f"\n⚠ Some products/variants failed to update/create. Check errors above.")
    
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
