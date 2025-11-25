"""
Katana API client.

Handles all interactions with the Katana MRP API for fetching and creating products/variants.
"""

import json
from typing import Set, List, Dict, Tuple
import requests
from .normalizers import normalize_sku
from .rate_limiter import make_rate_limited_request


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
            
            response = make_rate_limited_request("get", url, headers, params=params)
            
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
                    total_pages = pagination.get("total_pages", 1)
                    current_page = pagination.get("page", page)
                    last_page_value = pagination.get("last_page", True)
                    total_records = pagination.get("total_records", len(all_variants))
                    
                    # Handle both boolean and string values for last_page
                    # Katana API returns "true"/"false" as strings in the X-Pagination header
                    if isinstance(last_page_value, str):
                        is_last_page = last_page_value.lower() == "true"
                    else:
                        is_last_page = bool(last_page_value)
                    
                    # If last_page is True, we're done
                    if is_last_page:
                        break
                    # Otherwise, continue to next page
                    page += 1
                except (json.JSONDecodeError, KeyError) as e:
                    # If we can't parse pagination, check if we got fewer than limit
                    if len(variants) < limit:
                        break
                    # If we got exactly the limit, there might be more pages
                    page += 1
            else:
                # Fallback: if we got fewer variants than requested, we're done
                if len(variants) < limit:
                    break
                # If we got exactly the limit, there might be more pages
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


def extract_katana_existing_data(variants: List[Dict]) -> Tuple[Set[str], Set[str], Dict[str, Dict], Dict[str, int], Dict[str, Dict]]:
    """
    Extract existing SKUs, barcodes, product index, barcode-to-product mapping, and barcode-to-variant-info mapping from Katana variants.
    
    Args:
        variants: List of Katana variant dictionaries
        
    Returns:
        Tuple of (set of existing SKUs, set of existing barcodes, product index by name, barcode_to_product_id map, barcode_to_variant_info map)
        barcode_to_variant_info maps barcode -> {"product_id": int, "product_name": str, "variant_sku": str}
    """
    existing_skus = set()
    existing_barcodes = set()
    product_index = {}
    barcode_to_product_id = {}  # Map barcode -> product_id for finding products by barcode
    barcode_to_variant_info = {}  # Map barcode -> variant info (product_id, product_name, variant_sku)
    
    barcode_count_internal = 0
    barcode_count_registered = 0
    barcode_duplicates = []  # Track if we see duplicate barcodes in the fetched data
    
    for variant in variants:
        # Extract SKU
        sku = normalize_sku(variant.get("sku"))
        if sku:
            existing_skus.add(sku)
        
        product_id = variant.get("product_id")
        variant_id = variant.get("id")
        
        # Get product name from variant's product_or_material if available
        product_name = None
        if product_id:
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
        
        # Extract config_attributes from variant (for logging duplicate barcodes)
        config_attributes = variant.get("config_attributes", [])
        
        # Extract barcodes (both internal_barcode and registered_barcode)
        # Katana can have both, and we need to check against both to prevent duplicates
        internal_barcode = variant.get("internal_barcode")
        if internal_barcode:
            internal_barcode = str(internal_barcode).strip()
            if internal_barcode:
                if internal_barcode in existing_barcodes:
                    # This barcode was already seen - log it for debugging
                    barcode_duplicates.append({
                        "barcode": internal_barcode,
                        "variant_id": variant_id,
                        "product_id": product_id,
                        "type": "internal_barcode"
                    })
                existing_barcodes.add(internal_barcode)
                barcode_count_internal += 1
                # Map barcode to product_id for finding products by barcode
                # If barcode already mapped, don't overwrite (first occurrence wins)
                if product_id and internal_barcode not in barcode_to_product_id:
                    barcode_to_product_id[internal_barcode] = product_id
                # Map barcode to variant info (product_id, product_name, variant_sku, config_attributes)
                # If barcode already mapped, don't overwrite (first occurrence wins)
                if internal_barcode not in barcode_to_variant_info:
                    barcode_to_variant_info[internal_barcode] = {
                        "product_id": product_id,
                        "product_name": product_name or f"Product ID {product_id}",
                        "variant_sku": sku or "N/A",
                        "config_attributes": config_attributes,
                    }
        
        registered_barcode = variant.get("registered_barcode")
        if registered_barcode:
            registered_barcode = str(registered_barcode).strip()
            if registered_barcode:
                if registered_barcode in existing_barcodes:
                    # This barcode was already seen - log it for debugging
                    barcode_duplicates.append({
                        "barcode": registered_barcode,
                        "variant_id": variant_id,
                        "product_id": product_id,
                        "type": "registered_barcode"
                    })
                existing_barcodes.add(registered_barcode)
                barcode_count_registered += 1
                # Map barcode to product_id for finding products by barcode
                # If barcode already mapped, don't overwrite (first occurrence wins)
                if product_id and registered_barcode not in barcode_to_product_id:
                    barcode_to_product_id[registered_barcode] = product_id
                # Map barcode to variant info (product_id, product_name, variant_sku, config_attributes)
                # If barcode already mapped, don't overwrite (first occurrence wins)
                if registered_barcode not in barcode_to_variant_info:
                    barcode_to_variant_info[registered_barcode] = {
                        "product_id": product_id,
                        "product_name": product_name or f"Product ID {product_id}",
                        "variant_sku": sku or "N/A",
                        "config_attributes": config_attributes,
                    }
    
    # Log summary of barcode extraction
    print(f"  Extracted {len(existing_barcodes)} unique barcodes ({barcode_count_internal} internal, {barcode_count_registered} registered)")
    if barcode_duplicates:
        print(f"  WARNING: Found {len(barcode_duplicates)} duplicate barcodes in fetched variants (same barcode in multiple variants)")
        # Show first few duplicates for debugging
        for dup in barcode_duplicates[:5]:
            print(f"    - Barcode '{dup['barcode']}' ({dup['type']}) in variant {dup['variant_id']}, product {dup['product_id']}")
        if len(barcode_duplicates) > 5:
            print(f"    ... and {len(barcode_duplicates) - 5} more duplicates")
    
    return existing_skus, existing_barcodes, product_index, barcode_to_product_id, barcode_to_variant_info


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
            
            response = make_rate_limited_request("get", url, headers, params=params)
            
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
                    last_page_value = pagination.get("last_page", True)
                    
                    # Handle both boolean and string values for last_page
                    # Katana API returns "true"/"false" as strings in the X-Pagination header
                    if isinstance(last_page_value, str):
                        is_last_page = last_page_value.lower() == "true"
                    else:
                        is_last_page = bool(last_page_value)
                    
                    # If last_page is True, we're done
                    if is_last_page:
                        break
                    # Otherwise, continue to next page
                    page += 1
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


def fetch_katana_product_api(api_url: str, api_key: str, product_id: int) -> Dict:
    """
    Fetch a single product from Katana API by ID.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        product_id: Katana product ID
        
    Returns:
        Product dictionary from Katana API
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    url = f"{api_url}/products/{product_id}"
    
    try:
        response = make_rate_limited_request("get", url, headers)
        data = response.json()
        return data.get("data", {})
    except requests.exceptions.RequestException as e:
        print(f"Error fetching product {product_id} from Katana API: {e}")
        if hasattr(e, "response") and e.response is not None:
            try:
                print(f"Response: {e.response.text}")
            except:
                pass
        raise


def get_katana_existing_data(api_url: str, api_key: str) -> Tuple[Set[str], Set[str], Dict[str, Dict], Dict[str, int], Dict[str, Dict]]:
    """
    Get existing SKUs, barcodes, product index, barcode-to-product mapping, and barcode-to-variant-info mapping from Katana via API.
    Uses the variants endpoint for more efficient filtering.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
    
    Returns:
        Tuple of (set of existing SKU strings, set of existing barcodes, product index by name, barcode_to_product_id map, barcode_to_variant_info map)
    """
    if not api_url or not api_key:
        raise ValueError("KATANA_API_URL and KATANA_API_KEY must be set to fetch existing data")
    
    # Fetch variants directly (more efficient than fetching all products)
    variants = fetch_katana_variants_api(api_url, api_key)
    existing_skus, existing_barcodes, product_index, barcode_to_product_id, barcode_to_variant_info = extract_katana_existing_data(variants)
    
    return existing_skus, existing_barcodes, product_index, barcode_to_product_id, barcode_to_variant_info

