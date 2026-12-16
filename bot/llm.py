"""Gemini calls that return JSON matching a schema. Every call's tokens are logged for the
daily cost view (actual cost is $0 on the free tier; we also show the paid-rate equivalent)."""
from __future__ import annotations

import json
import time
from typing import Any

import requests

from .config import settings
from .timeutil import today_et

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Approximate USD per 1M tokens (input, output) at Google's paid rates, by model family. Used only
# for the "equivalent cost" figure; the free tier costs $0. Update if Google's price list changes.
PRICES = [("flash-lite", (0.10, 0.40)), ("flash", (0.30, 2.50)), ("pro", (1.25, 10.00))]
DEFAULT_PRICE = (0.30, 2.50)


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


def equivalent_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    p_in, p_out = next((v for k, v in PRICES if k in model), DEFAULT_PRICE)
    return round(tokens_in / 1e6 * p_in + tokens_out / 1e6 * p_out, 6)


class Gemini:
    def __init__(self, db):
        self.db = db
        self.s = requests.Session()
        self.s.headers.update({"x-goog-api-key": settings.gemini_api_key, "content-type": "application/json"})

    def calls_today(self) -> int:
        return int(self.db.val(
            "select count(*) from llm_calls where ok and (at at time zone 'America/New_York')::date = %s",
            today_et()) or 0)

    def json(self, purpose: str, system: str, user: str, schema: dict, model: str | None = None,
             temperature: float = 0.2) -> dict:
        if self.calls_today() >= settings.llm_daily_call_budget:
            raise BudgetExceeded("daily AI call budget used up")
        # Primary model first, then the other free Gemini models, so one overloaded (503) or
        # out-of-quota (429) model doesn't stop a run. The decide model goes last for triage because
        # its free quota is the smallest and is kept for buy decisions.
        extra = [m.strip() for m in settings.gemini_extra_models.split(",")]
        models = []
        for m in (model or settings.gemini_triage_model, settings.gemini_fallback_model,
                  settings.gemini_triage_model, *extra, settings.gemini_decide_model):
            if m and m not in models:
                models.append(m)
        last_err = ""
        for m in models:
            for attempt in range(3):
                body = {
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "responseMimeType": "application/json",
                        "responseSchema": schema,
                    },
                }
                try:
                    r = self.s.post(API.format(model=m), data=json.dumps(body), timeout=75)
                except requests.RequestException as e:
                    last_err = str(e)[:200]
                    self._log(m, purpose, 0, 0, False, last_err)
                    break  # timed out: a busy model rarely recovers within the run, try the next

                if r.status_code in (429, 500, 503):
                    last_err = f"{r.status_code} {r.text[:200]}"
                    self._log(m, purpose, 0, 0, False, last_err)
                    if r.status_code == 429 or attempt >= 1:
                        break  # out of quota, or still busy after a retry: move to the next model
                    time.sleep(5)
                    continue
                if not r.ok:
                    last_err = f"{r.status_code} {r.text[:300]}"
                    self._log(m, purpose, 0, 0, False, last_err)
                    break
                data = r.json()
                usage = data.get("usageMetadata", {})
                t_in = int(usage.get("promptTokenCount", 0))
                t_out = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
                try:
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    out = json.loads(text)
                except (KeyError, IndexError, json.JSONDecodeError) as e:
                    last_err = f"bad response: {e}"
                    self._log(m, purpose, t_in, t_out, False, last_err)
                    continue
                self._log(m, purpose, t_in, t_out, True, None)
                out["_model"] = m
                return out
        raise LLMError(f"{purpose}: all models failed ({last_err})")

    def _log(self, model: str, purpose: str, t_in: int, t_out: int, ok: bool, error: str | None) -> None:
        try:
            self.db.insert("llm_calls", {
                "model": model, "purpose": purpose, "input_tokens": t_in, "output_tokens": t_out,
                "cost_usd": equivalent_cost(model, t_in, t_out), "ok": ok, "error": error,
            })
        except Exception:
            pass


def S(type_: str, **kw: Any) -> dict:
    """Small helper to write Gemini response schemas."""
    return {"type": type_.upper(), **kw}
