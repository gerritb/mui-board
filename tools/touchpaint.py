#!/usr/bin/env python3
"""Touch test: draw on the wood with a finger, lit dots follow. Usage: touchpaint.py [seconds]"""
import sys
import threading
import time

sys.path.insert(0, "/opt/muiboard")
from PIL import Image, ImageDraw  # noqa: E402

from muiboard.display import HEIGHT, WIDTH, Display  # noqa: E402
from muiboard.touch import touches  # noqa: E402

duration = float(sys.argv[1]) if len(sys.argv) > 1 else 60
disp = Display()
canvas = Image.new("1", (WIDTH, HEIGHT), 0)
draw = ImageDraw.Draw(canvas)
draw.rectangle([0, 0, WIDTH - 1, HEIGHT - 1], outline=1)
disp.show(canvas)
disp.on(fade=1)
dirty = threading.Event()


def reader():
    for t in touches():
        if t.kind != "up":
            draw.ellipse([t.x - 1, t.y - 1, t.x + 1, t.y + 1], fill=1)
            dirty.set()


threading.Thread(target=reader, daemon=True).start()
end = time.time() + duration
while time.time() < end:
    if dirty.wait(0.1):
        dirty.clear()
        disp.show(canvas)
disp.off(fade=2)
