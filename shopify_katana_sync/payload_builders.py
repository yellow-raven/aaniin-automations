"""
Katana API payload builders.

Builds API payloads for creating and updating products and variants in Katana.
"""

from typing import List, Dict, Optional
from .normalizers import normalize_sku, normalize_product_name
from .config import VENDOR_TO_SUPPLIER_MAP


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


def get_supplier_id_for_vendor(vendor: str) -> Optional[int]:
    """
    Get Katana supplier ID for a Shopify vendor.
    
    Args:
        vendor: Shopify vendor name
        
    Returns:
        Katana supplier ID if mapped, None otherwise
    """
    return VENDOR_TO_SUPPLIER_MAP.get(vendor.strip())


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
            print(f"    [PAYLOAD] Including barcode '{barcode}' in variant payload for SKU '{sku}'")
    
    # Extract config_attributes from selected_options
    # Skip config_attributes if this is a single variant with "Default Title"
    if not is_single_default_variant:
        selected_options = variant.get("selected_options", {})
        if selected_options:
            config_attributes = build_katana_config_attributes(selected_options)
            if config_attributes:
                variant_payload["config_attributes"] = config_attributes
    
    return variant_payload


def build_katana_product_payload(product: Dict) -> Dict:
    """
    Build Katana API payload for creating a product with all its variants.
    
    According to Katana API, required fields are:
    - name (string) - base product name without variant-specific information
    - variants (array) with at least one variant containing "sku" (required by Katana)
    - configs (array) declaring all config names used by variants
    
    Handles both single and multiple variant products.
    Product name should NOT include variant option names/values - those go into configs and config_attributes.
    If there's only one variant with "Default Title", one variant is created but without config_attributes.
    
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
    # For single "Default Title" variants, we don't create any variant in Katana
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
    
    # Build configs array FIRST - all config names and values must be declared before creating variants
    # Katana API expects: [{"name": "Size", "values": ["S", "M", "L"]}, ...]
    configs_array = []
    if config_data:
        configs_array = [
            {"name": name, "values": sorted(list(values))}
            for name, values in sorted(config_data.items())
        ]
    
    # Build variant payloads for all variants
    # For single "Default Title" variants, we still need to create ONE variant (Katana requires at least 1)
    # but without config_attributes
    variant_payloads = []
    for variant in variants:
        # For single default variant, pass is_single_default_variant=True to skip config_attributes
        variant_payload = build_katana_variant_payload(variant, is_single_default_variant)
        
        # Validate that all config_attributes exist in configs (only if not single default variant)
        if not is_single_default_variant and "config_attributes" in variant_payload:
            config_attributes = variant_payload["config_attributes"]
            for attr in config_attributes:
                config_name = attr.get("config_name")
                config_value = attr.get("config_value")
                
                # Verify config name exists in configs
                config_found = False
                for config in configs_array:
                    if config["name"] == config_name:
                        # Verify config value exists in config values
                        if config_value not in config["values"]:
                            raise ValueError(
                                f"Config value '{config_value}' for config '{config_name}' "
                                f"not found in declared config values: {config['values']}"
                            )
                        config_found = True
                        break
                
                if not config_found:
                    raise ValueError(
                        f"Config name '{config_name}' not found in product configs: "
                        f"{[c['name'] for c in configs_array]}"
                    )
        
        variant_payloads.append(variant_payload)
    
    # Build product payload
    # Katana API requires variants array with at least 1 variant
    payload = {
        "name": product_name,
        "variants": variant_payloads,
    }
    
    # Add configs array if there are any config names
    # Skip configs if this is a single variant with "Default Title"
    if configs_array:
        payload["configs"] = configs_array
    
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


def build_katana_product_update_payload(product: Dict, new_configs: List[Dict] = None) -> Dict:
    """
    Build Katana API payload for updating a product.
    
    Args:
        product: Shopify product dictionary
        new_configs: Optional list of new configs to merge with existing configs
        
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
    
    # Add configs if provided (for updating product configs before adding variants)
    if new_configs:
        payload["configs"] = new_configs
    
    return payload


def merge_product_configs(existing_configs: List[Dict], new_configs: List[Dict]) -> List[Dict]:
    """
    Merge existing product configs with new configs, ensuring all values are included.
    
    Args:
        existing_configs: List of existing config dictionaries from Katana
        new_configs: List of new config dictionaries to merge
        
    Returns:
        Merged list of config dictionaries with all values
    """
    # Convert existing configs to a map for easier merging
    config_map = {}
    for config in existing_configs:
        config_name = config.get("name", "").strip()
        if config_name:
            config_map[config_name] = set(config.get("values", []))
    
    # Merge new configs
    for config in new_configs:
        config_name = config.get("name", "").strip()
        if config_name:
            new_values = set(config.get("values", []))
            if config_name in config_map:
                # Merge values
                config_map[config_name].update(new_values)
            else:
                # New config
                config_map[config_name] = new_values
    
    # Convert back to list format
    merged_configs = [
        {"name": name, "values": sorted(list(values))}
        for name, values in sorted(config_map.items())
    ]
    
    return merged_configs


def build_configs_from_variants(variants: List[Dict]) -> List[Dict]:
    """
    Build configs array from a list of variants.
    Collects all unique config names and values from variants.
    
    Args:
        variants: List of variant dictionaries with selected_options
        
    Returns:
        List of config dictionaries for Katana API
    """
    config_data = {}  # Map of config_name -> set of values
    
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
    
    if config_data:
        return [
            {"name": name, "values": sorted(list(values))}
            for name, values in sorted(config_data.items())
        ]
    
    return []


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
            print(f"    [PAYLOAD] Including barcode '{barcode}' in variant payload for SKU '{sku}'")
    
    # Extract config_attributes from selected_options
    # Skip config_attributes if this is a single variant with "Default Title"
    if not is_single_default_variant:
        selected_options = variant.get("selected_options", {})
        if selected_options:
            config_attributes = build_katana_config_attributes(selected_options)
            if config_attributes:
                payload["config_attributes"] = config_attributes
    
    return payload

