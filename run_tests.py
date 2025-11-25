#!/usr/bin/env python3
"""
Test runner script for Shopify to Katana sync.

Runs all unit tests with verbose output.
"""

import sys
import unittest

# Discover and run all tests
loader = unittest.TestLoader()
suite = loader.discover('tests', pattern='test_*.py')

runner = unittest.TextTestRunner(verbosity=2)
result = runner.run(suite)

# Exit with error code if tests failed
sys.exit(0 if result.wasSuccessful() else 1)

