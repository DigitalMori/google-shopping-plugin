"""Google Merchant Center items of a product (pure: ORM rows in, ``g:`` fields out).

One item per live, active variant. ``id`` is ``<product id>-<variant id>`` and ``item_group_id`` the product id.
Prices and stock come from the core rules (discounts, size rows), as on the storefront.
Spec: support.google.com/merchants/answer/7052112
"""

from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.size_rows import effective_variant_stock
from app.plugins.google_shopping.config import FeedConfig
from app.services.product_discount import discount_of, discounted_price

TITLE_MAX = 150
DESCRIPTION_MAX = 5000
MAX_ADDITIONAL_IMAGES = 10
GTIN_LENGTHS = (8, 12, 13, 14)
SHIPPING_SERVICE = "Standard"

# (weight kg, volume dm3, unit price) -> shipping cost of one unit, by the store's own shipping rules
ShippingQuote = Callable[[float, float, float], float]


@dataclass(frozen=True)
class FeedContext:
    base_url: str  # public store address, no trailing slash
    currency: str
    store_name: str


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("br", "p", "li", "div", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append(" ")


def plain_text(html: Optional[str]) -> str:
    if not html:
        return ""
    parser = _Text()
    try:
        parser.feed(str(html))
        parser.close()
    except Exception:
        return " ".join(str(html).split())
    return " ".join("".join(parser.parts).split())


def absolute_url(url: Any, base_url: str) -> Optional[str]:
    text = str(url or "").strip()
    if text.startswith(("https://", "http://")):
        return text
    if text.startswith("/") and not text.startswith("//"):
        return f"{base_url}{text}"
    return None


def valid_gtin(value: Any) -> Optional[str]:
    """The barcode when it is a GTIN (8, 12, 13 or 14 digits with a correct check digit), else ``None``."""
    digits = str(value or "").strip()
    if not digits.isdigit() or len(digits) not in GTIN_LENGTHS:
        return None
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return digits if (10 - total % 10) % 10 == check else None


def _money(amount: float, currency: str) -> str:
    return f"{amount:.2f} {currency}"


def _images(product: Any, variant: Any, base_url: str) -> List[str]:
    candidates = [getattr(variant, "image_url", None), *(getattr(variant, "images", None) or []),
                  getattr(product, "image_url", None), *(getattr(product, "images", None) or [])]
    urls: List[str] = []
    for candidate in candidates:
        url = absolute_url(candidate, base_url)
        if url and url not in urls:
            urls.append(url)
    return urls


def _logistics(product: Any, variant: Any, price: float) -> Tuple[float, float, float]:
    """Weight, volume and selling price of one unit, resolved as the cart does (variant over product)."""
    weight = variant.weight if getattr(variant, "weight", None) is not None else getattr(product, "weight", 0.0)
    volume = variant.volume if getattr(variant, "volume", None) is not None else getattr(product, "volume", 0.0)
    return float(weight or 0.0), float(volume or 0.0), float(price)


def is_listed(product: Any) -> bool:
    return product is not None and bool(getattr(product, "is_active", False)) and getattr(product, "archived_at", None) is None


def build_items(
    product: Any, ctx: FeedContext, config: FeedConfig,
    category: Optional[str] = None, shipping: Optional[ShippingQuote] = None,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """``(items, problems)``: the items the feed holds for ``product`` and why variants were left out."""
    if not is_listed(product):
        return [], []
    variants = [v for v in (getattr(product, "variants", None) or []) if getattr(v, "is_active", True)]
    several = len(variants) > 1
    description = plain_text(getattr(product, "description", None))[:DESCRIPTION_MAX] or product.name
    brand = getattr(getattr(product, "brand", None), "name", None) or config.default_brand or ctx.store_name or "ZenShop"
    store_category = getattr(getattr(product, "category", None), "name", None)
    currency = (ctx.currency or "EUR").upper()

    items: List[Dict[str, Any]] = []
    problems: List[str] = []
    for variant in variants:
        label = f"{product.name} ({variant.name})" if several and variant.name else product.name
        images = _images(product, variant, ctx.base_url)
        if not images:
            problems.append(f"{label}: no image")
            continue
        price = float(getattr(variant, "price", None) or product.price or 0.0)
        if price <= 0:
            problems.append(f"{label}: no price")
            continue
        stock = max(int(effective_variant_stock(variant)), 0)
        if stock <= 0 and not config.include_out_of_stock:
            continue
        sale = discounted_price(price, discount_of(product, variant))
        gtin = valid_gtin(getattr(variant, "barcode", None))
        mpn = str(getattr(variant, "sku", None) or "").strip()
        title = f"{product.name} - {variant.name}" if several and variant.name else product.name
        item: Dict[str, Any] = {
            "id": f"{product.id}-{variant.id}",
            "item_group_id": str(product.id),
            "title": title[:TITLE_MAX],
            "description": description,
            "link": f"{ctx.base_url}/catalog/{product.id}?variant={variant.id}",
            "image_link": images[0],
            "availability": "in_stock" if stock > 0 else "out_of_stock",
            "condition": "new",
            "price": _money(price, currency),
            "brand": brand[:70],
        }
        if sale < price:
            item["sale_price"] = _money(sale, currency)
        if len(images) > 1:
            item["additional_image_link"] = images[1:1 + MAX_ADDITIONAL_IMAGES]
        if gtin:
            item["gtin"] = gtin
        if mpn:
            item["mpn"] = mpn[:70]
        if not gtin and not mpn:
            item["identifier_exists"] = "no"
        if store_category:
            item["product_type"] = store_category[:750]
        google_category = category or config.default_category
        if google_category:
            item["google_product_category"] = google_category
        if shipping is not None and config.shipping_countries:
            cost = shipping(*_logistics(product, variant, sale))
            item["shipping"] = [
                {"country": country, "service": SHIPPING_SERVICE, "price": _money(cost, currency)}
                for country in config.shipping_countries
            ]
        items.append(item)
    return items, problems
