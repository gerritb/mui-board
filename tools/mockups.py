#!/usr/bin/env python3
"""Design mockups for the panel UI (house -> floor -> room), 168x32 1-bit like the real display.

On the Mac:   .venv/bin/python tools/mockups.py out/      -> scaled PNG previews
On the Board: sudo python3 tools/mockups.py --show       -> cycles them on the wood
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw  # noqa: E402

from muiboard import scene  # noqa: E402

SCREENS = [
    ("0a-house-sunny-day", scene.house("sun", clock="12:05", temp="14°")),
    ("0b-house-rain-evening", scene.house("rain", lit={"eg", "wing", "sauna"}, clock="18:42", temp="5°")),
    ("0c-house-night", scene.house("clear", night=True, lit={"og"}, frame=1, clock="23:10", temp="2°")),
    ("1a-floor-og", scene.floor([("SCHLAF", "bed", False), ("HOBBY", "heart", True), ("GAST", "bed", False),
                                 ("BAD", "tub", None), ("FLUR", "stairs", True)], kind="roof")),
    ("1b-floor-eg", scene.floor([("WOHNEN", "sofa", True), ("KÜCHE", "pot", True), ("ESSEN", "table", False),
                                 ("FLUR", "door", False), ("BAD", "tub", None), ("TREPPE", "stairs", False)], sel=1)),
    ("1d-garden", scene.floor([("GARTEN", "tree", True), ("SAUNA", "steam", True), ("SCHUPPEN", "shed", False)],
                              kind="outdoor")),
    ("2a-room-kueche", scene.room("KÜCHE", "pot", True, 40, 21.4, "rain")),
    ("2c-room-schlaf", scene.room("SCHLAFZIMMER", "bed", False, 100, 18.0, "sun")),
]
W, H = scene.W, scene.H


def preview(img, scale=6):
    """Scaled-up look-alike of the wood: warm dots on dark brown."""
    on, off = (255, 214, 150), (40, 28, 20)
    big = Image.new("RGB", (W * scale, H * scale), off)
    d = ImageDraw.Draw(big)
    for y in range(H):
        for x in range(W):
            if img.getpixel((x, y)):
                d.ellipse([x * scale + 1, y * scale + 1, x * scale + scale - 2, y * scale + scale - 2], fill=on)
    return big


if __name__ == "__main__":
    if "--show" in sys.argv:
        import time

        from muiboard.display import Display

        disp = Display()
        disp.on(brightness=60)
        for _ in range(2):
            for name, img in SCREENS:
                print(name, flush=True)
                disp.show(img)
                time.sleep(4)
        disp.off()
    else:
        out = sys.argv[1] if len(sys.argv) > 1 else "out"
        os.makedirs(out, exist_ok=True)
        sheet = Image.new("RGB", (W * 6, (H * 6 + 12) * len(SCREENS)), (20, 14, 10))
        for i, (name, img) in enumerate(SCREENS):
            p = preview(img)
            p.save(os.path.join(out, f"{name}.png"))
            sheet.paste(p, (0, i * (H * 6 + 12)))
        sheet.save(os.path.join(out, "all.png"))
        print("wrote", out)
