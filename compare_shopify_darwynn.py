#!/usr/bin/env python3
"""
Script to compare Shopify product variants with Darwynn inventory.

This script:
1. Fetches active products from Shopify
2. Loads current inventory from Darwynn (Excel format)
3. Identifies inventory items in Darwynn that don't correspond to active Shopify products
4. Generates a report of discrepancies

The comparison is done primarily on SKU, with barcode/alias as a fallback.
"""

import os
import sys
from typing import Set, Tuple
from datetime import datetime
import pandas as pd
from dotenv import load_dotenv

# Import from existing modules
from shopify_katana_sync.shopify_client import fetch_shopify_products

# Load environment variables
load_dotenv()

# Shopify API configuration
SHOPIFY_STORE_URL = os.getenv("SHOPIFY_STORE_URL", "").rstrip("/")
SHOPIFY_ACCESS_TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN", "")
SHOPIFY_API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2024-01")

# File paths
DARWYNN_INVENTORY_FILE = "data/darwynn/current_inventory.xlsx"
OUTPUT_FILE = f"data/darwynn/inventory_discrepancies_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"


def load_darwynn_inventory(file_path: str) -> pd.DataFrame:
    """
    Load Darwynn inventory from Excel file.
    
    Args:
        file_path: Path to the Excel file
        
    Returns:
        DataFrame with inventory data
    """
    if not os.path.exists(file_path):
        print(f"Error: {file_path} not found.")
        sys.exit(1)
    
    try:
        df = pd.read_excel(file_path, engine='openpyxl')
        print(f"Loaded {len(df)} items from {file_path}")
        return df
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        sys.exit(1)


def extract_shopify_skus_and_barcodes(products: list) -> Tuple[Set[str], Set[str]]:
    """
    Extract all SKUs and barcodes from Shopify products.
    
    Args:
        products: List of Shopify product dictionaries
        
    Returns:
        Tuple of (set of SKUs, set of barcodes)
    """
    skus = set()
    barcodes = set()
    
    for product in products:
        # Only consider active products
        if product.get("status") != "active":
            continue
            
        variants = product.get("variants", [])
        for variant in variants:
            # Add SKU
            sku = variant.get("sku") or ""
            sku = str(sku).strip()
            if sku:
                skus.add(sku)
            
            # Add barcode
            barcode = variant.get("barcode") or ""
            barcode = str(barcode).strip()
            if barcode:
                barcodes.add(barcode)
    
    return skus, barcodes


def compare_inventories(
    darwynn_df: pd.DataFrame,
    shopify_skus: Set[str],
    shopify_barcodes: Set[str]
) -> pd.DataFrame:
    """
    Compare Darwynn inventory with Shopify products.
    
    Identifies items in Darwynn that don't have a corresponding active product in Shopify.
    
    Args:
        darwynn_df: DataFrame with Darwynn inventory
        shopify_skus: Set of active Shopify SKUs
        shopify_barcodes: Set of active Shopify barcodes
        
    Returns:
        DataFrame with discrepancies
    """
    # Ensure columns exist and convert to string
    darwynn_df['Product SKU'] = darwynn_df['Product SKU'].astype(str).str.strip()
    darwynn_df['Product SKU Alias'] = darwynn_df['Product SKU Alias'].astype(str).str.strip()
    
    # Check for matches
    darwynn_df['sku_match'] = darwynn_df['Product SKU'].isin(shopify_skus)
    darwynn_df['alias_sku_match'] = darwynn_df['Product SKU Alias'].isin(shopify_skus)
    darwynn_df['alias_barcode_match'] = darwynn_df['Product SKU Alias'].isin(shopify_barcodes)
    
    # Any match means the item exists in Shopify
    darwynn_df['has_match'] = (
        darwynn_df['sku_match'] | 
        darwynn_df['alias_sku_match'] | 
        darwynn_df['alias_barcode_match']
    )
    
    # Filter to only discrepancies (no match)
    discrepancies = darwynn_df[~darwynn_df['has_match']].copy()
    
    # Add reason column
    def get_reason(row):
        sku = row['Product SKU']
        alias = row['Product SKU Alias']
        if alias and alias != 'nan' and alias != '':
            return f"SKU not found in active Shopify products (checked SKU: {sku}, Alias: {alias})"
        return f"SKU not found in active Shopify products (SKU: {sku})"
    
    discrepancies['Reason'] = discrepancies.apply(get_reason, axis=1)
    
    # Select relevant columns for output
    output_columns = [
        'Product SKU',
        'Product SKU Alias',
        'Product Name',
        'Warehouse',
        'Total Qty',
        'Available',
        'Allocated',
        'On Hold',
        'Attribute1',
        'Attribute2',
        'Reason',
        'Owner ID',
        'Owner Name',
    ]
    
    # Only include columns that exist
    available_columns = [col for col in output_columns if col in discrepancies.columns]
    result = discrepancies[available_columns].copy()
    
    return result


def write_discrepancies_report(discrepancies: pd.DataFrame, output_file: str) -> None:
    """
    Write discrepancies report to CSV file.
    
    Args:
        discrepancies: DataFrame with discrepancies
        output_file: Output CSV file path
    """
    if len(discrepancies) == 0:
        print("\n✓ No discrepancies found! All Darwynn inventory items match active Shopify products.")
        return
    
    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    discrepancies.to_csv(output_file, index=False)
    print(f"\n✓ Exported {len(discrepancies)} discrepancies to {output_file}")


def print_summary(
    darwynn_df: pd.DataFrame,
    shopify_products: list,
    shopify_skus: Set[str],
    discrepancies: pd.DataFrame
) -> None:
    """
    Print summary statistics.
    
    Args:
        darwynn_df: DataFrame with Darwynn inventory
        shopify_products: List of Shopify products
        shopify_skus: Set of active Shopify SKUs
        discrepancies: DataFrame with discrepancies
    """
    # Count active variants in Shopify
    active_variant_count = sum(
        len(p.get("variants", [])) 
        for p in shopify_products 
        if p.get("status") == "active"
    )
    
    print("\n" + "=" * 70)
    print("INVENTORY COMPARISON SUMMARY")
    print("=" * 70)
    print(f"Darwynn Inventory Items:         {len(darwynn_df)}")
    print(f"Active Shopify Products:         {len([p for p in shopify_products if p.get('status') == 'active'])}")
    print(f"Active Shopify Variants:         {active_variant_count}")
    print(f"Unique Active Shopify SKUs:      {len(shopify_skus)}")
    print(f"Discrepancies Found:             {len(discrepancies)}")
    
    if len(darwynn_df) > 0:
        match_rate = (1 - len(discrepancies)/len(darwynn_df)) * 100
        print(f"Match Rate:                      {match_rate:.1f}%")
    
    print("=" * 70)
    
    if len(discrepancies) > 0:
        print("\nDISCREPANCY BREAKDOWN:")
        print(f"  - Items in Darwynn not in Shopify: {len(discrepancies)}")
        
        # Group by Warehouse if column exists
        if 'Warehouse' in discrepancies.columns:
            print("\n  By Warehouse:")
            warehouse_counts = discrepancies['Warehouse'].value_counts()
            for warehouse, count in warehouse_counts.items():
                if pd.notna(warehouse) and warehouse != '':
                    print(f"    - {warehouse}: {count}")
        
        # Show total quantity of discrepant items
        if 'Total Qty' in discrepancies.columns:
            total_qty = discrepancies['Total Qty'].sum()
            print(f"\n  Total Quantity in Discrepant Items: {total_qty}")


def main():
    """Main execution function."""
    # Validate configuration
    if not SHOPIFY_STORE_URL:
        print("Error: SHOPIFY_STORE_URL environment variable is not set.")
        sys.exit(1)
    
    if not SHOPIFY_ACCESS_TOKEN:
        print("Error: SHOPIFY_ACCESS_TOKEN environment variable is not set.")
        sys.exit(1)
    
    print("=" * 70)
    print("Shopify to Darwynn Inventory Comparison")
    print("=" * 70)
    print(f"Shopify Store: {SHOPIFY_STORE_URL}")
    print("=" * 70)
    print()
    
    try:
        # Step 1: Load Darwynn inventory
        print("Step 1: Loading Darwynn inventory...")
        darwynn_df = load_darwynn_inventory(DARWYNN_INVENTORY_FILE)
        
        # Step 2: Fetch active products from Shopify
        print("\nStep 2: Fetching active products from Shopify...")
        shopify_products = fetch_shopify_products(
            store_url=SHOPIFY_STORE_URL,
            access_token=SHOPIFY_ACCESS_TOKEN,
            api_version=SHOPIFY_API_VERSION,
            status="active",
            vendor=None,
        )
        
        if not shopify_products:
            print("Warning: No products found in Shopify.")
        
        # Step 3: Extract Shopify SKUs and barcodes
        print("\nStep 3: Extracting Shopify SKUs and barcodes...")
        shopify_skus, shopify_barcodes = extract_shopify_skus_and_barcodes(shopify_products)
        print(f"  Found {len(shopify_skus)} unique SKUs and {len(shopify_barcodes)} unique barcodes")
        
        # Step 4: Compare inventories
        print("\nStep 4: Comparing inventories...")
        discrepancies = compare_inventories(
            darwynn_df,
            shopify_skus,
            shopify_barcodes
        )
        
        # Step 5: Write discrepancies report
        print("\nStep 5: Generating report...")
        write_discrepancies_report(discrepancies, OUTPUT_FILE)
        
        # Step 6: Print summary
        print_summary(darwynn_df, shopify_products, shopify_skus, discrepancies)
        
        if len(discrepancies) > 0:
            print(f"\n✓ Detailed report saved to: {OUTPUT_FILE}")
    
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
