"""The feed through the real application."""

from xml.etree import ElementTree

from app.plugins.google_shopping.core_adapter import feed_key
from tests.conftest import client, customer_headers, db_session, registered_customer, setup_test_db, test_product  # noqa: F401

FEED = "/api/v1/plugins/google_shopping/feed.xml"


def test_feed_needs_the_key(client):
    assert client.get(FEED).status_code == 404
    assert client.get(FEED + "?key=guess").status_code == 404


def test_feed_lists_the_shop_products(client, test_product):
    response = client.get(f"{FEED}?key={feed_key()}")
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/xml")
    assert response.headers["x-robots-tag"] == "noindex"
    ElementTree.fromstring(response.text)  # well-formed


def test_admin_summary_is_staff_only(client, customer_headers):
    assert client.get("/api/v1/plugins/google_shopping/admin/summary").status_code in (401, 403)
    assert client.get("/api/v1/plugins/google_shopping/admin/summary", headers=customer_headers).status_code == 403


def test_feed_carries_the_product_category_and_store_shipping(client, test_product, db_session):
    from app.db.models import ProductPluginAttributeORM
    from app.repositories.settings import SettingsRepository
    settings_row = SettingsRepository(db_session).get_settings(1)
    extra = dict(settings_row.extra_settings or {})
    extra.update({"google_shopping_shipping_countries": "IT, DE", "shipping": {"enabled": True, "default_cost": 6.5, "free_shipping_threshold": None, "tiers": []}})
    settings_row.extra_settings = extra
    test_product.image_url = "/static/img/headphones.jpg"
    db_session.add(ProductPluginAttributeORM(product_id=test_product.id, plugin_id="google_shopping", key="category", value="Home & Garden"))
    db_session.commit()
    text = client.get(f"{FEED}?key={feed_key()}").text
    root = ElementTree.fromstring(text)
    g = "{http://base.google.com/ns/1.0}"
    assert any(i.find(g + "google_product_category").text == "Home & Garden" for i in root.iter("item"))
    prices = [s.find(g + "price").text for s in root.iter(g + "shipping")]
    assert prices and set(prices) == {"6.50 EUR"} and len(prices) % 2 == 0
