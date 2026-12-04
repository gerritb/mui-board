#!/usr/bin/env python3
# run with the project venv: .venv/bin/python scripts/render_icon.py
"""The integration's icon: a pixel house as LED dots (custom_components/mui_board/brand/)."""
import os

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "custom_components", "mui_board", "brand")

HOUSE = """
..........##...
..........##...
.......#..##...
......#.#.##...
.....#...###...
....#.....#....
...#.......#...
..#.........#..
.#...........#.
..#.........#..
..#.##......#..
..#.##..#...#..
..#....#.#..#..
..#....#.#..#..
..#....#.#..#..
###############
"""
LED, OFF, TILE = (255, 214, 160, 255), (58, 46, 36, 255), (28, 22, 18, 255)


def icon(size: int) -> Image.Image:
    rows = [r for r in HOUSE.strip("\n").splitlines()]
    n = max(len(rows), max(len(r) for r in rows))
    ox = (n - max(len(r) for r in rows)) / 2  # centred across
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=size // 6, fill=TILE)
    pad = size // 8
    cell = (size - 2 * pad) / n
    dot = cell * 0.78
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            x0, y0 = pad + (x + ox) * cell + (cell - dot) / 2, pad + y * cell + (cell - dot) / 2
            d.ellipse([x0, y0, x0 + dot, y0 + dot], fill=LED if ch == "#" else OFF)
    return img


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    icon(256).save(os.path.join(OUT, "icon.png"))
    icon(512).save(os.path.join(OUT, "icon@2x.png"))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
