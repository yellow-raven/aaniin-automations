"""
Shopify API client.

Handles all interactions with the Shopify GraphQL API for fetching products.
"""

from typing import Set, List, Dict, Optional
import requests


def build_graphql_query(cursor: Optional[str] = None, status: str = "ACTIVE", vendor: Optional[str] = None, first: int = 250) -> str:
    """
    Build GraphQL query for fetching products.
    
    Args:
        cursor: Pagination cursor
        status: Product status (ACTIVE, ARCHIVED, DRAFT)
        vendor: Vendor filter
        first: Number of products per page
        
    Returns:
        GraphQL query string
    """
    # Build query filter - escape quotes in vendor name
    query_filter_parts = [f"status:{status}"]
    if vendor:
        # Escape quotes in vendor name for GraphQL query string
        vendor_escaped = vendor.replace('"', '\\"')
        query_filter_parts.append(f'vendor:{vendor_escaped}')
    
    query_filter = " ".join(query_filter_parts)
    
    # Build pagination argument
    pagination_args = [f"first: {first}"]
    if cursor:
        # Escape quotes in cursor for GraphQL
        cursor_escaped = cursor.replace('"', '\\"')
        pagination_args.append(f'after: "{cursor_escaped}"')
    pagination = ", ".join(pagination_args)
    
    query = f"""
    {{
      products(query: "{query_filter}", {pagination}) {{
        pageInfo {{
          hasNextPage
          endCursor
        }}
        edges {{
          node {{
            id
            title
            status
            vendor
            productType
            tags
            options {{
              name
            }}
            variants(first: 250) {{
              edges {{
                node {{
                  id
                  sku
                  barcode
                  title
                  selectedOptions {{
                    name
                    value
                  }}
                  inventoryItem {{
                    unitCost {{
                      amount
                    }}
                    countryCodeOfOrigin
                  }}
                  price
                  compareAtPrice
                }}
              }}
            }}
          }}
        }}
      }}
    }}
    """
    return query


def normalize_graphql_product(graphql_product: Dict) -> Dict:
    """
    Normalize GraphQL product structure to match REST API format.
    
    Args:
        graphql_product: Product node from GraphQL response
        
    Returns:
        Normalized product dictionary matching REST API format
    """
    # Extract product options (option names)
    product_options = graphql_product.get("options", [])
    option_names = [opt.get("name", "") for opt in product_options if opt.get("name")]
    
    variants = []
    for variant_edge in graphql_product.get("variants", {}).get("edges", []):
        variant_node = variant_edge.get("node", {})
        inventory_item = variant_node.get("inventoryItem", {})
        unit_cost = inventory_item.get("unitCost", {})
        
        # Extract selected options (option values)
        selected_options = variant_node.get("selectedOptions", [])
        option_values = {}
        for selected_opt in selected_options:
            opt_name = selected_opt.get("name", "")
            opt_value = selected_opt.get("value", "")
            if opt_name and opt_value:
                option_values[opt_name] = opt_value
        
        variants.append({
            "id": variant_node.get("id", ""),
            "sku": variant_node.get("sku", ""),
            "barcode": variant_node.get("barcode", ""),
            "title": variant_node.get("title", ""),
            "price": variant_node.get("price", ""),
            "compare_at_price": variant_node.get("compareAtPrice"),
            "origin_country_code": inventory_item.get("countryCodeOfOrigin", ""),
            "cost": unit_cost.get("amount") if unit_cost else None,
            "selected_options": option_values,  # Map of option_name -> option_value
        })
    
    return {
        "id": graphql_product.get("id", ""),
        "title": graphql_product.get("title", ""),
        "status": graphql_product.get("status", "").lower(),
        "vendor": graphql_product.get("vendor", ""),
        "product_type": graphql_product.get("productType", ""),
        "tags": graphql_product.get("tags", []),
        "options": option_names,  # List of option names
        "variants": variants,
    }


def fetch_shopify_products(
    store_url: str,
    access_token: str,
    api_version: str,
    status: str = "active",
    vendor: Optional[str] = None,
    limit: int = 250,
) -> List[Dict]:
    """
    Fetch products from Shopify GraphQL API with filters.
    
    Args:
        store_url: Shopify store URL (without https://)
        access_token: Shopify API access token
        api_version: Shopify API version
        status: Product status filter (active, archived, draft)
        vendor: Vendor filter (None means all vendors)
        limit: Number of products per page (max 250)
        
    Returns:
        List of product dictionaries from Shopify API (normalized to REST format)
    """
    graphql_url = f"https://{store_url}/admin/api/{api_version}/graphql.json"
    headers = {
        "X-Shopify-Access-Token": access_token,
        "Content-Type": "application/json",
    }
    
    # Convert status to GraphQL enum format
    status_map = {
        "active": "ACTIVE",
        "archived": "ARCHIVED",
        "draft": "DRAFT",
    }
    graphql_status = status_map.get(status.lower(), "ACTIVE")
    
    all_products = []
    cursor = None
    
    print(f"Fetching products from Shopify GraphQL API (status: {status}, vendor: {vendor or 'all'})...")
    
    while True:
        query = build_graphql_query(
            cursor=cursor,
            status=graphql_status,
            vendor=vendor,
            first=limit,
        )
        
        payload = {"query": query}
        
        try:
            response = requests.post(
                graphql_url,
                headers=headers,
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            
            data = response.json()
            
            # Check for GraphQL errors
            if "errors" in data:
                error_messages = [err.get("message", "") for err in data["errors"]]
                raise Exception(f"GraphQL errors: {', '.join(error_messages)}")
            
            products_data = data.get("data", {}).get("products", {})
            page_info = products_data.get("pageInfo", {})
            edges = products_data.get("edges", [])
            
            if not edges:
                break
            
            # Normalize GraphQL response to REST API format
            for edge in edges:
                product_node = edge.get("node", {})
                normalized_product = normalize_graphql_product(product_node)
                all_products.append(normalized_product)
            
            print(f"  Fetched {len(edges)} products (total: {len(all_products)})")
            
            # Check for next page
            if not page_info.get("hasNextPage", False):
                break
            
            cursor = page_info.get("endCursor")
            if not cursor:
                break
                
        except requests.exceptions.RequestException as e:
            print(f"Error fetching products from Shopify: {e}")
            if hasattr(e, "response") and e.response is not None:
                try:
                    print(f"Response: {e.response.text}")
                except:
                    pass
            raise
        except Exception as e:
            print(f"Error processing GraphQL response: {e}")
            raise
    
    print(f"Total products fetched from Shopify: {len(all_products)}")
    return all_products


def extract_shopify_vendors(products: List[Dict]) -> Set[str]:
    """
    Extract unique vendor names from Shopify products.
    
    Args:
        products: List of Shopify product dictionaries
        
    Returns:
        Set of unique vendor names
    """
    vendors = set()
    for product in products:
        vendor = product.get("vendor", "").strip()
        if vendor:
            vendors.add(vendor)
    return vendors

