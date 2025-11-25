"""
Sync operations for uploading/updating products in Katana.

Handles the actual API calls to create and update products and variants.
"""

from typing import List, Dict, Set, Optional
import requests
from .payload_builders import (
    build_katana_product_payload,
    build_katana_product_update_payload,
    build_katana_variant_create_payload,
    build_configs_from_variants,
    merge_product_configs,
)
from .katana_client import fetch_katana_product_api
from .rate_limiter import make_rate_limited_request


def create_katana_variant_api(api_url: str, api_key: str, variant: Dict, product_id: int, is_single_default_variant: bool = False, product_name: str = None, existing_barcodes: Set[str] = None) -> bool:
    """
    Create a variant for an existing product in Katana via API.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        variant: Shopify variant dictionary (barcodes already filtered)
        product_id: Katana product ID
        is_single_default_variant: True if this is the only variant and it's "Default Title"
        product_name: Optional product name for logging
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    sku = variant.get("sku", "unknown")
    barcode = variant.get("barcode")
    if barcode:
        barcode = str(barcode).strip()
    
    # Log variant details before creating
    product_info = f" for product '{product_name}'" if product_name else ""
    print(f"  [CREATE] Creating variant SKU '{sku}'{product_info} (product_id: {product_id}, barcode: '{barcode}')")
    
    # Safety check: verify barcode doesn't exist (should have been filtered, but double-check)
    if barcode and existing_barcodes and barcode in existing_barcodes:
        print(f"  [ERROR] SAFETY CHECK FAILED: Variant SKU '{sku}' has barcode '{barcode}' that exists in Katana!")
        print(f"    [ERROR] This should have been filtered out. Product: '{product_name}', product_id: {product_id}")
        return False
    
    payload = build_katana_variant_create_payload(variant, product_id, is_single_default_variant)
    url = f"{api_url}/variants"
    
    try:
        response = make_rate_limited_request("post", url, headers, json=payload)
        print(f"  [SUCCESS] Created variant SKU '{sku}'{product_info}")
        return True
    except requests.exceptions.RequestException as e:
        print(f"  [ERROR] Error creating variant SKU '{sku}'{product_info}: {e}")
        print(f"    [ERROR] Variant details: SKU='{sku}', barcode='{barcode}', product_id={product_id}")
        # Check if barcode was in our existing_barcodes set
        if barcode and existing_barcodes:
            if barcode in existing_barcodes:
                print(f"    [ERROR] Barcode '{barcode}' WAS in existing_barcodes set - this is unexpected!")
            else:
                print(f"    [ERROR] Barcode '{barcode}' was NOT in existing_barcodes set - barcode exists in Katana but wasn't fetched!")
                print(f"    [ERROR] This indicates a problem with fetching existing barcodes from Katana API.")
        if hasattr(e, "response") and e.response is not None:
            try:
                print(f"    [ERROR] Response: {e.response.text}")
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
        response = make_rate_limited_request("patch", url, headers, json=payload)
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


def update_katana_products_with_variants_api(api_url: str, api_key: str, products: List[Dict], existing_barcodes: Set[str] = None) -> bool:
    """
    Update existing products in Katana and add new variants.
    Updates product metadata and creates new variants for each product.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        products: List of product dictionaries with katana_product_id and new variants (already filtered)
        existing_barcodes: Set of barcodes that existed at the start (for safety checks)
        
    Returns:
        True if all successful, False otherwise
    """
    # Count variants to create (all variants, including single "Default Title" variants)
    total_variants = sum(len(p.get("variants", [])) for p in products)
    
    print(f"Updating {len(products)} existing products and creating {total_variants} new variants...")
    
    success_count = 0
    error_count = 0
    
    # Track barcodes we create during this run to prevent duplicates within the same batch
    created_barcodes_in_session = set()
    
    for product in products:
        product_id = product.get("katana_product_id")
        product_name = product.get("title", "unknown")
        variants = product.get("variants", [])
        
        if not product_id:
            print(f"  Skipping product '{product_name}': missing katana_product_id")
            error_count += 1
            continue
        
        # Check if this is a single variant with "Default Title"
        # For single "Default Title" variants, we still create the variant but without config_attributes
        is_single_default_variant = (
            len(variants) == 1 and
            variants[0].get("title", "").strip().lower() == "default title"
        )
        
        # Update product configs BEFORE creating variants (if not single default variant)
        # This ensures all config names and values are declared before creating variants
        # Single default variants don't need configs since they don't have config_attributes
        if not is_single_default_variant and variants:
            try:
                # Fetch existing product to get current configs
                existing_product = fetch_katana_product_api(api_url, api_key, product_id)
                existing_configs = existing_product.get("configs", [])
                
                # Build new configs from variants
                new_configs = build_configs_from_variants(variants)
                
                if new_configs:
                    # Merge existing and new configs
                    merged_configs = merge_product_configs(existing_configs, new_configs)
                    
                    # Update product with merged configs
                    update_payload = build_katana_product_update_payload(product, merged_configs)
                    headers = {
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    }
                    url = f"{api_url}/products/{product_id}"
                    response = make_rate_limited_request("patch", url, headers, json=update_payload)
            except Exception as e:
                print(f"  Warning: Could not update configs for product '{product_name}': {e}")
                # Continue anyway - might still work if configs already exist
        
        # Update product metadata (category, flags, supplier)
        try:
            update_katana_product_api(api_url, api_key, product)
        except Exception as e:
            print(f"  Error updating product '{product_name}': {e}")
            error_count += 1
        
        # Create new variants
        # For single "Default Title" variants, we still create the variant but without config_attributes
        for variant in variants:
            try:
                sku = variant.get("sku", "unknown")
                barcode = variant.get("barcode")
                if barcode:
                    barcode = str(barcode).strip()
                
                # Log before creating variant
                print(f"  [UPDATE] Processing variant SKU '{sku}' for product '{product_name}' (product_id: {product_id})")
                print(f"    [UPDATE] Variant barcode: '{barcode}'")
                
                # Check if barcode was already created in this session
                if barcode and barcode in created_barcodes_in_session:
                    print(f"  [ERROR] Barcode '{barcode}' for variant SKU '{sku}' was already created in this session!")
                    print(f"    [ERROR] This indicates duplicate barcodes across different products in the same batch.")
                    print(f"    [ERROR] Product: '{product_name}', product_id: {product_id}")
                    print(f"    [ERROR] This is a USER ERROR: Different products have the same barcode.")
                    error_count += 1
                    continue
                
                # Check against both initial existing barcodes and barcodes created in this session
                combined_existing_barcodes = existing_barcodes.copy() if existing_barcodes else set()
                combined_existing_barcodes.update(created_barcodes_in_session)
                
                if create_katana_variant_api(api_url, api_key, variant, product_id, is_single_default_variant, product_name, combined_existing_barcodes):
                    success_count += 1
                    # Track successfully created barcode
                    if barcode:
                        created_barcodes_in_session.add(barcode)
                        print(f"    [TRACK] Added barcode '{barcode}' to session tracking")
                else:
                    error_count += 1
            except Exception as e:
                sku = variant.get("sku", "unknown")
                print(f"  [ERROR] Exception creating variant '{sku}' for product '{product_name}': {e}")
                error_count += 1
        
        if (success_count + error_count) % 10 == 0:
            print(f"  Processed {success_count + error_count}/{total_variants} variants...")
    
    print(f"Update complete: {success_count} variants created, {error_count} errors")
    return error_count == 0


def upload_katana_products_api(api_url: str, api_key: str, products: List[Dict], existing_barcodes: Set[str] = None) -> bool:
    """
    Upload products to Katana via API.
    Each product is uploaded with all its variants.
    
    Args:
        api_url: Katana API base URL
        api_key: Katana API key
        products: List of product dictionaries (each with variants array, already filtered)
        existing_barcodes: Set of barcodes that existed at the start (for safety checks)
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    
    # Count variants to create (all variants, including single "Default Title" variants)
    total_variants = sum(len(p.get("variants", [])) for p in products)
    
    print(f"Uploading {len(products)} products ({total_variants} variants total) to Katana API...")
    
    success_count = 0
    error_count = 0
    
    # Track barcodes we create during this run to prevent duplicates within the same batch
    created_barcodes_in_session = set()
    
    for product in products:
        try:
            product_name = product.get("title", "unknown")
            variants = product.get("variants", [])
            
            # Log product and variant details before uploading
            print(f"  [UPLOAD] Uploading product '{product_name}' with {len(variants)} variants")
            product_barcodes = []
            for variant in variants:
                sku = variant.get("sku", "unknown")
                barcode = variant.get("barcode")
                if barcode:
                    barcode = str(barcode).strip()
                    product_barcodes.append(barcode)
                print(f"    [UPLOAD] Variant SKU '{sku}', barcode: '{barcode}'")
            
            # Check against both initial existing barcodes and barcodes created in this session
            combined_existing_barcodes = existing_barcodes.copy() if existing_barcodes else set()
            combined_existing_barcodes.update(created_barcodes_in_session)
            
            # Safety check: verify barcodes don't exist (should have been filtered, but double-check)
            for barcode in product_barcodes:
                if barcode and barcode in combined_existing_barcodes:
                    print(f"    [ERROR] SAFETY CHECK FAILED: Product '{product_name}' has barcode '{barcode}' that exists!")
                    print(f"      [ERROR] This should have been filtered out.")
                    if barcode in created_barcodes_in_session:
                        print(f"      [ERROR] This barcode was created earlier in this session.")
                    raise ValueError(f"Barcode '{barcode}' already exists in Katana or was created earlier in this session")
            
            # Build payload according to Katana API spec (includes all variants)
            payload = build_katana_product_payload(product)
            
            url = f"{api_url}/products"
            
            response = make_rate_limited_request("post", url, headers, json=payload)
            
            success_count += 1
            variant_count = len(variants)
            print(f"  [SUCCESS] Uploaded product '{product_name}' with {variant_count} variants")
            
            # Track successfully created barcodes
            for barcode in product_barcodes:
                if barcode:
                    created_barcodes_in_session.add(barcode)
                    print(f"    [TRACK] Added barcode '{barcode}' to session tracking")
            if success_count % 10 == 0:
                print(f"  Progress: Uploaded {success_count}/{len(products)} products...")
                
        except requests.exceptions.RequestException as e:
            error_count += 1
            product_name = product.get("title", "unknown")
            variants = product.get("variants", [])
            print(f"  [ERROR] Error uploading product '{product_name}': {e}")
            print(f"    [ERROR] Product had {len(variants)} variants:")
            for variant in variants:
                sku = variant.get("sku", "unknown")
                barcode = variant.get("barcode")
                if barcode:
                    barcode = str(barcode).strip()
                print(f"      [ERROR] Variant SKU '{sku}', barcode: '{barcode}'")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"    [ERROR] Response: {e.response.text}")
                except:
                    pass
        except Exception as e:
            error_count += 1
            product_name = product.get("title", "unknown")
            print(f"  [ERROR] Error processing product '{product_name}': {e}")
    
    print(f"Upload complete: {success_count} successful, {error_count} errors")
    return error_count == 0

