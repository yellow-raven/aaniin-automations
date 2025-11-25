"""
Unit tests for filters module.
"""

import unittest
from shopify_katana_sync.filters import filter_new_products


class TestFilterNewProducts(unittest.TestCase):
    """Test cases for filter_new_products function."""
    
    def test_filter_new_products_all_new(self):
        """Test filtering when all products are new."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},
                    {"sku": "SKU2", "barcode": "456"},
                ],
            },
        ]
        existing_skus = set()
        existing_barcodes = set()
        katana_product_index = {}
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 1)
        self.assertEqual(len(products_to_update), 0)
        self.assertEqual(len(new_products[0]["variants"]), 2)
    
    def test_filter_new_products_duplicate_sku(self):
        """Test filtering when SKU already exists."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},
                    {"sku": "SKU2", "barcode": "456"},
                ],
            },
        ]
        existing_skus = {"SKU1"}
        existing_barcodes = set()
        katana_product_index = {}
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 1)
        self.assertEqual(len(new_products[0]["variants"]), 1)
        self.assertEqual(new_products[0]["variants"][0]["sku"], "SKU2")
    
    def test_filter_new_products_duplicate_barcode(self):
        """Test filtering when barcode already exists."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},
                    {"sku": "SKU2", "barcode": "456"},
                ],
            },
        ]
        existing_skus = set()
        existing_barcodes = {"123"}
        katana_product_index = {}
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 1)
        self.assertEqual(len(new_products[0]["variants"]), 1)
        self.assertEqual(new_products[0]["variants"][0]["sku"], "SKU2")
    
    def test_filter_new_products_existing_product(self):
        """Test filtering when product exists but has new variants."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},
                    {"sku": "SKU2", "barcode": "456"},
                ],
            },
        ]
        existing_skus = set()
        existing_barcodes = set()
        katana_product_index = {
            "Product 1": {
                "id": 1,
                "existing_skus": {"SKU0"},
                "product": {},
            },
        }
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 0)
        self.assertEqual(len(products_to_update), 1)
        self.assertEqual(products_to_update[0]["katana_product_id"], 1)
        self.assertEqual(len(products_to_update[0]["variants"]), 2)
    
    def test_filter_new_products_no_sku(self):
        """Test filtering when variant has no SKU."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "", "barcode": "123"},
                    {"sku": "SKU2", "barcode": "456"},
                ],
            },
        ]
        existing_skus = set()
        existing_barcodes = set()
        katana_product_index = {}
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 1)
        self.assertEqual(len(new_products[0]["variants"]), 1)
        self.assertEqual(new_products[0]["variants"][0]["sku"], "SKU2")
    
    def test_filter_new_products_all_duplicates(self):
        """Test filtering when all variants are duplicates."""
        products = [
            {
                "title": "Product 1",
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},
                ],
            },
        ]
        existing_skus = {"SKU1"}
        existing_barcodes = set()
        katana_product_index = {}
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, {}, {}
        )
        
        self.assertEqual(len(new_products), 0)
        self.assertEqual(len(products_to_update), 0)
    
    def test_filter_new_products_found_by_barcode(self):
        """Test filtering when product is found by barcode instead of name."""
        products = [
            {
                "title": "Product 1 (Different Name)",  # Name doesn't match
                "variants": [
                    {"sku": "SKU1", "barcode": "123"},  # But barcode exists
                    {"sku": "SKU2", "barcode": "456"},  # New variant
                ],
            },
        ]
        existing_skus = set()
        existing_barcodes = {"123"}  # Barcode exists
        katana_product_index = {}  # Product name doesn't match
        barcode_to_product_id = {"123": 42}  # But barcode maps to product ID 42
        
        new_products, products_to_update = filter_new_products(
            products, existing_skus, existing_barcodes, katana_product_index, barcode_to_product_id
        )
        
        # Should find product by barcode and treat as existing
        self.assertEqual(len(new_products), 0)
        self.assertEqual(len(products_to_update), 1)
        self.assertEqual(products_to_update[0]["katana_product_id"], 42)
        # Variant with existing barcode should be filtered out, only new variant remains
        self.assertEqual(len(products_to_update[0]["variants"]), 1)
        self.assertEqual(products_to_update[0]["variants"][0]["sku"], "SKU2")


if __name__ == "__main__":
    unittest.main()

