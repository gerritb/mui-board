"""Words on the display, in Home Assistant's language (German or English, else English).

The integration sends HA's language with the house (home model "lang"); ui.set_home applies it.
"""

from __future__ import annotations

STRINGS = {
    "en": {
        "open": "OPEN", "closed": "CLOSED", "open?": "OPEN?", "close?": "CLOSE?",
        "pct_closed": "{}% CLOSED", "off": "OFF", "on": "ON", "bright": "BRIGHT", "more": "MORE",
        "now": "NOW", "auto": "AUTO", "manual": "MANUAL", "boost": "BOOST",
        "no_rooms": "NO ROOMS", "no_forecast": "NO FORECAST", "timer": "TIMER",
        "today": "TODAY", "tomorrow": "TOMORROW",
        "bin_rest": "WASTE", "bin_gelb": "RECYCLE", "bin_papier": "PAPER", "bin_bio": "ORGANIC",
        "letter_rest": "W", "letter_gelb": "R", "letter_papier": "P", "letter_bio": "O",
        "charging": "CHARGING", "discharging": "DISCHARGING", "idle": "IDLE",
        "weekdays": ("MO", "TU", "WE", "TH", "FR", "SA", "SU"),
    },
    "de": {
        "open": "AUF", "closed": "ZU", "open?": "AUF?", "close?": "ZU?",
        "pct_closed": "{}% ZU", "off": "AUS", "on": "AN", "bright": "HELL", "more": "MEHR",
        "now": "IST", "auto": "AUTO", "manual": "MANUELL", "boost": "BOOST",
        "no_rooms": "KEINE RÄUME", "no_forecast": "KEINE VORHERSAGE", "timer": "TIMER",
        "today": "HEUTE", "tomorrow": "MORGEN",
        "bin_rest": "RESTMÜLL", "bin_gelb": "GELB", "bin_papier": "PAPIER", "bin_bio": "BIO",
        "letter_rest": "R", "letter_gelb": "G", "letter_papier": "P", "letter_bio": "B",
        "charging": "LÄDT", "discharging": "ENTLÄDT", "idle": "RUHT",
        "weekdays": ("MO", "DI", "MI", "DO", "FR", "SA", "SO"),
    },
}
_FALLBACK = "en"
_lang = _FALLBACK
# open on the bar is the word for "fully open" (OFFEN); in English the same word does both
STRINGS["de"]["is_open"], STRINGS["en"]["is_open"] = "OFFEN", "OPEN"


def set_lang(code: str | None) -> None:
    """'de', 'de-CH', 'en-GB' ... -> the table to use; unknown languages get English."""
    global _lang
    base = (code or "").lower().replace("_", "-").split("-")[0]
    _lang = base if base in STRINGS else _FALLBACK


def lang() -> str:
    return _lang


def t(key: str, *args) -> str:
    s = STRINGS[_lang].get(key, STRINGS[_FALLBACK][key])
    return s.format(*args) if args else s


def weekday(i: int) -> str:
    return STRINGS[_lang]["weekdays"][i % 7]
