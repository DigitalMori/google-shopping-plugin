from typing import Any, Dict, List, Optional

from fastapi import APIRouter

from app.core.i18n import N_
from app.core.plugins import BasePlugin
from app.plugins.google_shopping.config import BRAND_KEY, CATEGORY_KEY, INCLUDE_OUT_OF_STOCK_KEY, SHIPPING_COUNTRIES_KEY
from app.plugins.google_shopping.router import MANAGE_PERMISSION
from app.plugins.google_shopping.router import router as google_shopping_router

ADMIN_TEMPLATE = "google_shopping/templates/admin.jinja2"


class GoogleShoppingPlugin(BasePlugin):
    """Product feed for Google Merchant Center: free listings and Shopping ads."""

    id = "google_shopping"
    name = "Google Shopping"
    version = "1.0.0"
    description = "Publishes your catalog to Google Merchant Center with live prices, discounts and stock."
    author = "ZenShop Team"

    def get_permissions(self) -> List[Dict[str, str]]:
        return [{"code": MANAGE_PERMISSION, "description": N_("See the Google Shopping feed and its problems")}]

    def get_api_router(self) -> Optional[APIRouter]:
        return google_shopping_router

    def get_navigation_items(self) -> List[Dict[str, Any]]:
        return [{
            "url": "/backoffice/plugins/google_shopping/feed",
            "title": N_("Google Shopping"),
            "icon": "ti ti-brand-google",
            "active_view": "google_shopping",
            "permission": MANAGE_PERMISSION,
        }]

    def get_backoffice_pages(self) -> List[Dict[str, Any]]:
        return [{"slug": "feed", "template": ADMIN_TEMPLATE, "permission": MANAGE_PERMISSION, "active_view": "google_shopping"}]

    def get_product_attributes(self) -> List[Dict[str, Any]]:
        return [{
            "key": "category",
            "label": N_("Google product category"),
            "type": "text",
            "max_length": 250,
            "description": N_("Google product category for this product (id or full path). Empty uses the default of the plugin settings."),
        }]

    def get_extra_settings_schema(self) -> List[Dict[str, Any]]:
        return [
            {
                "key": CATEGORY_KEY,
                "label": N_("Default Google product category"),
                "type": "text",
                "default": "",
                "description": N_("Optional. Google product category (id or full path) for products that have none, e.g. 1604 or Apparel & Accessories > Clothing."),
            },
            {
                "key": BRAND_KEY,
                "label": N_("Default brand"),
                "type": "text",
                "default": "",
                "description": N_("Optional. Brand sent for products without one; empty uses the store name."),
            },
            {
                "key": SHIPPING_COUNTRIES_KEY,
                "label": N_("Countries to quote shipping for"),
                "type": "text",
                "default": "",
                "description": N_("Optional. Country codes separated by commas (e.g. IT, DE, FR). Each item then carries the shipping cost your store would charge for it. Empty leaves shipping to Merchant Center."),
            },
            {
                "key": INCLUDE_OUT_OF_STOCK_KEY,
                "label": N_("Include out-of-stock products"),
                "type": "boolean",
                "default": True,
                "description": N_("Send products without stock marked as out of stock. Turn it off to leave them out of the feed."),
            },
        ]
