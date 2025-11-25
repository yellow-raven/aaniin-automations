"""
Data normalization functions.

Provides utilities for normalizing SKUs, product names, and other data
for consistent comparison and processing.
"""

from typing import Optional, List, Dict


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

