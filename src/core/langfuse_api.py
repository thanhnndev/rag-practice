"""Small helpers for reading the Langfuse public REST API (v2/v3 data model).

A Langfuse v4 server in ``events_only`` mode no longer serves the legacy
``/traces``, ``/observations``, ``/scores`` or ``/metrics/daily`` reads, so the
admin proxies read observations, metrics and experiments instead.
"""
import json
from typing import Any, Optional

# The experiment endpoints require a lower time bound; this one means "everything".
SINCE_FOREVER = "2020-01-01T00:00:00Z"


def parse_io(value: Any) -> Any:
    """Decode observation input/output, which the v2 API returns as raw strings."""
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


async def fetch_pages(
    client: Any,
    url: str,
    params: dict,
    auth: tuple,
    max_items: int = 1000,
    page_size: int = 100,
) -> tuple[list[dict], Optional[str]]:
    """Follow cursor pagination until ``max_items`` rows or the last page.

    Returns the rows and the cursor of the next unread page (``None`` at the end).
    """
    rows: list[dict] = []
    cursor: Optional[str] = None
    while len(rows) < max_items:
        query = {**params, "limit": min(page_size, max_items - len(rows))}
        if cursor:
            query["cursor"] = cursor
        response = await client.get(url, params=query, auth=auth)
        response.raise_for_status()
        body = response.json()
        batch = body.get("data") or []
        rows.extend(batch)
        cursor = (body.get("meta") or {}).get("cursor")
        if not cursor or not batch:
            return rows, None
    return rows, cursor
