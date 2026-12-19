"""Cozy pictures for the LED display (168x32, 1 bit): house, floor cross-section, room.

Pure drawing with Pillow; muiboard.ui decides what to draw, muiboard.service shows it.
Every screen has 2 animation frames (frame 0/1): smoke, rain, stars, the cat's tail.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from .i18n import t as _t

W, H = 168, 32
GROUND = 31

# --------------------------------------------------------------------------- 3x5 font

_F = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "Q": "010101101110011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111", "Ä": "101010101111101", "Ö": "101010101101010",
    "Ü": "101000101101111", "0": "111101101101111", "1": "010110010010111", "2": "110001010100111",
    "3": "110001010001110", "4": "101101111001001", "5": "111100110001110", "6": "011100111101111",
    "7": "111001010010010", "8": "111101111101111", "9": "111101111001110", "°": "010101010000000",
    "%": "101001010100101", "?": "111001011000010", ":": "000010000010000", "-": "000000111000000", " ": "000000000000000",
    ".": "000000000000010", "/": "001001010100100", "!": "010010010000010", ",": "000000000010100",
    "'": "010010000000000", "+": "000010111010000", "(": "010100100100010", ")": "010001001001010",
}


def clean(s: str) -> str:
    """Upper case in the font's alphabet (ß -> SS, unknown characters -> space)."""
    s = s.upper().replace("ß", "SS").replace("ẞ", "SS")
    return "".join(c if c in _F else " " for c in s)


def text(d: ImageDraw.ImageDraw, x: int, y: int, s: str, fill: int = 1) -> int:
    for ch in clean(s):
        for i, bit in enumerate(_F[ch]):
            if bit == "1":
                d.point((x + i % 3, y + i // 3), fill=fill)
        x += 4
    return x


def text_w(s: str) -> int:
    return max(0, len(clean(s)) * 4 - 1)


def fit(s: str, width: int) -> str:
    return clean(s)[: max(1, (width + 1) // 4)].rstrip()


def wrap(s: str, width: int, lines: int) -> list[str]:
    """Words onto at most `lines` lines of `width` px; a too long word is cut, the rest dropped."""
    out: list[str] = []
    for word in clean(s).split():
        word = fit(word, width)
        if out and text_w(out[-1] + " " + word) <= width:
            out[-1] += " " + word
        elif len(out) < lines:
            out.append(word)
        else:
            break
    return out


def message(s: str) -> Image.Image:
    """A message from Home Assistant: up to four centred lines."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    lines = wrap(s, W - 4, 4)
    y = (H - (len(lines) * 7 - 2)) // 2
    for line in lines:
        text(d, (W - text_w(line)) // 2, y, line)
        y += 7
    return img


# --------------------------------------------------------------------------- sky + weather

def _sun(d, x, y):
    d.ellipse([x, y, x + 9, y + 9], outline=1)
    for a, b in (((x + 4, y - 3), (x + 5, y - 3)), ((x + 4, y + 12), (x + 5, y + 12)),
                 ((x - 3, y + 4), (x - 3, y + 5)), ((x + 12, y + 4), (x + 12, y + 5))):
        d.line([a, b], fill=1)
    d.point((x + 3, y + 4), fill=1)
    d.point((x + 6, y + 4), fill=1)
    d.line([x + 4, y + 7, x + 5, y + 7], fill=1)


def _moon(d, x, y):
    d.ellipse([x, y, x + 10, y + 10], outline=1)
    d.ellipse([x + 3, y - 2, x + 13, y + 8], fill=0)
    d.arc([x + 3, y - 2, x + 13, y + 8], 90, 200, fill=1)


def _cloud(d, x, y):
    """A small cloud, 14 wide and 8 high."""
    d.arc([x, y + 2, x + 6, y + 8], 90, 270, fill=1)
    d.arc([x + 3, y, x + 10, y + 7], 180, 360, fill=1)
    d.arc([x + 7, y + 2, x + 13, y + 8], 270, 90, fill=1)
    d.line([x + 3, y + 8, x + 10, y + 8], fill=1)


def weather_kind(condition: str | None) -> str:
    """HA weather condition -> "sun", "cloudy", "rain", "snow" or "clear" (no clouds, no sun)."""
    c = (condition or "").lower()
    if c in ("sunny", "windy"):
        return "sun"
    if c in ("rainy", "pouring", "lightning", "lightning-rainy", "hail"):
        return "rain"
    if c in ("snowy", "snowy-rainy"):
        return "snow"
    if c in ("cloudy", "partlycloudy", "fog", "windy-variant", "exceptional"):
        return "cloudy"
    return "clear"


def _precip(d, kind, drops, frame):
    for i, (rx, ry) in enumerate(drops):
        yy = ry + (frame * 3 + i) % 5
        if kind == "rain":
            d.line([rx, yy, rx - 1, yy + 2], fill=1)
        else:
            d.point((rx, yy), fill=1)


# --------------------------------------------------------------------------- house

# Tap regions of the house screen: zone -> boxes (x0, y0, x1, y1), a little generous for fingers.
HOUSE_REGIONS: dict[str, list[tuple[int, int, int, int]]] = {
    "og": [(34, 0, 78, 21)],
    "eg": [(34, 22, 78, 31)],
    "wing": [(78, 0, 102, 31)],
    "garden": [(0, 10, 34, 31), (102, 10, 126, 31)],
}


def _bin(d, x, y, letter: str | None = None):
    """A wheelie bin, 7 wide and 10 high, top-left x,y (lid). letter: cut out of its body."""
    d.line([x, y, x + 6, y], fill=1)  # lid
    d.point((x + 6, y - 1), fill=1)  # handle
    d.rectangle([x + 1, y + 1, x + 5, y + 8], fill=1)
    d.point((x + 1, y + 9), fill=1)  # wheel
    if letter:
        text(d, x + 2, y + 3, letter, fill=0)
    else:
        d.line([x + 3, y + 3, x + 3, y + 6], fill=0)


_WASHER = ["#######", "#.#...#", "#######", "#.###.#", "##...##", "##...##", "##...##",
           "#.###.#", "#.....#", "#######"]  # 7x10, the door rows 3..7


def _washer(d, x, y, state: str, left: int | None, frame: int):
    """The washing machine, 7 wide and 10 high at x,y, the time left (h:mm) above it.
    state: "run" (the drum turns), "pause" (the time blinks) or "done" (the door blinks)."""
    for dy, row in enumerate(_WASHER):
        for dx, c in enumerate(row):
            if c == "#":
                d.point((x + dx, y + dy), fill=1)
    if state == "run":
        d.point((x + (2 if frame else 4), y + 5), fill=1)
    elif state == "done" and frame == 0:
        d.rectangle([x + 2, y + 4, x + 4, y + 6], fill=1)
    if left is not None and state != "done" and not (state == "pause" and frame):
        s = f"{left // 60}:{left % 60:02d}"
        text(d, x + 3 - text_w(s) // 2, y - 7, s)


_CARS = {  # 7x5 side views, "#" = lit pixel
    "sleek": ["..###..", ".#...#.", "#######", "#######", ".#...#."],
    "boxy": [".####..", ".#..#.#", "#######", "#######", ".#...#."],
}


def car(d, x, y, shape="sleek"):
    for dy, row in enumerate(_CARS.get(shape, _CARS["sleek"])):
        for dx, c in enumerate(row):
            if c == "#":
                d.point((x + dx, y + dy), fill=1)


SOLAR_PANELS = (37, 41, 45, 49, 53)  # x of the panels on the left roof slope

CAR_SLOTS = (81, 89)  # x of the two cars in the garage (y 26..30); the first is by the wallbox


TRASH_BOX = (122, 14, 135, 31)  # the bin on the house picture, a little generous
BATTERY_BOX = (29, 12, 38, 31)  # the house battery left of the house
SOLAR_BOX = (34, 0, 56, 13)  # the panels on the left roof slope (before the upper floor)

# The pet on the garage roof is the assistant button; checked before the wing below it.
CAT_BOX = (85, 0, 104, 12)


def house_hit(x: float, y: float) -> str:
    """Zone id, "cat" (the pet, whoever it is today) or "sky" (everything else: weather)."""
    x0, y0, x1, y1 = CAT_BOX
    if x0 <= x <= x1 and y0 <= y <= y1:
        return "cat"
    for zone, boxes in HOUSE_REGIONS.items():
        for x0, y0, x1, y1 in boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return zone
    return "sky"


def _cat(d, x, y, asleep, frame):
    d.line([x + 1, y + 1, x + 1, y + 3], fill=1)
    d.point((x + 2, y + 2), fill=1)
    d.line([x + 7, y + 1, x + 7, y + 3], fill=1)
    d.point((x + 6, y + 2), fill=1)
    d.line([x + 3, y + 3, x + 5, y + 3], fill=1)
    d.arc([x, y + 2, x + 8, y + 9], 180, 360, fill=1)
    d.line([x, y + 6, x, y + 8], fill=1)
    d.line([x + 8, y + 6, x + 8, y + 8], fill=1)
    if asleep:
        d.line([x + 2, y + 5, x + 3, y + 5], fill=1)
        d.line([x + 5, y + 5, x + 6, y + 5], fill=1)
        text(d, x + 10, y - 3 - frame, "Z")
    else:
        d.point((x + 2, y + 5), fill=1)
        d.point((x + 6, y + 5), fill=1)
    d.line([x + 9, y + 8, x + 11, y + 6 + frame], fill=1)


def _dog(d, x, y, asleep, frame):
    if asleep:  # lying flat, head on paws
        d.rectangle([x + 3, y + 6, x + 11, y + 8], outline=1)
        d.rectangle([x, y + 5, x + 4, y + 8], outline=1)
        d.line([x + 3, y + 5, x + 4, y + 7], fill=1)
        d.line([x + 1, y + 6, x + 2, y + 6], fill=1)
        text(d, x + 10, y - 3 - frame, "Z")
        return
    d.rectangle([x + 3, y + 5, x + 11, y + 8], outline=1)  # body
    d.line([x + 4, y + 8, x + 4, y + 8], fill=1)
    d.rectangle([x, y + 1, x + 4, y + 5], outline=1)  # head
    d.line([x + 4, y + 1, x + 5, y + 4], fill=1)  # floppy ear
    d.point((x + 2, y + 3), fill=1)
    d.point((x - 1, y + 4), fill=1)  # nose
    d.line([x + 11, y + 5, x + 13, y + 2 + frame], fill=1)  # wagging tail


def _fish(d, x, y, asleep, frame):
    d.ellipse([x, y, x + 13, y + 9], outline=1)  # round glass
    d.line([x + 4, y, x + 9, y], fill=0)  # open top
    d.line([x + 3, y + 1, x + 10, y + 1], fill=1)  # rim
    d.line([x + 2, y + 3, x + 11, y + 3], fill=1)  # water line
    fx = x + 4 + (0 if asleep else frame * 2)
    d.ellipse([fx, y + 5, fx + 4, y + 7], fill=1)
    d.polygon([(fx + 4, y + 6), (fx + 6, y + 5), (fx + 6, y + 7)], fill=1)
    if not asleep:
        d.point((fx + 1, y + 2 - frame), fill=1)  # bubble


def _bunny(d, x, y, asleep, frame):
    d.ellipse([x, y + 4, x + 8, y + 9], outline=1)  # body
    d.ellipse([x + 7, y + 1, x + 12, y + 6], outline=1, fill=0)  # head
    d.line([x + 8, y + 1, x + 7 - frame, y - 3], fill=1)  # ears
    d.line([x + 10, y + 1, x + 11, y - 3], fill=1)
    d.point((x - 1, y + 6), fill=1)  # tail
    if asleep:
        d.line([x + 9, y + 3, x + 10, y + 3], fill=1)
    else:
        d.point((x + 10, y + 3), fill=1)
    d.ellipse([x + 12, y + 5, x + 15, y + 9], outline=1)  # an egg
    d.line([x + 12, y + 7, x + 15, y + 7], fill=1)


def _santa(d, x, y, asleep, frame):
    d.polygon([(x + 1, y + 3), (x + 9, y + 3), (x + 7, y - 2)], fill=1)  # hat
    d.point((x + 9 + frame, y - 3), fill=1)  # bobble
    d.line([x, y + 4, x + 10, y + 4], fill=1)  # brim
    d.point((x + 3, y + 6), fill=1)
    d.point((x + 7, y + 6), fill=1)
    d.polygon([(x + 1, y + 7), (x + 9, y + 7), (x + 5, y + 12)], fill=1)  # beard
    d.ellipse([x + 11, y + 4, x + 16, y + 9], outline=1)  # sack
    d.line([x + 12, y + 3, x + 14, y + 4], fill=1)
    if asleep:
        text(d, x + 12, y - 4 - frame, "Z")


def _pumpkin(d, x, y, asleep, frame):
    glow = asleep  # at night the pumpkin glows: filled, face cut out
    d.ellipse([x, y + 3, x + 13, y + 12], outline=1, fill=1 if glow else 0)
    d.line([x + 6, y + 1, x + 7, y + 3], fill=1)  # stem
    d.line([x + 8, y + 1, x + 10, y], fill=1)  # leaf
    eye = 0 if glow else 1
    d.polygon([(x + 3, y + 7), (x + 5, y + 7), (x + 4, y + 5)], fill=eye)
    d.polygon([(x + 8, y + 7), (x + 10, y + 7), (x + 9, y + 5)], fill=eye)
    for i, mx in enumerate(range(x + 3, x + 11, 2)):
        d.line([mx, y + 9 + i % 2, mx + 1, y + 10 - i % 2], fill=eye)


PETS = {"cat": _cat, "dog": _dog, "fish": _fish, "bunny": _bunny, "santa": _santa,
        "pumpkin": _pumpkin}


def person(d, x, y, fill=1):
    """A little person, 3 wide and 6 high, top-left x,y."""
    d.point((x + 1, y), fill=fill)
    d.line([x, y + 2, x + 2, y + 2], fill=fill)
    d.line([x + 1, y + 1, x + 1, y + 4], fill=fill)
    d.point((x, y + 5), fill=fill)
    d.point((x + 2, y + 5), fill=fill)


def robot(d, x, y, frame=0, error=False, right=False):
    """A little vacuum robot from the side, 7 wide and 3 high, top-left x,y; wheels turn.
    right: it drives to the right (its eye at the front)."""
    d.line([x + 1, y, x + 5, y], fill=1)
    d.line([x, y + 1, x + 6, y + 1], fill=1)
    d.point((x + 5 if right else x + 1, y + 1), fill=0)  # its eye, at the front
    d.point((x + 1 + frame, y + 2), fill=1)
    d.point((x + 4 + frame, y + 2), fill=1)
    if error and frame == 0:
        d.line([x + 3, y - 6, x + 3, y - 3], fill=1)
        d.point((x + 3, y - 1), fill=1)


# On the house picture the robot stays on the lawn left of the house and only wiggles a
# little; a mower will get the same on the right, by the shed.
ROBOT_LAWN = (8, 28)  # x (middle of its wiggle), top y
ROBOT_WIGGLE = 2  # px left and right


def _silhouette(d, box, fill):
    """Head and shoulders standing in a window or door."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2
    d.point((cx, y0 + 2), fill=fill)
    d.line([cx, y0 + 3, cx, y1 - 1], fill=fill)
    d.line([cx - 1, y0 + 3, cx + 1, y0 + 3], fill=fill)
    d.line([cx - 1, y1 - 1, cx + 1, y1 - 1], fill=fill)


def _window(d, box, lit, someone=False):
    """Someone home: a shadow against the light, or a faint outline in a dark window."""
    d.rectangle(box, outline=1, fill=1 if lit else 0)
    if someone:
        _silhouette(d, box, 0 if lit else 1)
    elif lit:  # window cross shows through the glow
        x0, y0, x1, y1 = box
        d.line([(x0 + x1) // 2, y0, (x0 + x1) // 2, y1], fill=0)
        d.line([x0, (y0 + y1) // 2, x1, (y0 + y1) // 2], fill=0)


def house(weather: str = "clear", night: bool = False, lit: set | frozenset = frozenset(),
          frame: int = 0, temp: str | None = None, clock: str = "", pet: str = "cat",
          people: set | frozenset = frozenset(), vacuum: tuple | None = None,
          trash: bool = False, cars: list | tuple = (), wallbox: str | None = None,
          solar: float | None = None, battery: tuple | None = None, door: str | None = None,
          washer: tuple | None = None) -> Image.Image:
    """lit: any of "og", "eg", "wing", "garage", "sauna".
    door: the garage door: "open", "closed", "opening", "closing", or None (no door known).
    people: where someone is: "og", "eg", "wing" (a window), "door" (hallways), "sauna".
    vacuum: (phase 0..1 of its wiggle, error, heading right) while the robot is out.
    trash: a bin stands by the street (something goes out; tap it for which).
    cars: shapes of the cars at home, in garage order ("sleek", "boxy"); wallbox: None, or
    "plugged" / "charging" for the first of them.
    solar: PV power as 0..1 of the scale (None: no panels); battery: (charge 0..1,
    "charging" / "discharging" / None) for the house battery left of the house.
    pet: who sits on the garage roof (see PETS).
    washer: (state, minutes left or None) while the washing machine runs or is done; it
    stands where the bin goes, and the bin wins."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.line([0, GROUND, W - 1, GROUND], fill=1)
    # sky
    if night:
        _moon(d, 6, 3)
        for sx, sy in ((24, 4), (110, 3), (130, 9), (150, 2)):
            if (sx + frame) % 2:
                d.point((sx, sy), fill=1)
            else:
                d.line([sx - 1, sy, sx + 1, sy], fill=1)
                d.line([sx, sy - 1, sx, sy + 1], fill=1)
    elif weather == "sun":
        _sun(d, 7, 5)
    if weather in ("cloudy", "rain", "snow"):
        _cloud(d, 130 + frame, 1)
        _cloud(d, 22 if night else 2, 2)
    if weather in ("rain", "snow"):
        _precip(d, weather, ((132, 15), (138, 19), (144, 14), (10, 18), (16, 22), (128, 22)), frame)
    # main house (x 40..76): OG + EG under a gable roof, chimney with smoke
    x0, x1 = 40, 76
    mid = (x0 + x1) // 2
    d.rectangle([x0, 14, x1, GROUND], outline=1)
    d.line([x0 - 4, 15, mid, 2], fill=1)
    d.line([mid, 2, x1 + 4, 15], fill=1)
    d.rectangle([66, 4, 69, 9], outline=1)
    d.arc([65 + frame, -3, 71 + frame, 2], 200, 340, fill=1)
    d.point((68 + frame, 0), fill=1)
    for wx in (45, 66):
        _window(d, [wx, 16, wx + 5, 21], "og" in lit, wx == 45 and "og" in people)
    _window(d, [45, 24, 50, 29], "eg" in lit, "eg" in people)
    d.arc([55, 22, 62, 30], 180, 360, fill=1)  # round-top door
    d.line([55, 26, 55, GROUND], fill=1)
    d.line([62, 26, 62, GROUND], fill=1)
    if "door" in people:
        person(d, 57, 24)
    else:
        d.point((60, 28), fill=1)
    if solar is not None:  # panels on the left roof slope, one more lit per fifth of the scale
        lit_panels = round(max(0.0, min(1.0, solar)) * len(SOLAR_PANELS))
        for i, px in enumerate(SOLAR_PANELS):
            for x in (px, px + 1, px + 2):  # on top of the roof; lit ones stand taller
                y = round(15 - (x - (x0 - 4)) * 13 / (mid - x0 + 4)) - 1
                d.point((x, y), fill=1)
                if i < lit_panels:
                    d.line([x, y - 2, x, y - 1], fill=1)
    if battery is not None:
        charge, flow = battery
        bx, by = 32, 21  # 5 wide, 10 high, by the house wall
        d.rectangle([bx, by + 1, bx + 4, GROUND - 1], outline=1)
        d.line([bx + 1, by, bx + 3, by], fill=1)  # terminal
        rows = round(max(0.0, min(1.0, charge)) * 7)
        if rows:
            d.rectangle([bx + 1, GROUND - 1 - rows, bx + 3, GROUND - 2], fill=1)
        if flow == "charging":  # arrow down into the battery, nudging
            ay = by - 5 + frame
            d.polygon([(bx + 2, ay + 2), (bx, ay), (bx + 4, ay)], fill=1)
        elif flow == "discharging":  # arrow up out of it
            ay = by - 3 - frame
            d.polygon([(bx + 2, ay - 2), (bx, ay), (bx + 4, ay)], fill=1)
    # wing (x 76..100): office above the garage, flat roof, the cat on top
    d.rectangle([76, 13, 100, GROUND], outline=1)
    d.line([76, 13, 102, 13], fill=1)
    _window(d, [80, 15, 87, 20], "wing" in lit, "wing" in people)
    d.rectangle([80, 23, 97, GROUND], outline=1)
    if door is None:  # no door known: it stands open while cars are home
        door = "open" if cars else "closed"
    if door == "open":  # rolled up under the lintel
        d.line([81, 24, 96, 24], fill=1)
        if "garage" in lit and not cars:
            d.rectangle([82, 26, 95, GROUND - 1], fill=1)
    else:  # slats down to the floor, or part of the way while it moves
        bottom = {"opening": 27 - 2 * frame, "closing": 25 + 2 * frame}.get(door, GROUND - 1)
        for gy in range(24, bottom + 1, 2):
            d.line([81, gy, 96, gy], fill=1)
    shut = door == "closed"
    if not shut:
        for shape, cx in zip(cars, CAR_SLOTS):
            car(d, cx, 26, shape)
    if wallbox and cars and not shut:  # on the wall left of the garage, a cable to the first car
        d.rectangle([77, 23, 79, 26], outline=1, fill=1 if wallbox != "charging" or frame == 0 else 0)
        d.line([78, 27, 78, 29], fill=1)
        d.line([79, 29, 80, 28], fill=1)
    elif wallbox == "charging" and cars and frame == 0:  # behind the closed door: a flash
        d.rectangle([84, 24, 93, GROUND - 1], fill=0)
        d.line([(90, 24), (87, 27), (90, 27), (87, 30)], fill=1)
    PETS.get(pet, _cat)(d, 89, 4, night, frame)
    # garden: round tree left, sauna hut right
    d.ellipse([18, 15, 30, 26], outline=1)
    d.line([24, 26, 24, GROUND], fill=1)
    d.point((22, 19), fill=1)
    d.point((26, 22), fill=1)
    d.line([105, 22, 113, 17], fill=1)
    d.line([113, 17, 121, 22], fill=1)
    d.rectangle([106, 22, 120, GROUND], outline=1)
    d.rectangle([111, 25, 115, GROUND], outline=1, fill=1 if "sauna" in lit else 0)
    if "sauna" in people:
        _silhouette(d, [111, 25, 115, GROUND], 0 if "sauna" in lit else 1)
    if "sauna" in lit:
        d.point((117, 15 - frame), fill=1)
        d.point((118, 13 - frame), fill=1)
    if vacuum:  # out cleaning: on the lawn left of the house, wiggling
        phase, error, right = vacuum
        cx, ty = ROBOT_LAWN
        robot(d, round(cx - ROBOT_WIGGLE + 2 * ROBOT_WIGGLE * phase), ty, frame, error, right)
    if trash:
        _bin(d, TRASH_BOX[0] + 2, 21)
    elif washer:
        _washer(d, TRASH_BOX[0] + 2, 21, washer[0], washer[1], frame)
    # time + temperature, quietly on the right
    if clock:
        text(d, W - text_w(clock) - 2, 18, clock)
    if temp:
        text(d, W - text_w(temp) - 2, 24, temp)
    return img


# --------------------------------------------------------------------------- floor

ICONS = ("bed", "sofa", "pot", "table", "tub", "desk", "car", "door", "heart", "steam",
         "stairs", "tree", "shed", "box")


def icon(d, kind, x, y):
    """Tiny room icons, about 11x8, top-left at x,y."""
    if kind == "bed":
        d.rectangle([x, y + 3, x + 10, y + 5], outline=1)
        d.line([x, y, x, y + 7], fill=1)
        d.line([x + 10, y + 2, x + 10, y + 7], fill=1)
        d.rectangle([x + 1, y + 1, x + 3, y + 2], outline=1)
    elif kind == "sofa":
        d.rectangle([x + 1, y + 1, x + 9, y + 4], outline=1)
        d.rectangle([x, y + 3, x + 10, y + 6], outline=1)
        d.point((x, y + 7), fill=1)
        d.point((x + 10, y + 7), fill=1)
    elif kind == "pot":
        d.rectangle([x + 2, y + 3, x + 8, y + 7], outline=1)
        d.line([x, y + 3, x + 10, y + 3], fill=1)
        d.point((x + 4, y), fill=1)
        d.point((x + 6, y + 1), fill=1)
    elif kind == "table":
        d.line([x, y + 3, x + 10, y + 3], fill=1)
        d.line([x + 2, y + 3, x + 2, y + 7], fill=1)
        d.line([x + 8, y + 3, x + 8, y + 7], fill=1)
        d.ellipse([x + 4, y, x + 6, y + 2], outline=1)
    elif kind == "tub":
        d.arc([x, y + 1, x + 10, y + 9], 0, 180, fill=1)
        d.line([x, y + 5, x + 10, y + 5], fill=1)
        d.line([x + 1, y + 1, x + 1, y + 4], fill=1)
        d.point((x + 2, y + 1), fill=1)
    elif kind == "desk":
        d.line([x, y + 4, x + 10, y + 4], fill=1)
        d.line([x + 1, y + 4, x + 1, y + 7], fill=1)
        d.line([x + 9, y + 4, x + 9, y + 7], fill=1)
        d.rectangle([x + 3, y, x + 7, y + 3], outline=1)
    elif kind == "car":
        d.rectangle([x, y + 3, x + 10, y + 5], outline=1)
        d.line([x + 2, y + 3, x + 3, y + 1], fill=1)
        d.line([x + 3, y + 1, x + 7, y + 1], fill=1)
        d.line([x + 7, y + 1, x + 8, y + 3], fill=1)
        d.point((x + 2, y + 6), fill=1)
        d.point((x + 8, y + 6), fill=1)
    elif kind == "heart":
        d.point((x + 3, y + 1), fill=1)
        d.point((x + 7, y + 1), fill=1)
        d.line([x + 2, y + 2, x + 8, y + 2], fill=1)
        d.line([x + 2, y + 3, x + 8, y + 3], fill=1)
        d.line([x + 3, y + 4, x + 7, y + 4], fill=1)
        d.line([x + 4, y + 5, x + 6, y + 5], fill=1)
        d.point((x + 5, y + 6), fill=1)
    elif kind == "steam":
        for sx in (x + 2, x + 5, x + 8):
            d.point((sx, y), fill=1)
            d.point((sx + 1, y + 2), fill=1)
            d.point((sx, y + 4), fill=1)
        d.line([x, y + 7, x + 10, y + 7], fill=1)
    elif kind == "stairs":
        for i in range(4):
            d.line([x + i * 3, y + 7 - i * 2, x + i * 3 + 2, y + 7 - i * 2], fill=1)
            d.line([x + i * 3 + 2, y + 7 - i * 2, x + i * 3 + 2, y + 5 - i * 2], fill=1)
    elif kind == "tree":
        d.ellipse([x + 2, y - 2, x + 8, y + 4], outline=1)
        d.line([x + 5, y + 4, x + 5, y + 7], fill=1)
    elif kind == "shed":
        d.line([x, y + 3, x + 5, y], fill=1)
        d.line([x + 5, y, x + 10, y + 3], fill=1)
        d.rectangle([x + 1, y + 3, x + 9, y + 7], outline=1)
        d.rectangle([x + 4, y + 5, x + 6, y + 7], outline=1)
    elif kind == "box":
        d.rectangle([x + 2, y + 2, x + 8, y + 7], outline=1)
        d.line([x + 2, y + 4, x + 8, y + 4], fill=1)
    else:  # door
        d.rectangle([x + 3, y, x + 7, y + 7], outline=1)
        d.point((x + 6, y + 4), fill=1)


def _small_lamp(d, cx, top, on):
    d.line([cx, top, cx, top + 2], fill=1)
    y = top + 2
    d.polygon([(cx - 1, y), (cx + 1, y), (cx + 4, y + 4), (cx - 4, y + 4)], outline=1, fill=1 if on else 0)
    if on:
        for dx, dy in ((-5, 6), (-2, 7), (2, 7), (5, 6)):
            d.point((cx + dx, y + dy), fill=1)


def floor_hit(x: float, n: int) -> int | None:
    if n <= 0:
        return None
    return max(0, min(n - 1, int(x / (W / n))))


def floor(rooms: list[tuple], kind: str = "floor", sel: int | None = None) -> Image.Image:
    """rooms: [(label, icon, light_on or None if no light[, someone there[, robot]])];
    robot: (state, phase 0..1 along the room's floor, heading right) or None;
    kind: "roof", "floor" or "outdoor"."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    top, bottom = 2, GROUND
    d.line([0, bottom, W - 1, bottom], fill=1)
    if kind == "roof":
        d.line([0, top + 6, 6, top], fill=1)
        d.line([W - 7, top, W - 1, top + 6], fill=1)
        d.line([6, top, W - 7, top], fill=1)
    elif kind == "outdoor":
        for gx in range(3, W, 9):
            d.point((gx, bottom - 1), fill=1)
    else:
        d.line([0, top, W - 1, top], fill=1)
    n = len(rooms)
    if not n:
        text(d, (W - text_w(_t("no_rooms"))) // 2, 14, _t("no_rooms"))
        return img
    cw = W / n
    for i, (label, kind_icon, on, *rest) in enumerate(rooms):
        x0 = round(i * cw)
        cx = round(x0 + cw / 2)
        lab = fit(label, int(cw) - 3)
        lx = cx - text_w(lab) // 2
        if kind == "outdoor":
            px = lx - 5  # lantern on a post
            d.line([px, 6, px, bottom - 1], fill=1)
            if on is not None:
                d.rectangle([px - 2, 2, px + 2, 6], outline=1, fill=1 if on else 0)
                if on:
                    d.point((px - 4, 4), fill=1)
                    d.point((px + 4, 4), fill=1)
        else:
            if i:
                d.line([x0, top + 1, x0, bottom - 5], fill=1)  # wall, door gap at the bottom
            if on is not None:
                _small_lamp(d, cx, top + 1, on)
        icon(d, kind_icon, cx - 5, 12)
        if rest and rest[0]:
            person(d, cx + 8, 13)
        if len(rest) > 1 and rest[1]:  # (state, phase 0..1, heading right): on the room's floor
            state, phase, right = rest[1]
            rx0, rx1 = round(x0 + 2), round(x0 + cw - 10)
            robot(d, round(rx0 + (rx1 - rx0) * phase), 28, 0, state == "error", right)
        text(d, lx, 23, lab)
        if i == sel:
            d.line([lx - 1, 29, lx + text_w(lab), 29], fill=1)
    return img


# --------------------------------------------------------------------------- room

ROOM_MUSIC_BOX = (0, 0, 46, 31)  # the room's own corner: its music when something plays
ROOM_ROBOT_LANE = (48, 86, 28)  # along the floor under the lamp
ROOM_LIGHT_BOX = (48, 0, 94, 31)
ROOM_COVER_BOX = (96, 0, 134, 31)
ROOM_HEAT_BOX = (136, 0, 167, 31)
ROOM_APPLIANCE_BOX = (81, 0, 100, 31)  # between lamp and window, when the room has one
APPLIANCE_X = 84  # where it stands on the floor


def room_hit(x: float, y: float, appliance: bool = False) -> str | None:
    if appliance:
        x0, y0, x1, y1 = ROOM_APPLIANCE_BOX
        if x0 <= x <= x1 and y0 <= y <= y1:
            return "appliance"
    for name, (x0, y0, x1, y1) in (("light", ROOM_LIGHT_BOX), ("cover", ROOM_COVER_BOX),
                                   ("heat", ROOM_HEAT_BOX)):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return name
    return None


_APPLIANCES = {  # front views standing on the floor, "#" = lit; "o" = lit while it is on
    "coffee": ["#############", "#.o.........#", "#############", "#...........#", "#...#####...#",
               "#.....#.....#", "#...........#", "#...........#", "#...#...#...#", "#...#####...#",
               "#...........#", "#############"],
    "plug": ["..#.#..", "..#.#..", "#######", "#ooooo#", "#ooooo#", ".#ooo#.", "..###..",
             "...#...", "...#..."],
}


def _appliance(d, x, kind: str, on: bool | None, frame: int):
    """A coffee machine (steaming while on) or a plug (filled while on), on the floor at x."""
    rows = _APPLIANCES.get(kind, _APPLIANCES["plug"])
    y = GROUND - len(rows)
    for dy, row in enumerate(rows):
        for dx, c in enumerate(row):
            if c == "#" or (c == "o" and on):
                d.point((x + dx, y + dy), fill=1)
    if on and kind == "coffee":  # a drip from the spout into the cup, steam over the machine
        d.point((x + 6, y + 6 + frame), fill=1)
        for i, sx in enumerate((x + 4, x + 8)):
            d.point((sx + (frame + i) % 2, y - 2), fill=1)
            d.point((sx + (frame + i + 1) % 2, y - 4), fill=1)


def _big_lamp(d, cx, top, on):
    d.line([cx, top, cx, top + 4], fill=1)
    y = top + 4
    d.pieslice([cx - 6, y, cx + 6, y + 10], 180, 360, outline=1, fill=1 if on else 0)
    if on:
        for dx, dy in ((-9, 8), (-4, 9), (4, 9), (9, 8), (0, 10)):
            d.point((cx + dx, y + dy), fill=1)


def _weather_window(d, x, y, w, h, weather, closed_pct, frame):
    d.rectangle([x, y, x + w, y + h], outline=1)
    inner = Image.new("1", (w - 1, h - 1), 0)
    di = ImageDraw.Draw(inner)
    if weather in ("rain", "snow"):
        for i, (rx, ry) in enumerate(((3, 2), (9, 6), (15, 3), (6, 11), (13, 12), (18, 9))):
            yy = (ry + frame * 2) % (h - 3)
            if weather == "rain":
                di.line([rx, yy, rx - 1, yy + 2], fill=1)
            else:
                di.point((rx, yy), fill=1)
    elif weather == "sun":
        di.ellipse([w - 12, 2, w - 5, 9], outline=1)
    elif weather == "cloudy":
        di.arc([3, 4, 11, 12], 180, 360, fill=1)
        di.arc([8, 2, 18, 12], 180, 360, fill=1)
    d.bitmap((x + 1, y + 1), inner, fill=1)
    d.line([x + w // 2, y, x + w // 2, y + h], fill=1)
    d.line([x, y + h // 2, x + w, y + h // 2], fill=1)
    if closed_pct:
        rows = round((h - 1) * closed_pct / 100)
        if rows:
            d.rectangle([x + 1, y + 1, x + w - 1, y + rows], fill=0)
            for r in range(0, rows, 2):
                d.line([x + 1, y + 1 + r, x + w - 1, y + 1 + r], fill=1)
    d.line([x - 2, y + h + 1, x + w + 2, y + h + 1], fill=1)


def _gate(d, x0, y0, x1, y1, state, ask, frame):
    """Garage door: panels down when closed, rolled up when open, arrow while moving."""
    d.rectangle([x0, y0, x1, y1], outline=1)
    d.line([x0 - 2, y0, x1 + 2, y0], fill=1)
    if state in ("open", "opening", "closing"):
        rows = range(y0 + 2, y0 + 5, 2) if state == "open" else range(y0 + 2, (y0 + y1) // 2, 2)
    else:
        rows = range(y0 + 2, y1, 2)
    for gy in rows:
        d.line([x0 + 1, gy, x1 - 1, gy], fill=1)
    cx = (x0 + x1) // 2
    if state in ("opening", "closing") and not ask:
        ay = y1 - 6
        if state == "opening":
            d.polygon([(cx - 3, ay + 3), (cx + 3, ay + 3), (cx, ay - (frame % 2))], fill=1)
        else:
            d.polygon([(cx - 3, ay - 1), (cx + 3, ay - 1), (cx, ay + 3 + (frame % 2))], fill=1)
    if ask:  # "OPEN?" / "CLOSE?": tap again to confirm
        tw = text_w(ask)
        bx = cx - tw // 2
        d.rectangle([bx - 2, y1 - 10, bx + tw + 1, y1 - 2], fill=1 if frame % 2 == 0 else 0, outline=1)
        text(d, bx, y1 - 8, ask, fill=0 if frame % 2 == 0 else 1)


def room(label: str, kind_icon: str, light_on: bool | None, closed_pct: int | None,
         temp: float | None, weather: str = "clear", frame: int = 0, side: str | None = "window",
         gate: str | None = None, ask: str | None = None,
         heat: tuple | None = None, someone: bool = False,
         humidity: float | None = None, vacuum: tuple | None = None,
         music: str | None = None, appliance: tuple | None = None) -> Image.Image:
    """light_on None: no light in the room. appliance: (kind, on) of its switch (coffee, plug).

    side: "window" (with a shutter closed_pct % down; None = position unknown), "gate"
    (garage door in state `gate`, `ask` = confirm prompt), or None (nothing to control).
    """
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.line([0, 1, W - 1, 1], fill=1)
    d.line([0, GROUND, W - 1, GROUND], fill=1)
    icon(d, kind_icon, 6, 9)
    if someone:
        person(d, 20, 9)
    if music:  # "playing" (the note bounces) or "paused": tap for the media page
        _note(d, 29, 7 - (frame if music == "playing" else 0), filled=music == "playing")
    if vacuum:  # the robot is in this room: (state, phase 0..1 along the floor, heading right)
        state, phase, right = vacuum
        x0, x1, ty = ROOM_ROBOT_LANE
        robot(d, round(x0 + (x1 - x0) * phase), ty, frame, state == "error", right)
    text(d, 6, 21, fit(label, 40))
    if light_on is not None:
        _big_lamp(d, 70, 2, light_on)
    if appliance:
        _appliance(d, APPLIANCE_X, appliance[0], appliance[1], frame)
    if side == "window":
        _weather_window(d, 104, 6, 22, 19, weather, closed_pct, frame)
    elif side == "gate":
        _gate(d, 101, 8, 129, GROUND, gate, ask, frame)
    # right column, top to bottom: temperature, humidity, thermostat (tap: its menu)
    rows = []
    if temp is not None:
        rows.append(("temp", f"{round(temp)}°"))
    if humidity is not None:
        rows.append(("hum", f"{round(humidity)}%"))
    if heat:
        mode, target, heating = heat
        rows.append(("heat", _t("off") if mode == "off" else fmt_temp(target, 1).rstrip("°")))
    if temp is not None:
        d.ellipse([140, 20, 144, 24], outline=1, fill=1)
        d.rectangle([141, 8, 143, 20], outline=1)
        d.line([142, 14, 142, 20], fill=1)
    top = {1: 13, 2: 9, 3: 5}.get(len(rows), 13)
    for i, (kind, s) in enumerate(rows):
        y = top + i * 8
        if kind == "heat":
            _flame(d, 149, y - 1, heat[2])
        text(d, 155 if kind == "heat" else 149, y, s)
    return img


# --------------------------------------------------------------------------- shutter bar

BAR_X0, BAR_X1 = 16, 151  # tap anywhere in x: left = open, right = closed


def bar_hit(x: float) -> int:
    """Tap position -> closed %, in steps of 10 (taps past the ends give 0 / 100)."""
    f = (x - BAR_X0) / (BAR_X1 - BAR_X0)
    return int(max(0, min(10, round(f * 10))) * 10)


def cover_bar(label: str, closed_pct: int | None, frame: int = 0) -> Image.Image:
    """How far the shutter is down: a bar filled with slats from the left."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    text(d, 2, 2, _t("open"))
    text(d, W - text_w(_t("closed")) - 2, 2, _t("closed"))
    title = fit(label, 90)
    text(d, (W - text_w(title)) // 2, 2, title)
    y0, y1 = 10, 21
    d.rectangle([BAR_X0, y0, BAR_X1, y1], outline=1)
    if closed_pct:
        xe = BAR_X0 + round((BAR_X1 - BAR_X0) * closed_pct / 100)
        for xx in range(BAR_X0 + 2, xe, 3):
            d.line([xx, y0 + 2, xx, y1 - 2], fill=1)
        d.line([xe, y0 - 2, xe, y1 + 2], fill=1)
    for i in range(11):
        tx = BAR_X0 + round((BAR_X1 - BAR_X0) * i / 10)
        d.line([tx, y1 + 2, tx, y1 + (3 if i % 5 else 4)], fill=1)
    if closed_pct is not None:
        s = _t("pct_closed", closed_pct) if closed_pct else _t("is_open")
        text(d, (W - text_w(s)) // 2, 26, s)
    return img


# --------------------------------------------------------------------------- lamps of a room

LAMP_COLS, LAMP_ROWS = 3, 3
LAMP_CW, LAMP_RH = W // LAMP_COLS, 11  # cell: 56 x 11
LAMPS_PER_PAGE = LAMP_COLS * LAMP_ROWS


def lamp_hit(x: float, y: float) -> int:
    """Tap -> cell index (row by row)."""
    c = int(max(0, min(LAMP_COLS - 1, x // LAMP_CW)))
    r = int(max(0, min(LAMP_ROWS - 1, y // LAMP_RH)))
    return r * LAMP_COLS + c


def _bulb_dot(d, x, y, on):
    """A 5x5 bulb: filled while on, an outline while off, a dash when unreachable."""
    if on is None:
        d.line([x, y + 2, x + 4, y + 2], fill=1)
    elif on:
        d.ellipse([x, y, x + 4, y + 4], fill=1)
    else:
        d.ellipse([x, y, x + 4, y + 4], outline=1)


def lamps(items: list[tuple[str, bool | None, bool]], more: str | None = None) -> Image.Image:
    """Up to 9 cells of (name, on, dimmable); `more` ("1/2") takes the last cell."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    cells = list(items[: LAMPS_PER_PAGE - (1 if more else 0)])
    for i, (name, on, dim) in enumerate(cells):
        x, y = (i % LAMP_COLS) * LAMP_CW, (i // LAMP_COLS) * LAMP_RH + 1
        _bulb_dot(d, x + 1, y, on)
        text(d, x + 8, y, fit(name, LAMP_CW - 10))
        if dim:  # a dimmable lamp: a small mark under its bulb (long press = dimmer)
            d.line([x + 1, y + 6, x + 5, y + 6], fill=1)
    if more:
        i = LAMPS_PER_PAGE - 1
        x, y = (i % LAMP_COLS) * LAMP_CW, (i // LAMP_COLS) * LAMP_RH + 1
        text(d, x + 8, y, _t("more") + " " + more)
    return img


def dim_bar(label: str, pct: int | None, on: bool | None) -> Image.Image:
    """A lamp's brightness: the bar fills from the left; the far left is off."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    text(d, 2, 2, _t("off"))
    text(d, W - text_w(_t("bright")) - 2, 2, _t("bright"))
    title = fit(label, 90)
    text(d, (W - text_w(title)) // 2, 2, title)
    y0, y1 = 10, 21
    d.rectangle([BAR_X0, y0, BAR_X1, y1], outline=1)
    level = (pct or 100) if on else 0
    if level:
        d.rectangle([BAR_X0, y0, BAR_X0 + round((BAR_X1 - BAR_X0) * level / 100), y1], fill=1)
    for i in range(11):
        tx = BAR_X0 + round((BAR_X1 - BAR_X0) * i / 10)
        d.line([tx, y1 + 2, tx, y1 + (3 if i % 5 else 4)], fill=1)
    s = "?" if on is None else (f"{level}%" if on and pct else (_t("on") if on else _t("off")))
    text(d, (W - text_w(s)) // 2, 26, s)
    return img


# --------------------------------------------------------------------------- big digits

def big_text(img: Image.Image, x: int, y: int, s: str, fill: int = 1) -> int:
    """The 3x5 font at double size (6x10 per glyph). Returns the width."""
    w = text_w(s)
    small = Image.new("1", (w + 1, 5), 0)
    text(ImageDraw.Draw(small), 0, 0, s)
    big = small.resize((small.width * 2, 10), Image.NEAREST)
    img.paste(fill, (x, y), big)
    return w * 2


def big_w(s: str) -> int:
    return text_w(s) * 2


def fmt_temp(t: float | None, step: float = 0.5) -> str:
    if t is None:
        return "--°"
    return f"{t:.1f}°" if step < 1 else f"{round(t)}°"


# --------------------------------------------------------------------------- heating

MODE_KEYS = {"off": "off", "auto": "auto", "heat": "manual", "boost": "boost"}
HEAT_MODE_Y = 22  # taps below this pick a mode, above it change the temperature
HEAT_MINUS_X, HEAT_PLUS_X = 56, 112


def _flame(d, x, y, on):
    pts = [(x + 2, y), (x + 4, y + 3), (x + 4, y + 5), (x, y + 5), (x, y + 3)]
    d.polygon(pts, fill=1 if on else 0, outline=1)


def heat_hit(x: float, y: float, n_modes: int) -> tuple[str, int] | None:
    """("mode", index), ("minus", 0) or ("plus", 0)."""
    if y >= HEAT_MODE_Y and n_modes:
        return "mode", max(0, min(n_modes - 1, int(x * n_modes / W)))
    if x < HEAT_MINUS_X:
        return "minus", 0
    if x > HEAT_PLUS_X:
        return "plus", 0
    return None


def heat(label: str, mode: str | None, target: float | None, current: float | None,
         heating: bool, modes: list[str], step: float = 0.5, ask: str | None = None,
         frame: int = 0) -> Image.Image:
    """Target temperature with - / +, the current one, and a row of modes (ask blinks)."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    text(d, 2, 1, fit(label, 46))
    cur = _t("now") + " " + fmt_temp(current, 1)
    text(d, W - text_w(cur) - 2, 1, cur)
    if mode == "off":
        big_text(img, (W - big_w(_t("off"))) // 2, 8, _t("off"))
    else:
        t = fmt_temp(target, step)
        big_text(img, (W - big_w(t)) // 2, 8, t)
        for cx, plus in ((40, False), (128, True)):
            d.ellipse([cx - 6, 7, cx + 6, 19], outline=1)
            d.line([cx - 3, 13, cx + 3, 13], fill=1)
            if plus:
                d.line([cx, 10, cx, 16], fill=1)
        if heating:
            _flame(d, 140, 9, True)
    d.line([0, HEAT_MODE_Y - 1, W - 1, HEAT_MODE_Y - 1], fill=1)
    n = max(1, len(modes))
    for i, m in enumerate(modes):
        lab = _t(MODE_KEYS[m]) if m in MODE_KEYS else m.upper()
        cx = int((i + 0.5) * W / n)
        tx = cx - text_w(lab) // 2
        if ask == m:
            if frame % 2 == 0:
                d.rectangle([tx - 2, 24, tx + text_w(lab) + 1, 30], fill=1)
            text(d, tx, 25, lab, fill=0 if frame % 2 == 0 else 1)
        elif m == mode:
            d.rectangle([tx - 2, 24, tx + text_w(lab) + 1, 30], fill=1)
            text(d, tx, 25, lab, fill=0)
        else:
            text(d, tx, 25, lab)
    return img


# --------------------------------------------------------------------------- forecast

def _mini_weather(d, kind, x, y, frame=0):
    """Small weather icon, about 13x10, top-left x,y."""
    if kind == "sun":
        d.ellipse([x + 3, y + 2, x + 9, y + 8], outline=1)
        for a, b in (((x + 6, y), (x + 6, y)), ((x + 6, y + 10), (x + 6, y + 10)),
                     ((x + 1, y + 5), (x + 1, y + 5)), ((x + 11, y + 5), (x + 11, y + 5))):
            d.line([a, b], fill=1)
        return
    if kind == "clear":
        d.ellipse([x + 3, y + 1, x + 10, y + 8], outline=1)
        d.ellipse([x + 6, y - 1, x + 13, y + 6], fill=0)
        return
    d.arc([x, y + 2, x + 6, y + 8], 90, 270, fill=1)  # cloud
    d.arc([x + 3, y, x + 10, y + 7], 180, 360, fill=1)
    d.arc([x + 7, y + 2, x + 13, y + 8], 270, 90, fill=1)
    d.line([x + 3, y + 8, x + 10, y + 8], fill=1)
    if kind == "rain":
        for rx in (x + 3, x + 7, x + 11):
            d.line([rx, y + 10, rx - 1, y + 11], fill=1)
    elif kind == "snow":
        for rx in (x + 3, x + 7, x + 11):
            d.point((rx, y + 10 + (rx + frame) % 2), fill=1)


def forecast(days: list[dict], frame: int = 0) -> Image.Image:
    """Up to 5 days left to right: weekday, icon, high/low. days: {"day", "kind", "hi", "lo"}."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    if not days:
        msg = _t("no_forecast")
        text(d, (W - text_w(msg)) // 2, 13, msg)
        return img
    n = min(5, len(days))
    cw = W / n
    for i, day in enumerate(days[:n]):
        x0 = round(i * cw)
        cx = round((i + 0.5) * cw)
        if i:
            d.line([x0, 2, x0, H - 3], fill=1)
        lab = clean(day.get("day", ""))[:2]
        text(d, cx - text_w(lab) // 2, 1, lab)
        _mini_weather(d, day.get("kind", "clear"), cx - 7, 9, frame)
        hi, lo = day.get("hi"), day.get("lo")
        t = "/".join(str(round(v)) for v in (hi, lo) if v is not None) + "°"
        text(d, cx - text_w(t) // 2, 25, t)
    return img


# --------------------------------------------------------------------------- bins

BINS = ("rest", "gelb", "papier", "bio")


def bins(rows: dict[str, tuple[str, bool]], frame: int = 0) -> Image.Image:
    """The four bins side by side: name, bin, next pickup. rows: kind -> (when, due now);
    bins that go out now are shown inverted."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    cw = W / len(BINS)
    for i, kind in enumerate(BINS):
        letter, name = _t("letter_" + kind), _t("bin_" + kind)
        x0, cx = round(i * cw), round((i + 0.5) * cw)
        if i:
            d.line([x0, 2, x0, H - 3], fill=1)
        when, due = rows.get(kind, ("--", False))
        if due:
            d.rectangle([cx - text_w(name) // 2 - 2, 0, cx + text_w(name) // 2 + 1, 6], fill=1)
        text(d, cx - text_w(name) // 2, 1, name, fill=0 if due else 1)
        _bin(d, cx - 4, 10, letter)
        when = clean(when)
        text(d, cx - text_w(when) // 2, 25, when)
    return img


# --------------------------------------------------------------------------- house battery

def fmt_power(w: float) -> str:
    w = abs(w)
    return f"{w / 1000:.1f} KW" if w >= 1000 else f"{w:.0f} W"


def battery_page(soc: float | None, power: float | None, idle_w: float = 50, frame: int = 0) -> Image.Image:
    """The house battery: a big cell with its charge, the charge in %, and what flows.
    power: W, + = discharging (evcc)."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    # the cell, on its side: 28 x 14 with a terminal on the right
    x0, y0, x1, y1 = 4, 9, 32, 23
    d.rectangle([x0, y0, x1, y1], outline=1)
    d.rectangle([x1 + 1, y0 + 4, x1 + 2, y1 - 4], fill=1)
    if soc is not None and soc > 0:
        d.rectangle([x0 + 2, y0 + 2, x0 + 2 + round((x1 - x0 - 4) * min(100, soc) / 100), y1 - 2], fill=1)
    s = "--%" if soc is None else f"{round(soc)}%"
    big_text(img, 42, 11, s)
    flow = None if power is None else "discharging" if power > idle_w else "charging" if power < -idle_w else "idle"
    if flow:
        label = _t(flow)
        text(d, W - 4 - text_w(label), 6, label)
        if flow != "idle":
            p = fmt_power(power)
            big_text(img, W - 4 - big_w(p), 15, p)
            ax = W - 10 - text_w(label)  # an arrow: down into the battery, up out of it
            if flow == "charging":
                d.polygon([(ax, 10 + frame), (ax - 3, 7 + frame), (ax + 3, 7 + frame)], fill=1)
            else:
                d.polygon([(ax, 6 - frame), (ax - 3, 9 - frame), (ax + 3, 9 - frame)], fill=1)
    return img


# --------------------------------------------------------------------------- solar

SOLAR_HOURS = range(5, 22)  # the bars: one per hour of the day, 5:00 to 21:00
SOLAR_BAR_X0, SOLAR_BAR_W = 64, 6  # x of the first bar, px per hour (5 lit + a gap)
SOLAR_BAR_TOP, SOLAR_BAR_BASE = 3, 24


def solar_page(power: float | None, hours: list | None, today_kwh: float | None,
               now_hour: int, frame: int = 0) -> Image.Image:
    """What the roof makes: the power now (big), today's energy, and a bar per hour
    (mean W; the current hour blinks on top)."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    big_text(img, 4, 4, "--" if power is None else fmt_power(power))
    if today_kwh is not None:
        text(d, 4, 19, f"{_t('today')} {today_kwh:.1f} KWH")
    hours = list(hours or [])
    vals = {h: hours[h] for h in SOLAR_HOURS if h < len(hours) and hours[h] is not None}
    top = max([v for v in vals.values() if v > 0], default=0)
    d.line([SOLAR_BAR_X0 - 1, SOLAR_BAR_BASE + 1, W - 2, SOLAR_BAR_BASE + 1], fill=1)
    for i, h in enumerate(SOLAR_HOURS):
        x = SOLAR_BAR_X0 + i * SOLAR_BAR_W
        if h % 6 == 0:
            text(d, x + 2 - text_w(str(h)) // 2, 27, str(h))
        v = vals.get(h)
        if v is None or top <= 0:
            continue
        n = round((SOLAR_BAR_BASE - SOLAR_BAR_TOP) * max(0.0, v) / top)
        if h == now_hour and frame:
            n = max(0, n - 1)
        if n:
            d.rectangle([x, SOLAR_BAR_BASE - n + 1, x + SOLAR_BAR_W - 2, SOLAR_BAR_BASE], fill=1)
    return img


# --------------------------------------------------------------------------- music

def _note(d, x, y, filled=True):
    """A double music note, 8 wide and 9 high."""
    d.line([x + 2, y, x + 7, y], fill=1)
    d.line([x + 2, y + 1, x + 7, y + 1], fill=1)
    d.line([x + 2, y, x + 2, y + 7], fill=1)
    d.line([x + 7, y, x + 7, y + 6], fill=1)
    d.ellipse([x, y + 6, x + 2, y + 8], fill=1 if filled else 0, outline=1)
    d.ellipse([x + 5, y + 5, x + 7, y + 7], fill=1 if filled else 0, outline=1)


MEDIA_BUTTONS = ("volume_down", "previous", "play_pause", "next", "volume_up")
MEDIA_BUTTON_Y = 14  # taps below this hit a button


def media_hit(x: float, y: float) -> str | None:
    if y < MEDIA_BUTTON_Y:
        return None
    return MEDIA_BUTTONS[max(0, min(len(MEDIA_BUTTONS) - 1, int(x * len(MEDIA_BUTTONS) / W)))]


def _speaker(d, x, y):
    d.rectangle([x, y + 2, x + 1, y + 4], fill=1)
    d.polygon([(x + 2, y + 2), (x + 4, y), (x + 4, y + 6), (x + 2, y + 4)], fill=1)


def media(title: str, artist: str, playing: bool, volume: float | None, frame: int = 0) -> Image.Image:
    """Title, artist, volume bar, and five buttons: volume -, previous, play/pause, next, volume +."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    t = fit(title or "", W - 4)
    text(d, (W - text_w(t)) // 2, 1, t)
    a = fit(artist or "", W - 4)
    text(d, (W - text_w(a)) // 2, 8, a)
    if volume is not None:  # a thin bar across, filled to the volume
        d.line([2, 15, W - 3, 15], fill=1)
        d.rectangle([2, 14, 2 + round((W - 5) * max(0.0, min(1.0, volume))), 16], fill=1)
    cw = W / len(MEDIA_BUTTONS)
    for i, b in enumerate(MEDIA_BUTTONS):
        cx, cy = round((i + 0.5) * cw), 24
        if b in ("volume_down", "volume_up"):
            _speaker(d, cx - 6, cy - 3)
            d.line([cx + 1, cy, cx + 5, cy], fill=1)
            if b == "volume_up":
                d.line([cx + 3, cy - 2, cx + 3, cy + 2], fill=1)
        elif b == "previous":
            d.line([cx - 5, cy - 3, cx - 5, cy + 3], fill=1)
            d.polygon([(cx - 4, cy), (cx, cy - 3), (cx, cy + 3)], fill=1)
            d.polygon([(cx, cy), (cx + 4, cy - 3), (cx + 4, cy + 3)], fill=1)
        elif b == "next":
            d.polygon([(cx - 4, cy - 3), (cx - 4, cy + 3), (cx, cy)], fill=1)
            d.polygon([(cx, cy - 3), (cx, cy + 3), (cx + 4, cy)], fill=1)
            d.line([cx + 5, cy - 3, cx + 5, cy + 3], fill=1)
        elif playing:  # pause bars
            d.rectangle([cx - 3, cy - 4, cx - 1, cy + 4], fill=1)
            d.rectangle([cx + 1, cy - 4, cx + 3, cy + 4], fill=1)
        else:
            d.polygon([(cx - 3, cy - 5), (cx - 3, cy + 5), (cx + 4, cy)], fill=1)
    return img


# --------------------------------------------------------------------------- overlays (voice)

def overlay(what: str, value=None) -> Image.Image:
    """Assistant states and feedback bars, drawn over nothing (calm, centred)."""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, H // 2
    if what == "listening":
        d.rectangle([cx - 30, cy - 1, cx + 30, cy], fill=1)
    elif what == "thinking":
        for dx in (-12, 0, 12):
            d.ellipse([cx + dx - 2, cy - 2, cx + dx + 2, cy + 2], fill=1)
    elif what == "speaking":
        d.rectangle([cx - 50, cy - 1, cx + 50, cy], fill=1)
    elif what == "level":
        w = int(round((W - 41) * max(0.0, min(1.0, value or 0))))
        d.rectangle([20, cy - 3, W - 21, cy + 3], outline=1)
        if w > 0:
            d.rectangle([20, cy - 3, 20 + w, cy + 3], fill=1)
    elif what == "timer":
        text(d, cx - text_w(_t("timer")) // 2, cy - 2, _t("timer"))
    elif what == "text":
        return message(str(value))
    return img
