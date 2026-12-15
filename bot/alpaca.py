"""Alpaca Trading API client (paper only). Logs every call's X-Request-ID for support."""
from __future__ import annotations

import time
from datetime import date
from typing import Any

import requests

from .config import DATA_URL, PAPER_BASE_URL, settings


class AlpacaError(RuntimeError):
    def __init__(self, status: int, body: str, request_id: str | None):
        super().__init__(f"Alpaca {status}: {body[:300]} (request {request_id})")
        self.status = status
        self.body = body
        self.request_id = request_id


class Alpaca:
    def __init__(self, db=None):
        settings.check()
        self.base = PAPER_BASE_URL  # hard-wired: live trading is forbidden by the brief
        self.db = db
        self.s = requests.Session()
        self.s.headers.update({
            "APCA-API-KEY-ID": settings.alpaca_key_id,
            "APCA-API-SECRET-KEY": settings.alpaca_secret_key,
        })
        self.last_request_id: str | None = None

    # ---- plumbing -------------------------------------------------------
    def _call(self, method: str, url: str, **kw) -> Any:
        err = None
        for attempt in range(3):
            try:
                r = self.s.request(method, url, timeout=25, **kw)
            except requests.RequestException as e:  # network blip: retry
                err = str(e)
                time.sleep(1.5 * (attempt + 1))
                continue
            rid = r.headers.get("X-Request-ID")
            self.last_request_id = rid
            self._log(method, url, r.status_code, rid, None if r.ok else r.text[:500])
            if r.status_code == 429 or r.status_code >= 500:
                err = r.text
                time.sleep(2 * (attempt + 1))
                continue
            if not r.ok:
                raise AlpacaError(r.status_code, r.text, rid)
            return r.json() if r.content else None
        raise AlpacaError(0, f"gave up after retries: {err}", self.last_request_id)

    def _log(self, method: str, url: str, status: int, rid: str | None, error: str | None) -> None:
        if not self.db:
            return
        try:
            endpoint = url.replace(self.base, "").replace(DATA_URL, "data:").split("?")[0]
            self.db.insert("api_calls", {"method": method, "endpoint": endpoint, "status": status,
                                         "request_id": rid, "error": error})
        except Exception:  # logging must never break trading
            pass

    def get(self, path: str, **params) -> Any:
        return self._call("GET", self.base + path, params=params or None)

    def data_get(self, path: str, **params) -> Any:
        return self._call("GET", DATA_URL + path, params=params or None)

    # ---- account --------------------------------------------------------
    def account(self) -> dict:
        acct = self.get("/v2/account")
        if not str(acct.get("account_number", "")).startswith("PA"):
            raise SystemExit("Refusing to run: this is not a paper account.")
        return acct

    def configurations(self) -> dict:
        return self.get("/v2/account/configurations")

    def make_cash_only(self) -> dict:
        """No borrowing, no short selling: the account can't go below zero cash."""
        return self._call("PATCH", self.base + "/v2/account/configurations",
                          json={"no_shorting": True, "max_margin_multiplier": "1"})

    def clock(self) -> dict:
        return self.get("/v2/clock")

    def calendar(self, start: date, end: date) -> list[dict]:
        return self.get("/v2/calendar", start=start.isoformat(), end=end.isoformat())

    def asset(self, symbol: str) -> dict | None:
        try:
            return self.get(f"/v2/assets/{symbol}")
        except AlpacaError as e:
            if e.status in (404, 422):
                return None
            raise

    def positions(self) -> list[dict]:
        return self.get("/v2/positions")

    def portfolio_history(self, period: str = "1M", timeframe: str = "1D") -> dict:
        return self.get("/v2/account/portfolio/history", period=period, timeframe=timeframe)

    # ---- orders ---------------------------------------------------------
    def orders(self, status: str = "open", symbols: str | None = None, nested: bool = True,
               after: str | None = None, limit: int = 200) -> list[dict]:
        params = {"status": status, "nested": str(nested).lower(), "limit": limit, "direction": "desc"}
        if symbols:
            params["symbols"] = symbols
        if after:
            params["after"] = after
        return self.get("/v2/orders", **params)

    def order(self, order_id: str) -> dict:
        return self.get(f"/v2/orders/{order_id}", nested="true")

    def submit(self, payload: dict) -> tuple[dict, str | None]:
        o = self._call("POST", self.base + "/v2/orders", json=payload)
        return o, self.last_request_id

    def cancel(self, order_id: str) -> None:
        try:
            self._call("DELETE", self.base + f"/v2/orders/{order_id}")
        except AlpacaError as e:
            if e.status not in (404, 422):  # already filled or gone
                raise

    def cancel_open_orders(self, symbol: str) -> int:
        n = 0
        # nested=False lists bracket legs (take-profit / stop-loss) as their own open orders
        for o in self.orders("open", symbols=symbol, nested=False):
            self.cancel(o["id"])
            n += 1
        return n

    def close_position(self, symbol: str, qty: int | None = None) -> tuple[dict, str | None]:
        """Cancel the protective orders, then sell at market."""
        self.cancel_open_orders(symbol)
        params = {"qty": str(qty)} if qty else None
        for attempt in range(4):
            try:
                o = self._call("DELETE", self.base + f"/v2/positions/{symbol}", params=params)
                return o, self.last_request_id
            except AlpacaError as e:
                # shares still held by a cancelling order: wait and retry
                if e.status in (403, 422) and attempt < 3:
                    time.sleep(1.5)
                    continue
                raise
        raise AlpacaError(0, "could not close position", self.last_request_id)

    def fills(self, after: str | None = None) -> list[dict]:
        params = {"direction": "asc", "page_size": 100}
        if after:
            params["after"] = after
        return self.get("/v2/account/activities/FILL", **params)

    # ---- market data & news ---------------------------------------------
    def snapshots(self, symbols: list[str]) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for i in range(0, len(symbols), 50):
            chunk = symbols[i:i + 50]
            out.update(self.data_get("/v2/stocks/snapshots", symbols=",".join(chunk), feed="iex") or {})
        return out

    def last_price(self, symbol: str) -> float | None:
        snap = self.snapshots([symbol]).get(symbol) or {}
        return price_from_snapshot(snap)

    def news(self, start: str, limit: int = 50, page_token: str | None = None) -> dict:
        params = {"start": start, "limit": limit, "sort": "desc", "include_content": "false"}
        if page_token:
            params["page_token"] = page_token
        return self.data_get("/v1beta1/news", **params)


def price_from_snapshot(snap: dict) -> float | None:
    for path in (("latestTrade", "p"), ("minuteBar", "c"), ("dailyBar", "c"), ("prevDailyBar", "c")):
        v = (snap.get(path[0]) or {}).get(path[1])
        if v:
            return float(v)
    return None
