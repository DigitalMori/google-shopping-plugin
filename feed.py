"""Merchant Center RSS 2.0 feed with the ``g:`` namespace (the format of a scheduled fetch)."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List
from xml.sax.saxutils import escape

from app.plugins.google_shopping.item_builder import FeedContext, build_items

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
FIELD_ORDER = (
    "id", "title", "description", "link", "image_link", "additional_image_link", "availability", "price", "sale_price",
    "brand", "gtin", "mpn", "identifier_exists", "condition", "item_group_id", "product_type", "google_product_category", "shipping",
)


def _text(value: Any) -> str:
    return escape(_CONTROL.sub("", str(value)))


@dataclass
class FeedReport:
    items: int = 0
    problems: List[str] = field(default_factory=list)


def render_feed(items: Iterable[Dict[str, Any]], ctx: FeedContext) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>',
        f"<title>{_text(ctx.store_name)}</title><link>{_text(ctx.base_url)}</link><description>{_text(ctx.store_name)}</description>",
    ]
    for item in items:
        out.append("<item>")
        for key in FIELD_ORDER:
            value = item.get(key)
            if value in (None, "", []):
                continue
            for single in value if isinstance(value, (list, tuple)) else [value]:
                if isinstance(single, dict):  # a group such as <g:shipping>
                    inner = "".join(f"<g:{k}>{_text(v)}</g:{k}>" for k, v in single.items())
                    out.append(f"<g:{key}>{inner}</g:{key}>")
                else:
                    out.append(f"<g:{key}>{_text(single)}</g:{key}>")
        out.append("</item>")
    out.append("</channel></rss>")
    return "\n".join(out)


class FeedExporter:
    def __init__(self, gateway: Any):
        self._gateway = gateway  # CoreFeedGateway

    def build(self) -> "tuple[List[Dict[str, Any]], FeedContext, FeedReport]":
        report = FeedReport()
        items: List[Dict[str, Any]] = []
        with self._gateway.unit_of_work() as uow:
            ctx, config = self._gateway.context(uow), self._gateway.config(uow)
            ids = self._gateway.all_product_ids(uow)
            categories = self._gateway.categories(uow, ids)
            quote = self._gateway.shipping_quote(uow) if config.shipping_countries else None
            for product_id in ids:
                found, problems = build_items(
                    self._gateway.product(uow, product_id), ctx, config, category=categories.get(product_id), shipping=quote,
                )
                items.extend(found)
                report.problems.extend(problems)
                uow.session.expunge_all()  # keep memory flat on large catalogs
        report.items = len(items)
        return items, ctx, report

    def xml(self) -> str:
        items, ctx, _ = self.build()
        return render_feed(items, ctx)

    def report(self) -> FeedReport:
        return self.build()[2]
