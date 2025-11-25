"""
Main entry point for Shopify to Katana sync.

Orchestrates the entire sync process.
"""

import sys
from .config import (
    SHOPIFY_STORE_URL,
    SHOPIFY_ACCESS_TOKEN,
    SHOPIFY_API_VERSION,
    SHOPIFY_STATUS,
    SHOPIFY_VENDOR,
    KATANA_API_URL,
    KATANA_API_KEY,
    VENDOR_TO_SUPPLIER_MAP,
)
from .shopify_client import fetch_shopify_products, extract_shopify_vendors
from .katana_client import get_katana_existing_data, fetch_katana_suppliers_api
from .filters import filter_new_products
from .sync import upload_katana_products_api, update_katana_products_with_variants_api
from .utils import print_vendor_supplier_mapping_guide, print_katana_products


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
        # Step 1: Get existing SKUs, barcodes, product index, barcode-to-product mapping, and barcode-to-variant-info mapping from Katana
        print("Step 1: Loading existing variants from Katana...")
        existing_katana_skus, existing_barcodes, katana_product_index, barcode_to_product_id, barcode_to_variant_info = get_katana_existing_data(
            KATANA_API_URL, KATANA_API_KEY
        )
        print(f"Found {len(existing_katana_skus)} existing SKUs and {len(existing_barcodes)} existing barcodes in Katana")
        print(f"Found {len(katana_product_index)} existing products in Katana")
        print(f"Found {len(barcode_to_product_id)} barcodes mapped to products\n")
        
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
            shopify_products, existing_katana_skus, existing_barcodes, katana_product_index, barcode_to_product_id, barcode_to_variant_info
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
            success = upload_katana_products_api(KATANA_API_URL, KATANA_API_KEY, new_products, existing_barcodes)
            if success:
                total_variants = sum(len(p.get("variants", [])) for p in new_products)
                print(f"\n✓ Successfully created {len(new_products)} products ({total_variants} variants)")
            else:
                print(f"\n⚠ Some products failed to create. Check errors above.")
        
        if products_to_update:
            success = update_katana_products_with_variants_api(KATANA_API_URL, KATANA_API_KEY, products_to_update, existing_barcodes)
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

