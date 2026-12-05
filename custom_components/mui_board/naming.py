"""Guesses for the panel: room icons, short labels, which part of the house an area belongs to.

No Home Assistant imports, so tests/test_ha_naming.py can run it without HA.
"""

from __future__ import annotations

import re

ZONES = ("og", "eg", "wing", "garden")

# (pattern on the lower-cased area name, icon); first match wins
_NAME_ICONS = [
    (r"sauna", "steam"),
    (r"garage|carport", "car"),
    (r"schuppen|shed|gartenhaus|werkstatt|workshop", "shed"),
    (r"garten|garden|terrass|yard|hof|balkon|balcony|pool", "tree"),
    (r"küche|kueche|kitchen", "pot"),
    (r"ess|dining", "table"),
    (r"wohn|living|lounge", "sofa"),
    (r"bad|bath|wc|dusch|shower|toilet", "tub"),
    (r"büro|buero|office|arbeit|study", "desk"),
    (r"treppe|stair", "stairs"),
    (r"flur|diele|windfang|hall|eingang|entrance|corridor|porch", "door"),
    (r"keller|basement|abstell|storage|hauswirtschaft|laundry|wasch", "box"),
    (r"schlaf|bed|gäste|gaeste|gast|guest|kind|kid|nursery", "bed"),
]

_MDI_ICONS = [
    ("sauna", "steam"), ("garage", "car"), ("car", "car"), ("tree", "tree"), ("flower", "tree"),
    ("pine", "tree"), ("grass", "tree"), ("stove", "pot"), ("pot", "pot"), ("chef", "pot"),
    ("silverware", "table"), ("table", "table"), ("sofa", "sofa"), ("television", "sofa"),
    ("bath", "tub"), ("shower", "tub"), ("toilet", "tub"), ("desk", "desk"), ("laptop", "desk"),
    ("monitor", "desk"), ("stairs", "stairs"), ("door", "door"), ("bed", "bed"), ("baby", "bed"),
    ("teddy", "heart"), ("heart", "heart"), ("human-child", "heart"), ("shed", "shed"),
    ("home-floor", "door"), ("washing", "box"), ("archive", "box"),
]

_SHORT = {
    "badezimmer": "Bad", "schlafzimmer": "Schlaf", "wohnzimmer": "Wohnen", "esszimmer": "Essen",
    "gästezimmer": "Gast", "gaestezimmer": "Gast", "kinderzimmer": "Kind", "arbeitszimmer": "Büro",
    "treppenhaus": "Treppe", "hauswirtschaftsraum": "HWR", "living room": "Living",
}


def guess_icon(name: str, mdi: str | None = None) -> str:
    """Room icon from the area's own icon (the user picked it), else from its name."""
    if mdi:
        m = mdi.removeprefix("mdi:")
        for key, icon in _MDI_ICONS:
            if key in m:
                return icon
    n = name.lower()
    for pattern, icon in _NAME_ICONS:
        if re.search(pattern, n):
            return icon
    return "heart"  # a room named after someone


def short_label(name: str) -> str:
    """'Badezimmer OG' -> 'Bad', 'Wohnzimmer' -> 'Wohnen', 'Hobbyraum' -> 'Hobbyraum'."""
    base = re.sub(r"\s+(OG|EG|UG|DG|KG|\d\.\s*OG)$", "", name.strip(), flags=re.I)
    low = base.lower()
    if low in _SHORT:
        return _SHORT[low]
    if low.endswith("zimmer") and len(base) > 6:
        return base[:-6]
    return base


def guess_zone(area_name: str, floor_name: str | None, floor_level: int | float | None) -> str | None:
    """Default part of the house for an area; None = not on the panel (e.g. the cellar)."""
    n = area_name.lower()
    if re.search(r"garten|garden|sauna|schuppen|shed|terrass|yard|pool|balkon|balcony", n):
        return "garden"
    if re.search(r"garage|carport", n):
        return "wing"
    f = (floor_name or "").lower()
    if re.search(r"zwischen|mezzanine|anbau|annex|wing", f):
        return "wing"
    if re.search(r"keller|basement|cellar|^ug$|untergeschoss", f):
        return None
    if re.search(r"ober|upper|dach|attic|first|1\.|^og$", f):
        return "og"
    if re.search(r"erd|ground|^eg$", f):
        return "eg"
    if floor_level is not None:
        if floor_level < 0:
            return None
        if floor_level == 0:
            return "eg"
        if floor_level != int(floor_level):
            return "wing"
        return "og"
    return None


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def match_robot_room(name: str, areas: list[tuple[str, str, str | None]],
                     zone_hint: str | None = None) -> str | None:
    """A vacuum robot's room name (from its own map) -> area id.

    areas: (area_id, area name, zone). Tries the same name, then an area name starting
    with it ("Badezimmer" -> "Badezimmer OG"), then one inside it ("Hauptschlafzimmer"
    -> "Schlafzimmer"); within each, an area on the robot map's floor (zone_hint) wins.
    """
    n = _norm(name)
    if not n:
        return None
    tests = (lambda a: a == n, lambda a: a.startswith(n + " "), lambda a: a in n)
    for test in tests:
        hits = [(aid, zone) for aid, aname, zone in areas if test(_norm(aname))]
        if hits:
            return next((aid for aid, zone in hits if zone_hint and zone == zone_hint), hits[0][0])
    return None


_TRASH = [
    ("rest", r"rest"),
    ("gelb", r"gelb|plastik|wertstoff|verpackung|leichtverp|yellow|plastic"),
    ("papier", r"papier|pappe|blau|paper|cardboard"),
    ("bio", r"bio|kompost|organic|green waste"),
]


def trash_kinds(summary: str) -> set[str]:
    """Which bins a waste calendar event is about: "Biotonne, Restmülltonne" -> {"bio", "rest"}."""
    s = (summary or "").lower()
    return {kind for kind, pattern in _TRASH if re.search(pattern, s)}


def _fold(s: str) -> str:
    """Lower case without umlauts: 'Küche' and 'Kueche' and 'Kuche' all -> 'kuche'."""
    s = s.lower().replace("ae", "a").replace("oe", "o").replace("ue", "u").replace("ß", "ss")
    return s.replace("ä", "a").replace("ö", "o").replace("ü", "u")


def lamp_label(name: str, area_name: str) -> str:
    """A lamp's name without its room: 'Küche Spot Herd' in Küche -> 'Spot Herd'."""
    room = {_fold(w) for w in re.split(r"[\s_\-]+", area_name) if w}
    words = [w for w in re.split(r"[\s_\-]+", name.strip()) if w]
    kept = [w for w in words if _fold(w) not in room]
    return " ".join(kept) or name.strip()


# --------------------------------------------------------------------------- washing machine

_WASHER = re.compile(r"wasch|washer|washing|waschmaschine|laundry")
_NOT_WASHER = re.compile(r"trockn|dryer|geschirr|dish|sp(u|ue)l")
_REMAINING_RANK = ("remaining_program_time", "verbleibende_programmlaufzeit", "remaining", "verbleibend",
                   "restzeit", "time_left", "finish", "fertig_in")
_REMAINING = re.compile("|".join(_REMAINING_RANK))
_OPSTATE = re.compile(r"(operation_state|betriebszustand|program_state|programmstatus|_state$|_status$)")
RUN_STATES = {"run", "running", "in_use", "washing", "rinsing", "spinning", "programm_lauft", "laeuft"}
PAUSE_STATES = {"pause", "paused", "actionrequired", "action_required"}
DONE_STATES = {"finished", "finish", "end", "done", "complete", "completed", "programmende", "fertig"}


def pick_washer(sensor_ids: list[str]) -> dict[str, str]:
    """{"state", "remaining"} among a washing machine's sensors, guessed from their ids
    (an estimated remaining time only if there is no other)."""
    ids = sorted(e for e in sensor_ids if _WASHER.search(e) and not _NOT_WASHER.search(e))
    rem = sorted((e for e in ids if _REMAINING.search(e)),
                 key=lambda e: (next(i for i, k in enumerate(_REMAINING_RANK) if k in e),
                                "schatz" in e or "estimat" in e, e))
    state = [e for e in ids if _OPSTATE.search(e) and not _REMAINING.search(e)]
    state.sort(key=lambda e: ("operation_state" not in e and "betriebszustand" not in e, e))
    return {"state": state[0] if state else "", "remaining": rem[0] if rem else ""}


def washer_phase(state: str | None, left: int | None) -> str | None:
    """"run", "pause", "done" or None (off) from the operation state; without one, it runs
    while there is time left."""
    s = (state or "").lower()
    if s in PAUSE_STATES:
        return "pause"
    if s in DONE_STATES:
        return "done"
    if s in RUN_STATES:
        return "run"
    if not s and left:
        return "run"
    return None


def minutes_left(value: str | None, unit: str | None, device_class: str | None, now=None) -> int | None:
    """A remaining-time sensor's state in whole minutes: a duration (s, min, h, d; plain
    numbers count as minutes) or the time it ends (device class timestamp)."""
    if value in (None, "", "unknown", "unavailable"):
        return None
    if device_class == "timestamp":
        from datetime import datetime, timezone
        try:
            end = datetime.fromisoformat(str(value))
        except ValueError:
            return None
        now = now or datetime.now(timezone.utc)
        return max(0, round((end - now).total_seconds() / 60))
    try:
        v = float(value)
    except ValueError:
        return None
    per = {"s": 1 / 60, "min": 1, "h": 60, "d": 1440}.get(unit or "min", 1)
    return max(0, round(v * per))


# --------------------------------------------------------------------------- appliance switch per room

_COFFEE = re.compile(r"kaffee|coffee|espresso|gaggia|jura|delonghi|de_longhi|melitta|siebtr|barista|"
                     r"rancilio|lelit|(?<![a-z])sage_|krups|nespresso|saeco")


def appliance_icon(name: str) -> str | None:
    """"coffee" for a coffee machine's switch (by its name or id), else None (no guess)."""
    return "coffee" if _COFFEE.search(_fold(name).replace(" ", "_")) else None
