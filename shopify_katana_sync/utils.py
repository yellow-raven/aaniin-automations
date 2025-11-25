"""
Utility functions for display and reporting.
"""

import os
from datetime import datetime
from typing import Set, List, Dict, Optional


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


def log_skipped_variants(
    variants_without_sku: List[Dict],
    variants_with_duplicate_barcodes: List[Dict],
    log_dir: str = "logs"
) -> None:
    """
    Log skipped variants to files.
    
    Args:
        variants_without_sku: List of variant dictionaries that were skipped due to missing SKU
        variants_with_duplicate_barcodes: List of variant dictionaries that were skipped due to duplicate barcodes
        log_dir: Directory to write log files to (default: "logs")
    """
    # Create log directory if it doesn't exist
    os.makedirs(log_dir, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # Log variants without SKUs
    if variants_without_sku:
        log_file_no_sku = os.path.join(log_dir, f"variants_without_sku_{timestamp}.log")
        with open(log_file_no_sku, 'w', encoding='utf-8') as f:
            f.write(f"Variants Without SKUs - {datetime.now().isoformat()}\n")
            f.write("=" * 80 + "\n\n")
            f.write(f"Total: {len(variants_without_sku)}\n\n")
            
            for variant_info in variants_without_sku:
                product_title = variant_info.get("product_title", "Unknown")
                variant_title = variant_info.get("variant_title", "Unknown")
                variant_id = variant_info.get("variant_id", "N/A")
                barcode = variant_info.get("barcode", "")
                vendor = variant_info.get("vendor", "")
                
                f.write(f"Product: {product_title}\n")
                f.write(f"  Variant Title: {variant_title}\n")
                f.write(f"  Variant ID: {variant_id}\n")
                f.write(f"  Vendor: {vendor}\n")
                if barcode:
                    f.write(f"  Barcode: {barcode}\n")
                f.write("\n")
        
        print(f"  Logged {len(variants_without_sku)} variants without SKUs to {log_file_no_sku}")
    
    # Log variants with duplicate barcodes
    if variants_with_duplicate_barcodes:
        log_file_dup_barcode = os.path.join(log_dir, f"variants_with_duplicate_barcodes_{timestamp}.log")
        with open(log_file_dup_barcode, 'w', encoding='utf-8') as f:
            f.write(f"Variants With Duplicate Barcodes - {datetime.now().isoformat()}\n")
            f.write("=" * 80 + "\n\n")
            f.write(f"Total: {len(variants_with_duplicate_barcodes)}\n\n")
            
            for variant_info in variants_with_duplicate_barcodes:
                product_title = variant_info.get("product_title", "Unknown")
                variant_title = variant_info.get("variant_title", "Unknown")
                sku = variant_info.get("sku", "")
                variant_id = variant_info.get("variant_id", "N/A")
                barcode = variant_info.get("barcode", "")
                vendor = variant_info.get("vendor", "")
                reason = variant_info.get("reason", "Unknown")
                existing_product_id = variant_info.get("existing_product_id")
                existing_product_name = variant_info.get("existing_product_name", "Unknown")
                existing_variant_sku = variant_info.get("existing_variant_sku", "N/A")
                existing_config_attributes = variant_info.get("existing_config_attributes", [])
                
                f.write(f"Product: {product_title}\n")
                f.write(f"  Variant Title: {variant_title}\n")
                f.write(f"  SKU: {sku}\n")
                f.write(f"  Variant ID: {variant_id}\n")
                f.write(f"  Barcode: {barcode}\n")
                f.write(f"  Vendor: {vendor}\n")
                f.write(f"  Reason: {reason}\n")
                if existing_product_id:
                    f.write(f"  Existing Product in Katana:\n")
                    f.write(f"    Product Name: {existing_product_name}\n")
                    f.write(f"    Product ID: {existing_product_id}\n")
                    f.write(f"    Variant SKU: {existing_variant_sku}\n")
                    if existing_config_attributes:
                        f.write(f"    Config Options:\n")
                        for config_attr in existing_config_attributes:
                            config_name = config_attr.get("config_name", "")
                            config_value = config_attr.get("config_value", "")
                            if config_name and config_value:
                                f.write(f"      - {config_name}: {config_value}\n")
                    else:
                        f.write(f"    Config Options: None\n")
                f.write("\n")
        
        print(f"  Logged {len(variants_with_duplicate_barcodes)} variants with duplicate barcodes to {log_file_dup_barcode}")

