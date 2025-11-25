"""
Unit tests for payload_builders module.
"""

import unittest
from shopify_katana_sync.payload_builders import (
    build_katana_config_attributes,
    build_katana_variant_payload,
    build_katana_product_payload,
    get_supplier_id_for_vendor,
)


class TestBuildKatanaConfigAttributes(unittest.TestCase):
    """Test cases for build_katana_config_attributes function."""
    
    def test_build_config_attributes_basic(self):
        """Test building config attributes from selected options."""
        selected_options = {"Size": "Large", "Color": "Red"}
        result = build_katana_config_attributes(selected_options)
        
        self.assertEqual(len(result), 2)
        self.assertIn({"config_name": "Size", "config_value": "Large"}, result)
        self.assertIn({"config_name": "Color", "config_value": "Red"}, result)
    
    def test_build_config_attributes_empty(self):
        """Test building config attributes with empty options."""
        result = build_katana_config_attributes({})
        self.assertEqual(result, [])
    
    def test_build_config_attributes_with_whitespace(self):
        """Test building config attributes with whitespace."""
        selected_options = {"  Size  ": "  Large  ", "Color": "Red"}
        result = build_katana_config_attributes(selected_options)
        
        self.assertEqual(len(result), 2)
        self.assertIn({"config_name": "Size", "config_value": "Large"}, result)
        self.assertIn({"config_name": "Color", "config_value": "Red"}, result)


class TestBuildKatanaVariantPayload(unittest.TestCase):
    """Test cases for build_katana_variant_payload function."""
    
    def test_build_variant_payload_basic(self):
        """Test building a basic variant payload."""
        variant = {
            "sku": "SKU123",
            "price": "19.99",
            "cost": 10.50,
            "barcode": "123456789",
            "selected_options": {"Size": "Large"},
        }
        
        result = build_katana_variant_payload(variant, is_single_default_variant=False)
        
        self.assertEqual(result["sku"], "SKU123")
        self.assertEqual(result["sales_price"], 19.99)
        self.assertEqual(result["purchase_price"], 10.50)
        self.assertEqual(result["internal_barcode"], "123456789")
        self.assertIn("config_attributes", result)
    
    def test_build_variant_payload_single_default(self):
        """Test building variant payload for single default variant."""
        variant = {
            "sku": "SKU123",
            "title": "Default Title",
            "price": "19.99",
            "selected_options": {"Size": "Large"},
        }
        
        result = build_katana_variant_payload(variant, is_single_default_variant=True)
        
        self.assertEqual(result["sku"], "SKU123")
        self.assertNotIn("config_attributes", result)
    
    def test_build_variant_payload_no_sku(self):
        """Test building variant payload without SKU raises error."""
        variant = {"price": "19.99"}
        
        with self.assertRaises(ValueError):
            build_katana_variant_payload(variant)


class TestBuildKatanaProductPayload(unittest.TestCase):
    """Test cases for build_katana_product_payload function."""
    
    def test_build_product_payload_basic(self):
        """Test building a basic product payload."""
        product = {
            "title": "Test Product",
            "status": "active",
            "product_type": "Clothing",
            "vendor": "Test Vendor",
            "variants": [
                {
                    "sku": "SKU1",
                    "price": "19.99",
                    "selected_options": {"Size": "Large", "Color": "Red"},
                },
                {
                    "sku": "SKU2",
                    "price": "19.99",
                    "selected_options": {"Size": "Medium", "Color": "Blue"},
                },
            ],
        }
        
        result = build_katana_product_payload(product)
        
        self.assertEqual(result["name"], "Test Product")
        self.assertEqual(len(result["variants"]), 2)
        self.assertIn("configs", result)
        self.assertEqual(result["category_name"], "Clothing")
        self.assertTrue(result["is_sellable"])
    
    def test_build_product_payload_single_default(self):
        """Test building product payload with single default variant - one variant should be created without config_attributes."""
        product = {
            "title": "Test Product",
            "status": "active",
            "variants": [
                {
                    "sku": "SKU1",
                    "title": "Default Title",
                    "price": "19.99",
                },
            ],
        }
        
        result = build_katana_product_payload(product)
        
        self.assertEqual(result["name"], "Test Product")
        # For single "Default Title" variant, one variant is created but without config_attributes
        self.assertIn("variants", result)
        self.assertEqual(len(result["variants"]), 1)
        self.assertIn("sku", result["variants"][0])
        self.assertNotIn("config_attributes", result["variants"][0])
        self.assertNotIn("configs", result)
    
    def test_build_product_payload_no_variants(self):
        """Test building product payload without variants raises error."""
        product = {"title": "Test Product", "variants": []}
        
        with self.assertRaises(ValueError):
            build_katana_product_payload(product)


class TestGetSupplierIdForVendor(unittest.TestCase):
    """Test cases for get_supplier_id_for_vendor function."""
    
    def test_get_supplier_id_mapped(self):
        """Test getting supplier ID for mapped vendor."""
        # Using a vendor from the config
        supplier_id = get_supplier_id_for_vendor("Cheekbone Beauty")
        self.assertEqual(supplier_id, 1464475)
    
    def test_get_supplier_id_unmapped(self):
        """Test getting supplier ID for unmapped vendor."""
        supplier_id = get_supplier_id_for_vendor("Unknown Vendor")
        self.assertIsNone(supplier_id)
    
    def test_get_supplier_id_with_whitespace(self):
        """Test getting supplier ID with whitespace in vendor name."""
        supplier_id = get_supplier_id_for_vendor("  Cheekbone Beauty  ")
        self.assertEqual(supplier_id, 1464475)


if __name__ == "__main__":
    unittest.main()

