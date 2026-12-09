"""app/explain/mood.py: the calm / mixed / jumpy rule on India VIX and the NIFTY move."""

from __future__ import annotations

import pytest

from app.explain.mood import CALM_VIX, JUMPY_NIFTY_MOVE_PCT, JUMPY_VIX, MOOD_TEXT, mood, mood_key


@pytest.mark.parametrize(
    ("vix", "vix_chg", "nifty_chg", "expected"),
    [
        (12.0, 0.0, 0.2, "calm"),
        (12.0, 0.0, -0.8, "mixed"),
        (16.0, 0.0, 0.1, "mixed"),
        (20.0, 0.0, 0.0, "jumpy"),
        (12.0, 0.0, -1.5, "jumpy"),
        (12.0, 10.0, 0.0, "jumpy"),
        (None, None, 0.5, "calm"),
        (None, None, 1.0, "mixed"),
        (None, None, -2.0, "jumpy"),
        (None, None, None, "calm"),
        (CALM_VIX, 0.0, 0.0, "mixed"),  # the calm threshold is exclusive
        (JUMPY_VIX - 0.01, 0.0, 0.0, "mixed"),
        (12.0, None, JUMPY_NIFTY_MOVE_PCT, "jumpy"),  # missing VIX change counts as no change
        (12.0, -30.0, 0.0, "calm"),  # a falling VIX never makes the day jumpy
    ],
)
def test_mood_key(vix: float | None, vix_chg: float | None, nifty_chg: float | None, expected: str) -> None:
    assert mood_key(vix, vix_chg, nifty_chg) == expected


def test_mood_has_both_languages() -> None:
    m = mood(25.0, None, None)
    assert m.key == "jumpy"
    assert m.text == MOOD_TEXT["jumpy"]
    assert set(m.text) == {"en", "hi"}


def test_every_mood_has_text_in_both_languages() -> None:
    for key, text in MOOD_TEXT.items():
        assert set(text) == {"en", "hi"}, key
        assert all(s.strip() for s in text.values()), key
