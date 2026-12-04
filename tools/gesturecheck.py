#!/usr/bin/env python3
"""Guided gesture check: the wood says what to do, you do it, it shows OK or what it saw.

Run on the Board: sudo python3 tools/gesturecheck.py
Each step waits up to 15 s and allows 2 tries; a summary is printed at the end.
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from muiboard.display import Display, text_image  # noqa: E402
from muiboard.gestures import Gesture, describe, gestures  # noqa: E402

# (prompt on the wood, kind, count, fingers, direction)
STEPS = [
    ("tap", "tap", 1, 1, None),
    ("double tap", "tap", 2, 1, None),
    ("triple tap", "tap", 3, 1, None),
    ("hold 1 finger", "long_press", 1, 1, None),
    ("swipe >>", "swipe", 1, 1, "right"),
    ("<< swipe", "swipe", 1, 1, "left"),
    ("swipe up ^", "swipe", 1, 1, "up"),
    ("swipe down v", "swipe", 1, 1, "down"),
    ("2 finger tap", "tap", 1, 2, None),
    ("2 finger hold", "long_press", 1, 2, None),
    ("2f swipe >>", "swipe", 1, 2, "right"),
    ("2f << swipe", "swipe", 1, 2, "left"),
    ("3 finger tap", "tap", 1, 3, None),
    ("3f swipe >>", "swipe", 1, 3, "right"),
    ("3f << swipe", "swipe", 1, 3, "left"),
]
TRIES, TIMEOUT_S = 2, 15.0


def short(g: Gesture) -> str:
    f = f"{g.fingers}f " if g.fingers > 1 else ""
    if g.kind == "tap":
        return f + {1: "tap", 2: "tap x2", 3: "tap x3"}[g.count]
    if g.kind == "long_press":
        return f + "hold"
    return f + {"left": "<<", "right": ">>", "up": "up", "down": "down"}[g.direction]


def matches(g: Gesture, step) -> bool:
    _, kind, count, fingers, direction = step
    return g.kind == kind and g.count == count and g.fingers == fingers and g.direction == direction


def main():
    disp = Display()
    disp.on(brightness=60)
    stream = gestures()
    results = []

    def next_gesture(since, deadline):
        # Gestures carry the time they began, so touches made while OK / "got ..." was
        # showing (read only now) are skipped instead of counting for this prompt.
        # The generator only yields on gestures; a long wait just means no touch yet.
        for g in stream:
            if g.kind != "drag" and g.at >= since:
                return g
            if time.time() > deadline:
                return None
        return None

    try:
        disp.show(text_image("gesture check", 16))
        time.sleep(2)
        for i, step in enumerate(STEPS, 1):
            prompt = step[0]
            ok, seen = False, []
            for attempt in range(TRIES):
                disp.show(text_image(prompt, 18))
                print(f"[{i}/{len(STEPS)}] {prompt}" + (" (again)" if attempt else ""), flush=True)
                shown = time.time()
                g = next_gesture(shown, shown + TIMEOUT_S)
                if g is None:
                    seen.append("nothing")
                    break
                seen.append(describe(g))
                if matches(g, step):
                    ok = True
                    disp.show(text_image("OK", 22))
                    time.sleep(0.8)
                    break
                disp.show(text_image(f"got {short(g)}", 16))
                time.sleep(1.5)
            results.append((prompt, ok, seen))
            print(f"    {'OK ' if ok else 'MISS'}  seen: {', '.join(seen)}", flush=True)
            time.sleep(0.6)  # let a trailing tap window pass before the next prompt
        passed = sum(ok for _, ok, _ in results)
        disp.show(text_image(f"{passed}/{len(results)} OK", 20))
        print(f"\n{passed}/{len(results)} gestures recognized", flush=True)
        for prompt, ok, seen in results:
            if not ok:
                print(f"  MISS  {prompt:<14} seen: {', '.join(seen)}")
        time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        disp.off()


if __name__ == "__main__":
    main()
