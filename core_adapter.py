"""The only module of the plugin that touches ZenShop internals (unit of work, settings, products)."""

import hmac
from typing import Any, Callable, Dict, List, Optional

from app.core.collaborators import get_shipping_service, product_plugin_attributes_for
from app.core.config import settings
from app.core.security import derive_cryptographic_key
from app.core.uow import SqlAlchemyUnitOfWork
from app.db.models import ProductORM
from app.plugins.google_shopping.config import FeedConfig
from app.plugins.google_shopping.item_builder import FeedContext


def public_base_url() -> str:
    return str(settings.PUBLIC_BASE_URL).rstrip("/")


def feed_key() -> str:
    """Secret part of the feed URL, derived from the application secret (stable, nothing to store)."""
    return derive_cryptographic_key("google-shopping-feed", length=16).hex()


def feed_key_matches(candidate: Optional[str]) -> bool:
    return bool(candidate) and hmac.compare_digest(str(candidate), feed_key())


PLUGIN_ID = "google_shopping"


class CoreFeedGateway:
    def unit_of_work(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork()

    def _store(self, uow: Any) -> Any:
        return uow.settings.get_settings(1)

    def config(self, uow: Any) -> FeedConfig:
        return FeedConfig.from_settings(getattr(self._store(uow), "extra_settings", None) or {})

    def context(self, uow: Any) -> FeedContext:
        store = self._store(uow)
        return FeedContext(
            base_url=public_base_url(),
            currency=str(getattr(store, "currency", None) or "EUR"),
            store_name=str(getattr(store, "store_name", None) or ""),
        )

    def product(self, uow: Any, product_id: int) -> Optional[Any]:
        return uow.products.get_with_relations(product_id)

    def categories(self, uow: Any, product_ids: List[int]) -> Dict[int, str]:
        """Google category chosen per product in the product editor (``category`` field of this plugin)."""
        found = product_plugin_attributes_for(uow.session).read(PLUGIN_ID, product_ids)
        return {pid: values["category"] for pid, values in found.items() if values.get("category")}

    def shipping_quote(self, uow: Any) -> Callable[[float, float, float], float]:
        """Shipping cost of one unit under the store's own rules (tiers, free-shipping threshold)."""
        from app.controllers.shipping_settings import resolve_shipping_settings
        from app.services.shipping import ShippingConfig

        config = ShippingConfig(**resolve_shipping_settings(self._store(uow)))
        service = get_shipping_service()
        return lambda weight, volume, price: float(service.calculate_cost(config, weight, volume, subtotal=price).shipping_cost)

    def all_product_ids(self, uow: Any) -> List[int]:
        return [pid for (pid,) in uow.session.query(ProductORM.id).order_by(ProductORM.id).all()]
