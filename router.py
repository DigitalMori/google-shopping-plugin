"""HTTP adapter of the Google Shopping plugin, mounted under /api/v1/plugins/google_shopping."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response

from app.core.permissions import require_permission
from app.plugins.google_shopping.core_adapter import CoreFeedGateway, feed_key, feed_key_matches, public_base_url
from app.plugins.google_shopping.feed import FeedExporter

API_PREFIX = "/api/v1/plugins/google_shopping"
MANAGE_PERMISSION = "google_shopping:manage"
MAX_LISTED_PROBLEMS = 100

router = APIRouter(prefix="/google_shopping", tags=["Plugin: Google Shopping"])


def get_exporter() -> FeedExporter:
    return FeedExporter(CoreFeedGateway())


@router.get("/feed.xml")
def product_feed(key: Optional[str] = Query(None, max_length=128), exporter: FeedExporter = Depends(get_exporter)) -> Response:
    """Scheduled fetch for Merchant Center. The key keeps it from being crawled (the data itself is public)."""
    if not feed_key_matches(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    return Response(
        content=exporter.xml(),
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )


@router.get("/admin/summary", dependencies=[Depends(require_permission(MANAGE_PERMISSION))])
def admin_summary(exporter: FeedExporter = Depends(get_exporter)) -> Dict[str, Any]:
    report = exporter.report()
    return {
        "feed_url": f"{public_base_url()}{API_PREFIX}/feed.xml?key={feed_key()}",
        "items": report.items,
        "problems": report.problems[:MAX_LISTED_PROBLEMS],
        "problem_count": len(report.problems),
    }
