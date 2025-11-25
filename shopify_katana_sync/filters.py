"""
Product filtering logic.

Handles filtering of products to identify new vs existing products and variants.
"""

from typing import Set, List, Dict, Tuple
from .normalizers import normalize_sku, normalize_product_name
from .utils import log_skipped_variants


def filter_new_products(
    products: List[Dict], 
    existing_skus: Set[str], 
    existing_barcodes: Set[str],
    katana_product_index: Dict[str, Dict],
    barcode_to_product_id: Dict[str, int],
    barcode_to_variant_info: Dict[str, Dict]
) -> Tuple[List[Dict], List[Dict]]:
    """
    Filter products to only include variants with new SKUs.
    Separates products into new products and existing products that need updates.
    
    Only processes variants with valid SKUs.
    Filters out duplicates at the start by checking against existing SKUs and barcodes.
    Uses barcode-to-product mapping as a fallback to detect existing products when name matching fails.
    
    Args:
        products: List of Shopify product dictionaries (already filtered by status/vendor from GraphQL)
        existing_skus: Set of existing normalized SKU strings from Katana
        existing_barcodes: Set of existing barcode strings from Katana
        katana_product_index: Dictionary mapping product name -> product info
        barcode_to_product_id: Dictionary mapping barcode -> product_id (for finding products by barcode)
        barcode_to_variant_info: Dictionary mapping barcode -> variant info (product_id, product_name, variant_sku)
        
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
    
    # Track skipped variants for logging
    variants_without_sku = []
    variants_with_duplicate_barcodes = []
    
    # Build product_id to product_name mapping for logging existing products
    product_id_to_name = {}
    for product_name, product_info in katana_product_index.items():
        product_id = product_info.get("id")
        if product_id:
            product_id_to_name[product_id] = product_name
    
    # Track barcodes across ALL products in this batch to prevent duplicates within the batch
    seen_barcodes_in_batch = set()
    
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
                # Log variant details for skipped variants without SKU
                variants_without_sku.append({
                    "product_title": product_title,
                    "variant_title": variant.get("title", "Unknown"),
                    "variant_id": variant.get("id", "N/A"),
                    "barcode": variant.get("barcode", ""),
                    "vendor": product.get("vendor", ""),
                })
                continue
            
            # Skip if SKU already exists in Katana
            if sku in existing_skus:
                skipped_duplicate_sku += 1
                continue
            
            # Skip if we've already seen this SKU in this product (internal duplicate check)
            if sku in seen_skus_in_product:
                skipped_duplicate_sku += 1
                continue
            
            # Check barcode - if it exists in Katana OR in this batch, skip this variant as duplicate
            barcode = variant.get("barcode")
            if barcode:
                barcode = str(barcode).strip()
                # Check if barcode already exists in Katana
                if barcode in existing_barcodes:
                    skipped_duplicate_barcode += 1
                    # Find the existing product and variant that has this barcode
                    existing_variant_info = barcode_to_variant_info.get(barcode, {})
                    existing_product_id = existing_variant_info.get("product_id") or barcode_to_product_id.get(barcode)
                    existing_product_name = existing_variant_info.get("product_name") or "Unknown"
                    existing_variant_sku = existing_variant_info.get("variant_sku") or "N/A"
                    existing_config_attributes = existing_variant_info.get("config_attributes", [])
                    
                    # Try to get product name from product_id_to_name first (most reliable)
                    if existing_product_id:
                        if existing_product_id in product_id_to_name:
                            existing_product_name = product_id_to_name[existing_product_id]
                        elif existing_product_name == "Unknown" or existing_product_name.startswith("Product ID"):
                            # If we still don't have a good name, try to find it in product_index by ID
                            for prod_name, prod_info in katana_product_index.items():
                                if prod_info.get("id") == existing_product_id:
                                    existing_product_name = prod_name
                                    break
                            # If still not found, use the fallback
                            if existing_product_name == "Unknown" or existing_product_name.startswith("Product ID"):
                                existing_product_name = f"Product ID {existing_product_id}"
                    
                    print(f"  [FILTER] Skipping variant SKU '{sku}' with barcode '{barcode}' - barcode already exists in Katana")
                    # Log variant details for skipped variants with duplicate barcode
                    variants_with_duplicate_barcodes.append({
                        "product_title": product_title,
                        "variant_title": variant.get("title", "Unknown"),
                        "sku": sku,
                        "variant_id": variant.get("id", "N/A"),
                        "barcode": barcode,
                        "vendor": product.get("vendor", ""),
                        "reason": "Barcode already exists in Katana",
                        "existing_product_id": existing_product_id,
                        "existing_product_name": existing_product_name,
                        "existing_variant_sku": existing_variant_sku,
                        "existing_config_attributes": existing_config_attributes,
                    })
                    continue
                # Check if barcode already seen in this batch (prevent duplicates within batch)
                if barcode in seen_barcodes_in_batch:
                    skipped_duplicate_barcode += 1
                    print(f"  [FILTER] Skipping variant SKU '{sku}' with barcode '{barcode}' - barcode already seen in this batch")
                    # Log variant details for skipped variants with duplicate barcode
                    variants_with_duplicate_barcodes.append({
                        "product_title": product_title,
                        "variant_title": variant.get("title", "Unknown"),
                        "sku": sku,
                        "variant_id": variant.get("id", "N/A"),
                        "barcode": barcode,
                        "vendor": product.get("vendor", ""),
                        "reason": "Barcode already seen in this batch",
                    })
                    continue
                # Mark this barcode as seen
                seen_barcodes_in_batch.add(barcode)
                print(f"  [FILTER] Variant SKU '{sku}' with barcode '{barcode}' passed barcode check (not in existing_barcodes, not in batch)")
            
            seen_skus_in_product.add(sku)
            new_variants.append(variant)
            total_new_variants += 1
        
        # Only include products that have at least one new variant
        if new_variants:
            product_copy = product.copy()
            product_copy["variants"] = new_variants
            
            # Log filtering decision
            print(f"  [FILTER] Product '{product_title}' (normalized: '{product_name}') has {len(new_variants)} new variants (out of {len(variants)} total)")
            for variant in new_variants:
                sku = normalize_sku(variant.get("sku"))
                barcode = variant.get("barcode")
                if barcode:
                    barcode = str(barcode).strip()
                print(f"    [FILTER] New variant: SKU='{sku}', barcode='{barcode}'")
            
            # Check if product exists in Katana (using normalized product name)
            if product_name in katana_product_index:
                # Product exists - mark for update
                katana_product_info = katana_product_index[product_name]
                product_copy["katana_product_id"] = katana_product_info["id"]
                product_copy["katana_existing_skus"] = katana_product_info["existing_skus"]
                print(f"  [FILTER] Product '{product_name}' found in Katana by name (product_id: {katana_product_info['id']})")
                products_to_update.append(product_copy)
            else:
                # Product name doesn't match - check if any barcode (from ALL variants, not just new ones)
                # belongs to an existing product. This handles cases where product name normalization doesn't match.
                # We check all variants (including filtered ones) because a variant with existing barcode
                # might have been filtered out, but we still need to know the product exists.
                found_product_id = None
                found_barcode = None
                for variant in variants:  # Check all original variants, not just new_variants
                    barcode = variant.get("barcode")
                    if barcode:
                        barcode = str(barcode).strip()
                        if barcode and barcode in barcode_to_product_id:
                            found_product_id = barcode_to_product_id[barcode]
                            found_barcode = barcode
                            break
                
                if found_product_id:
                    # Found existing product by barcode - treat as existing product
                    product_copy["katana_product_id"] = found_product_id
                    # Try to get existing SKUs from product_index if we can find it by ID
                    # For now, just use empty set
                    product_copy["katana_existing_skus"] = set()
                    print(f"  [FILTER] Product '{product_name}' found in Katana by barcode '{found_barcode}' (product_id: {found_product_id})")
                    products_to_update.append(product_copy)
                else:
                    # Product doesn't exist - create new
                    print(f"  [FILTER] Product '{product_name}' is new (not found in Katana by name or barcode)")
                    new_products.append(product_copy)
    
    print(f"Found {total_new_variants} new SKUs (variants) across {len(new_products)} new products and {len(products_to_update)} existing products to update")
    if skipped_no_sku > 0:
        print(f"  Skipped {skipped_no_sku} variants without SKUs")
    if skipped_duplicate_sku > 0:
        print(f"  Skipped {skipped_duplicate_sku} duplicate SKUs (already exist in Katana or within same product)")
    if skipped_duplicate_barcode > 0:
        print(f"  Skipped {skipped_duplicate_barcode} variants with duplicate barcodes (already exist in Katana)")
    
    # Log skipped variants to files
    if variants_without_sku or variants_with_duplicate_barcodes:
        print()
        log_skipped_variants(variants_without_sku, variants_with_duplicate_barcodes)
    
    return new_products, products_to_update

