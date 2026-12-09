"""Market mood line: a rule on India VIX and the NIFTY day change. No LLM, no prediction.

See design/dost/logic/explain-i18n-voice.md section 4.
"""

from __future__ import annotations

from app.domain.models import Bilingual, Mood, MoodKey

MOOD_TEXT: dict[MoodKey, Bilingual] = {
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


# Thresholds from the spec. VIX is India VIX level; changes are day percentages.
JUMPY_VIX = 20.0
CALM_VIX = 14.0
JUMPY_NIFTY_MOVE_PCT = 1.5
CALM_NIFTY_MOVE_PCT = 0.75
JUMPY_VIX_RISE_PCT = 10.0


def mood_key(vix: float | None, vix_chg: float | None, nifty_chg: float | None) -> MoodKey:
    """Classify the day as calm, mixed or jumpy. Without VIX, the NIFTY move alone decides."""
    nifty_move = abs(nifty_chg or 0.0)
    if vix is None:
        if nifty_move >= JUMPY_NIFTY_MOVE_PCT:
            return "jumpy"
        return "calm" if nifty_move < CALM_NIFTY_MOVE_PCT else "mixed"
    if vix >= JUMPY_VIX or nifty_move >= JUMPY_NIFTY_MOVE_PCT or (vix_chg or 0.0) >= JUMPY_VIX_RISE_PCT:
        return "jumpy"
    if vix < CALM_VIX and nifty_move < CALM_NIFTY_MOVE_PCT:
        return "calm"
    return "mixed"


def mood(vix: float | None, vix_chg: float | None, nifty_chg: float | None) -> Mood:
    """The mood key plus its EN/HI sentence, ready for the market strip."""
    key = mood_key(vix, vix_chg, nifty_chg)
    return Mood(key=key, text=MOOD_TEXT[key])
