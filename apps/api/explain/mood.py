"""Market mood line: a rule on India VIX and the NIFTY day change. No LLM, no prediction.

See design/dost/logic/explain-i18n-voice.md section 4.
"""

from __future__ import annotations

MOOD_TEXT = {
    "calm": {
        "en": "Markets are calm today. Prices are moving less than usual.",
        "hi": "आज बाज़ार शांत है। भाव सामान्य से कम हिल रहे हैं।",
    },
    "mixed": {
        "en": "Markets are a bit unsettled today. Some ups, some downs.",
        "hi": "आज बाज़ार थोड़ा अस्थिर है। कुछ ऊपर, कुछ नीचे।",
    },
    "jumpy": {
        "en": "Markets are jumpy today. Big moves are more likely, in both directions.",
        "hi": "आज बाज़ार में उथल-पुथल है। दोनों तरफ़ बड़े उतार-चढ़ाव हो सकते हैं।",
    },
}


def mood_key(vix: float | None, vix_chg: float | None, nifty_chg: float | None) -> str:
    n = abs(nifty_chg or 0.0)
    if vix is None:
        if n >= 1.5:
            return "jumpy"
        return "calm" if n < 0.75 else "mixed"
    if vix >= 20 or n >= 1.5 or (vix_chg or 0.0) >= 10:
        return "jumpy"
    if vix < 14 and n < 0.75:
        return "calm"
    return "mixed"


def mood(vix: float | None, vix_chg: float | None, nifty_chg: float | None) -> dict:
    key = mood_key(vix, vix_chg, nifty_chg)
    return {"key": key, "text": MOOD_TEXT[key]}
