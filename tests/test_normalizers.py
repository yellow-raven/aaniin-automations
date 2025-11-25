"""
Unit tests for normalizers module.
"""

import unittest
from shopify_katana_sync.normalizers import normalize_sku, normalize_product_name


class TestNormalizeSku(unittest.TestCase):
    """Test cases for normalize_sku function."""
    
    def test_normalize_sku_valid(self):
        """Test normalizing valid SKUs."""
        self.assertEqual(normalize_sku("SKU123"), "SKU123")
        self.assertEqual(normalize_sku("  SKU123  "), "SKU123")
        self.assertEqual(normalize_sku("sku-456"), "sku-456")
    
    def test_normalize_sku_empty(self):
        """Test normalizing empty SKUs."""
        self.assertIsNone(normalize_sku(None))
        self.assertIsNone(normalize_sku(""))
        self.assertIsNone(normalize_sku("   "))
    
    def test_normalize_sku_numeric(self):
        """Test normalizing numeric SKUs."""
        self.assertEqual(normalize_sku("12345"), "12345")
        self.assertEqual(normalize_sku(12345), "12345")


class TestNormalizeProductName(unittest.TestCase):
    """Test cases for normalize_product_name function."""
    
    def test_normalize_product_name_basic(self):
        """Test normalizing basic product names."""
        variants = []
        self.assertEqual(normalize_product_name("Test Product", variants), "Test Product")
        self.assertEqual(normalize_product_name("  Test Product  ", variants), "Test Product")
    
    def test_normalize_product_name_empty(self):
        """Test normalizing empty product names."""
        variants = []
        self.assertEqual(normalize_product_name("", variants), "")
        self.assertEqual(normalize_product_name("   ", variants), "")
    
    def test_normalize_product_name_with_variants(self):
        """Test normalizing product names with variants."""
        variants = [
            {"title": "Default Title", "selected_options": {"Size": "Large"}}
        ]
        self.assertEqual(normalize_product_name("Test Product", variants), "Test Product")


if __name__ == "__main__":
    unittest.main()

