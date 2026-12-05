"""Plugin configuration read from the store ``extra_settings`` (SRP: parsing only, no I/O)."""

from dataclasses import dataclass
from typing import Any, Mapping, Tuple

CATEGORY_KEY = "google_shopping_default_category"
BRAND_KEY = "google_shopping_default_brand"
INCLUDE_OUT_OF_STOCK_KEY = "google_shopping_include_out_of_stock"
SHIPPING_COUNTRIES_KEY = "google_shopping_shipping_countries"
MAX_SHIPPING_COUNTRIES = 40


def parse_countries(value: Any) -> Tuple[str, ...]:
    """ISO 3166-1 alpha-2 codes from ``"it, de FR"``: invalid and repeated codes are dropped."""
    codes: list = []
    for part in str(value or "").replace(";", ",").replace(" ", ",").split(","):
        code = part.strip().upper()
        if len(code) == 2 and code.isalpha() and code not in codes:
            codes.append(code)
    return tuple(codes[:MAX_SHIPPING_COUNTRIES])


def _as_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


@dataclass(frozen=True)
class FeedConfig:
    default_category: str = ""   # Google product category (id or full path) used when a product has none
    default_brand: str = ""      # brand used when a product has none; empty: the store name
    include_out_of_stock: bool = True
    shipping_countries: Tuple[str, ...] = ()   # countries the feed quotes shipping for (empty: left to Merchant Center)

    @classmethod
    def from_settings(cls, extra: Mapping[str, Any]) -> "FeedConfig":
        return cls(
            default_category=str(extra.get(CATEGORY_KEY) or "").strip()[:250],
            default_brand=str(extra.get(BRAND_KEY) or "").strip()[:70],
            include_out_of_stock=_as_bool(extra.get(INCLUDE_OUT_OF_STOCK_KEY), True),
            shipping_countries=parse_countries(extra.get(SHIPPING_COUNTRIES_KEY)),
        )
