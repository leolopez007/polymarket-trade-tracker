#!/usr/bin/env python3
"""
Polymarket Data API v2 client.

The v1 routes (/trades, /activity) were retired on 2026-11-02 and now
answer 410 Gone. v2 differs in three ways this module hides from callers:

- responses are wrapped: {"data": [...], "pagination": {...}}
- pagination is cursor-based (pagination.next_cursor), there is no offset
- fields are snake_case (condition_id, transaction_hash, token_id, ...)

Rows are normalised back to the camelCase shape the rest of this project
already consumes, so downstream code does not need to change.
"""
import requests

DATA_API_BASE = "https://data-api.polymarket.com/v2"

# v2 snake_case -> legacy camelCase keys used across this project.
_FIELD_MAP = {
    "proxy_wallet": "proxyWallet",
    "condition_id": "conditionId",
    "transaction_hash": "transactionHash",
    "token_id": "asset",
    "outcome_index": "outcomeIndex",
    "usdc_size": "usdcSize",
    "event_slug": "eventSlug",
    "profile_image": "profileImage",
    "profile_image_optimized": "profileImageOptimized",
}


def _normalize(row):
    if not isinstance(row, dict):
        return row
    out = dict(row)
    for snake, camel in _FIELD_MAP.items():
        if snake in out and camel not in out:
            out[camel] = out[snake]
    return out


def fetch_all(path, params=None, page_limit=1000, timeout=30, max_pages=1000):
    """Fetch every page of a v2 list endpoint, following next_cursor.

    Returns a flat list of normalised rows. Raises requests.RequestException
    on transport/HTTP errors so callers keep their existing error handling.
    """
    params = dict(params or {})
    params.setdefault("limit", page_limit)
    # An omitted start floors history to roughly three years back;
    # start=1 asks for the full history.
    params.setdefault("start", 1)

    rows = []
    cursor = None
    for _ in range(max_pages):
        page_params = dict(params)
        if cursor:
            page_params["cursor"] = cursor
        resp = requests.get(f"{DATA_API_BASE}{path}", params=page_params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list):  # defensive: pre-v2 shape
            rows.extend(_normalize(r) for r in payload)
            break
        rows.extend(_normalize(r) for r in payload.get("data", []))
        pagination = payload.get("pagination") or {}
        cursor = pagination.get("next_cursor")
        if not cursor or not pagination.get("has_more"):
            break
    return rows


def fetch_user_activity(user_address, condition_id=None, activity_type=None, timeout=30):
    """All activity rows for a wallet, optionally scoped to one market/type."""
    params = {"user": user_address}
    if condition_id:
        params["condition"] = condition_id
    if activity_type:
        params["type"] = activity_type
    return fetch_all("/activity", params, timeout=timeout)


def fetch_user_trades(user_address, condition_id=None, taker_only=False, timeout=30):
    """All trade rows for a wallet, optionally scoped to one market."""
    params = {"user": user_address, "taker_only": str(taker_only).lower()}
    if condition_id:
        params["condition"] = condition_id
    return fetch_all("/trades", params, timeout=timeout)
