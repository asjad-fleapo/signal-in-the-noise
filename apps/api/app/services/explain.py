"""GET /api/explain/{ticker}?lang=en|hi: the plain-language card for a stock's current forecast version.

This service composes the pieces (design/dost/logic/explain-i18n-voice.md §2, api-contract.md §20):
- refuses tickers outside the universe (404 `unknown_ticker`) and stocks the team has not finished
  (404 `no_run_yet`: no research document, no verdict or no forecast yet);
- builds the Explainer's brief from the verdict and the published claims only;
- keys every card by `(forecast_id, version, lang)` (`app.explain.cache`), so after a shock the old card
  is never served for the new number; a revised card opens with a code-built "Update" sentence;
- English is written on the first request; Hindi is written in the background from the stored English
  card, and until it is stored the answer is 202 `explain_pending`;
- adds the code-built opposite line, the static glossary and the speech text, runs the copy filter over
  the whole card, and owns the DB transactions that read and store it.
"""

from __future__ import annotations

import sqlite3

from app.agents import explainer
from app.agents.explainer import Brief, Draft
from app.core.errors import ApiError
from app.domain.models import Explain, Forecast, Lang
from app.explain import cache, glossary, speech
from app.guardrails.copy_rules import clean_model
from app.services.research import check_ticker
from app.store import ledger, research_repo
from app.store.db import session

PENDING_DETAIL = "The Hindi card is being written. The English card is ready."
NOT_READY_DETAIL = "The research team has not finished this stock yet."


def _current_forecast(conn: sqlite3.Connection, ticker: str, stored: Forecast | None) -> Forecast | None:
    """The ledger's current version when it belongs to the stored forecast; else the stored one."""
    current = next((f for f in ledger.current_forecasts(conn) if f.ticker == ticker), None)
    if stored is None or current is None or current.id != stored.id:
        return stored
    return current


def load_brief(ticker: str) -> tuple[Brief, Forecast]:
    """The Explainer's input and the forecast version it explains; 404 `no_run_yet` when not ready."""
    with session() as conn:
        doc = research_repo.get_research(conn, ticker)
        forecast = _current_forecast(conn, ticker, doc.forecast) if doc else None
    if doc is None or doc.verdict is None or forecast is None:
        raise ApiError(404, "no_run_yet", NOT_READY_DETAIL)
    brief = Brief(doc.ticker, doc.name, forecast.p_yes, doc.verdict, research_repo.published_claims(doc))
    return brief, forecast


def _run_id(forecast: Forecast) -> str:
    """Model calls for a card are costed apart from the research run that made the forecast."""
    return f"explain:{forecast.id}:v{forecast.version}"


def _update(forecast: Forecast, lang: Lang) -> str | None:
    prev = forecast.prev.p_yes if forecast.prev else None
    return explainer.update_line(prev, forecast.p_yes, lang)


def build_card(forecast: Forecast, draft: Draft, lang: Lang) -> Explain:
    """The contract card: draft paragraphs (after the update sentence), code-built lines, glossary, speech."""
    paragraphs = list(draft.paragraphs)
    update = _update(forecast, lang)
    if update and paragraphs:
        paragraphs[0] = f"{update} {paragraphs[0]}"
    opposite = explainer.opposite_line(forecast.p_yes, lang)
    card = Explain(
        ticker=forecast.ticker,
        lang=lang,
        p_yes=forecast.p_yes,
        forecast_id=forecast.id,
        version=forecast.version,
        paragraphs=paragraphs,
        opposite_line=opposite,
        glossary=glossary.entries(draft.glossary_keys, lang),
        speech_text=speech.build(paragraphs, opposite, lang),
        speech_lang=speech.SPEECH_LANG[lang],
        reviewed=draft.reviewed,
        paragraph_receipts=draft.receipts,
    )
    return clean_model(card, where=f"explain:{forecast.ticker}", lang=lang)


def draft_of(card: Explain, forecast: Forecast) -> Draft:
    """The English draft behind a stored card (the update sentence taken off again), to translate."""
    paragraphs = list(card.paragraphs)
    update = _update(forecast, card.lang)
    if update and paragraphs and paragraphs[0].startswith(f"{update} "):
        paragraphs[0] = paragraphs[0][len(update) + 1 :]
    receipts = card.paragraph_receipts or [[] for _ in paragraphs]
    return Draft(paragraphs, receipts, glossary.keys_for(card.glossary, card.lang), reviewed=card.reviewed)


def _stored(key: str) -> Explain | None:
    with session() as conn:
        return cache.get(conn, key)


def _store(key: str, card: Explain) -> None:
    with session() as conn:
        cache.put(conn, key, card)


async def english(brief: Brief, forecast: Forecast) -> Explain:
    """The stored English card for this version, written (and stored) on first use."""
    key = cache.key_for(forecast.id, forecast.version, "en")
    card = _stored(key)
    if card is not None:
        return card
    draft = await explainer.write_en(brief, run_id=_run_id(forecast))
    card = build_card(forecast, draft, "en")
    if draft.cacheable:  # a template served only because the model was unreachable is not kept
        _store(key, card)
    return card


async def hindi(brief: Brief, forecast: Forecast) -> None:
    """Write and store the Hindi card from the English one (the background job)."""
    en = await english(brief, forecast)
    draft = await explainer.write_hi(brief, draft_of(en, forecast), run_id=_run_id(forecast))
    _store(cache.key_for(forecast.id, forecast.version, "hi"), build_card(forecast, draft, "hi"))


async def get_explain(ticker: str, lang: Lang) -> Explain:
    """The card for `ticker` in `lang`; Hindi raises 202 `explain_pending` until its job has stored it."""
    check_ticker(ticker)
    brief, forecast = load_brief(ticker)
    if lang == "en":
        return await english(brief, forecast)
    key = cache.key_for(forecast.id, forecast.version, "hi")
    card = _stored(key)
    if card is not None:
        return card
    error = cache.jobs.take_error(key)
    if error is not None:
        raise error
    cache.jobs.start(key, lambda: hindi(brief, forecast))
    raise ApiError(202, "explain_pending", PENDING_DETAIL)
