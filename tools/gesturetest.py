#!/usr/bin/env python3
"""Live gesture test: prints every gesture and shows it on the wood.

Run on the Board: sudo python3 tools/gesturetest.py [seconds]   (default 120)
A drag draws a line that follows the finger; taps, long presses and swipes show as text.
"""
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw  # noqa: E402

from muiboard.display import HEIGHT, WIDTH, Display, text_image  # noqa: E402
from muiboard.gestures import describe, gestures  # noqa: E402

SHORT = {"tap": "tap", "long_press": "long", "swipe": "swipe"}


def label(g):
    if g.kind == "swipe":
        return {"left": "<< swipe", "right": "swipe >>", "up": "swipe ^", "down": "swipe v"}[g.direction]
    if g.kind == "tap":
        text = {1: "tap", 2: "tap x2", 3: "tap x3"}[g.count]
    else:
        text = "long press"
    return (f"{g.fingers}f " if g.fingers > 1 else "") + text


def line_at(x):
    img = Image.new("1", (WIDTH, HEIGHT), 0)
    d = ImageDraw.Draw(img)
    x = max(0, min(WIDTH - 1, round(x)))
    d.rectangle([x - 1, 0, x + 1, HEIGHT - 1], fill=1)
    return img


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 120
    disp = Display()
    disp.on(brightness=60)
    disp.show(text_image("touch me", 18))
    frames: queue.Queue = queue.Queue(maxsize=1)  # only the newest frame matters

    def painter():
        while True:
            img = frames.get()
            if img is None:
                return
            disp.show(img)

    threading.Thread(target=painter, daemon=True).start()

    def put(img):
        try:
            frames.get_nowait()
        except queue.Empty:
            pass
        frames.put(img)

    end = time.monotonic() + seconds
    print(f"touch the wood for {seconds:.0f} s (Ctrl-C to stop)", flush=True)
    try:
        for g in gestures():
            if g.kind == "drag":
                if g.phase != "end":
                    put(line_at(g.x2))
                if g.phase == "move":
                    continue
            print(f"{time.strftime('%H:%M:%S')}  {describe(g)}", flush=True)
            if g.kind != "drag":
                put(text_image(label(g), 18))
            if time.monotonic() > end:
                break
    except KeyboardInterrupt:
        pass
    finally:
        frames.put(None)
        time.sleep(0.2)
        disp.off()


if __name__ == "__main__":
    main()
