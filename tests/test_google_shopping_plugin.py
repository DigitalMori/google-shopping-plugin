import json
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from app.plugins.google_shopping.config import FeedConfig, parse_countries
from app.plugins.google_shopping.feed import render_feed
from app.plugins.google_shopping.item_builder import FeedContext, build_items, plain_text, valid_gtin

CTX = FeedContext(base_url="https://shop.test", currency="eur", store_name="Zen")
G = "{http://base.google.com/ns/1.0}"


def _variant(**kw):
    base = dict(id=2, name="Red", is_active=True, price=20.0, image_url="/img/a.jpg", images=[], barcode=None, sku=None,
                stock=5, discount_percentage=0)
    base.update(kw)
    return SimpleNamespace(**base)


def _product(variants=None, **kw):
    base = dict(id=1, name="Zafu <Cushion>", description="<p>Soft &amp; round</p>", price=20.0, is_active=True, archived_at=None,
                image_url=None, images=[], brand=None, category=SimpleNamespace(name="Home"), variants=variants if variants is not None else [_variant()])
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture(autouse=True)
def _core_rules(monkeypatch):
    from app.plugins.google_shopping import item_builder
    monkeypatch.setattr(item_builder, "effective_variant_stock", lambda v: v.stock)
    monkeypatch.setattr(item_builder, "discount_of", lambda p, v: getattr(v, "discount_percentage", 0))
    monkeypatch.setattr(item_builder, "discounted_price", lambda price, d: round(price * (1 - (d or 0) / 100), 2))


def test_gtin_needs_a_correct_check_digit():
    assert valid_gtin("4006381333931") == "4006381333931"
    assert valid_gtin("4006381333932") is None
    assert valid_gtin("123") is None and valid_gtin("abc") is None and valid_gtin(None) is None


def test_plain_text_strips_markup():
    assert plain_text("<p>Soft &amp; <b>round</b></p><br>ok") == "Soft & round ok"


def test_item_fields_prices_availability_and_identifiers():
    items, problems = build_items(_product([_variant(discount_percentage=25, barcode="4006381333931", sku="ZF-1")]), CTX, FeedConfig())
    item = items[0]
    assert problems == []
    assert item["price"] == "20.00 EUR" and item["sale_price"] == "15.00 EUR"
    assert item["availability"] == "in_stock" and item["gtin"] == "4006381333931" and item["mpn"] == "ZF-1"
    assert "identifier_exists" not in item
    assert item["link"] == "https://shop.test/catalog/1?variant=2" and item["image_link"] == "https://shop.test/img/a.jpg"
    assert item["brand"] == "Zen" and item["product_type"] == "Home"


def test_without_identifiers_the_item_declares_it():
    item = build_items(_product(), CTX, FeedConfig())[0][0]
    assert item["identifier_exists"] == "no"


def test_variants_are_separate_items_of_one_group():
    items, _ = build_items(_product([_variant(id=2, name="Red"), _variant(id=3, name="Blue")]), CTX, FeedConfig())
    assert [i["id"] for i in items] == ["1-2", "1-3"]
    assert {i["item_group_id"] for i in items} == {"1"} and items[1]["title"].endswith("Blue")


def test_unusable_variants_are_reported_not_sent():
    items, problems = build_items(_product([_variant(image_url=None), _variant(id=3, price=0), _variant(id=4, price=9)], price=0), CTX, FeedConfig())
    assert [i["id"] for i in items] == ["1-4"] and len(problems) == 2


def test_out_of_stock_can_be_left_out():
    product = _product([_variant(stock=0)])
    assert build_items(product, CTX, FeedConfig())[0][0]["availability"] == "out_of_stock"
    assert build_items(product, CTX, FeedConfig(include_out_of_stock=False))[0] == []


def test_inactive_or_archived_products_are_not_listed():
    assert build_items(_product(is_active=False), CTX, FeedConfig()) == ([], [])
    assert build_items(_product(archived_at=object()), CTX, FeedConfig()) == ([], [])


def test_config_defaults_and_category_in_item():
    assert FeedConfig.from_settings({}).include_out_of_stock is True
    assert FeedConfig.from_settings({"google_shopping_include_out_of_stock": "false"}).include_out_of_stock is False
    item = build_items(_product(), CTX, FeedConfig(default_category="1604"))[0][0]
    assert item["google_product_category"] == "1604"


def test_feed_is_well_formed_xml_and_escapes_text():
    items, _ = build_items(_product([_variant(sku="A&B\x01")]), CTX, FeedConfig())
    root = ElementTree.fromstring(render_feed(items, CTX))
    item = root.find("channel/item")
    assert item.find(G + "title").text == "Zafu <Cushion>"
    assert item.find(G + "mpn").text == "A&B"
    assert item.find(G + "availability").text == "in_stock"


@pytest.mark.parametrize("code", ["it", "de", "es", "fr"])
def test_every_visible_string_is_translated(code):
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    found = set(re.findall(r'N_\("((?:[^"\\]|\\.)*)"\)', (root / "plugin.py").read_text(encoding="utf-8")))
    found |= set(re.findall(r"_\('((?:[^'\\]|\\.)*)'\)", (root / "templates" / "admin.jinja2").read_text(encoding="utf-8")))
    catalog = json.loads((root / "locales" / f"{code}.json").read_text(encoding="utf-8"))
    assert not sorted(s for s in found if s not in catalog)


def test_parse_countries_keeps_valid_unique_codes():
    assert parse_countries("it, DE;fr  it xx1 x") == ("IT", "DE", "FR")
    assert parse_countries(None) == ()


def test_product_category_beats_the_default():
    cfg = FeedConfig(default_category="1604")
    assert build_items(_product(), CTX, cfg, category="Home > Cushions")[0][0]["google_product_category"] == "Home > Cushions"
    assert build_items(_product(), CTX, cfg)[0][0]["google_product_category"] == "1604"


def test_shipping_is_quoted_per_country_from_the_store_rules():
    seen = []
    def quote(weight, volume, price):
        seen.append((weight, volume, price))
        return 4.9
    cfg = FeedConfig(shipping_countries=("IT", "DE"))
    item = build_items(_product([_variant(weight=0.5, volume=2.0, discount_percentage=50)], weight=9, volume=9), CTX, cfg, shipping=quote)[0][0]
    assert seen == [(0.5, 2.0, 10.0)]  # the variant's own logistics and the price the customer pays
    assert item["shipping"] == [{"country": "IT", "service": "Standard", "price": "4.90 EUR"},
                                {"country": "DE", "service": "Standard", "price": "4.90 EUR"}]
    assert "shipping" not in build_items(_product(), CTX, FeedConfig(), shipping=quote)[0][0]


def test_shipping_group_is_rendered_as_nested_g_elements():
    cfg = FeedConfig(shipping_countries=("IT",))
    items, _ = build_items(_product(), CTX, cfg, shipping=lambda w, v, p: 0.0)
    root = ElementTree.fromstring(render_feed(items, CTX))
    ship = root.find("channel/item/" + G + "shipping")
    assert ship.find(G + "country").text == "IT" and ship.find(G + "price").text == "0.00 EUR"


def test_plugin_declares_the_product_category_field():
    from app.plugins.google_shopping.plugin import GoogleShoppingPlugin
    field = GoogleShoppingPlugin().get_product_attributes()[0]
    assert field["key"] == "category" and field["type"] == "text"
