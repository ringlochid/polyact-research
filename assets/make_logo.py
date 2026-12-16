"""Draw the PolyAct wordmark as SVG, with the letters as outlines so that it renders the same everywhere.

The mark is the structure in small: three thread contexts above the shared log. Colours are the blue the figures
use for PolyAct and two tints of it. Writes polyact-wordmark-light.svg and polyact-wordmark-dark.svg beside this file,
and polyact-mark.svg (the mark alone).

    python assets/make_logo.py
"""

from pathlib import Path

from matplotlib.font_manager import FontProperties
from matplotlib.path import Path as MplPath
from matplotlib.textpath import TextPath, TextToPath

HERE = Path(__file__).parent
FONT = FontProperties(family="DejaVu Sans", weight="bold")
SIZE = 72  # font size of the letters, in SVG units
BLUE = "#0072B2"
THEMES = {
    "light": {"poly": BLUE, "act": "#1F2328", "tints": ("#0072B2", "#4C9DCB", "#99C7E0"), "log": BLUE},
    "dark": {"poly": "#58A6DC", "act": "#F0F3F6", "tints": ("#58A6DC", "#3D86BD", "#2A6898"), "log": "#58A6DC"},
}


def outline(text: str, x: float, baseline: float) -> str:
    """The SVG path of `text` set at (x, baseline); SVG's y axis points down, the font's up."""
    path = TextPath((0, 0), text, size=SIZE, prop=FONT)
    parts = []
    points = iter(zip(path.vertices, path.codes))
    for (px, py), code in points:
        here = f"{x + px:.2f} {baseline - py:.2f}"
        if code == MplPath.MOVETO:
            parts.append(f"M{here}")
        elif code == MplPath.LINETO:
            parts.append(f"L{here}")
        elif code == MplPath.CURVE3:
            (qx, qy), _ = next(points)
            parts.append(f"Q{here} {x + qx:.2f} {baseline - qy:.2f}")
        elif code == MplPath.CURVE4:
            (ax, ay), _ = next(points)
            (bx, by), _ = next(points)
            parts.append(f"C{here} {x + ax:.2f} {baseline - ay:.2f} {x + bx:.2f} {baseline - by:.2f}")
        elif code == MplPath.CLOSEPOLY:
            parts.append("Z")
    return "".join(parts)


def advance(text: str) -> float:
    width, _, _ = TextToPath().get_text_width_height_descent(text, FONT, ismath=False)
    return width * SIZE / FONT.get_size_in_points()


def mark(theme: dict, x: float, top: float, side: float) -> str:
    """Three contexts above one log, in a square of `side` at (x, top)."""
    gap = side * 0.09
    block = (side - 2 * gap) / 3
    log_height = side * 0.2
    heights = (side * 0.62, side * 0.46, side * 0.3)  # the contexts differ in how much they hold
    radius = side * 0.055
    shapes = []
    floor = top + side - log_height - gap
    for index, (height, tint) in enumerate(zip(heights, theme["tints"])):
        shapes.append(
            f'<rect x="{x + index * (block + gap):.2f}" y="{floor - height:.2f}" width="{block:.2f}" '
            f'height="{height:.2f}" rx="{radius:.2f}" fill="{tint}"/>'
        )
    shapes.append(
        f'<rect x="{x:.2f}" y="{top + side - log_height:.2f}" width="{side:.2f}" height="{log_height:.2f}" '
        f'rx="{radius:.2f}" fill="{theme["log"]}"/>'
    )
    return "".join(shapes)


def wordmark(theme: dict) -> str:
    pad = 8
    cap = TextPath((0, 0), "P", size=SIZE, prop=FONT).get_extents().height
    descent = -TextPath((0, 0), "y", size=SIZE, prop=FONT).get_extents().y0
    side = cap * 1.18
    baseline = pad + side
    text_x = pad + side + side * 0.34
    width = text_x + advance("PolyAct") + pad
    height = baseline + descent + pad
    body = (
        mark(theme, pad, pad, side)
        + f'<path d="{outline("Poly", text_x, baseline)}" fill="{theme["poly"]}"/>'
        + f'<path d="{outline("Act", text_x + advance("Poly"), baseline)}" fill="{theme["act"]}"/>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.1f} {height:.1f}" width="{width:.0f}" '
        f'height="{height:.0f}" role="img" aria-label="PolyAct"><title>PolyAct</title>{body}</svg>\n'
    )


def main() -> None:
    for name, theme in THEMES.items():
        (HERE / f"polyact-wordmark-{name}.svg").write_text(wordmark(theme), encoding="utf8", newline="\n")
    side = 64
    alone = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side + 16} {side + 16}" width="{side + 16}" '
        f'height="{side + 16}" role="img" aria-label="PolyAct"><title>PolyAct</title>'
        f"{mark(THEMES['light'], 8, 8, side)}</svg>\n"
    )
    (HERE / "polyact-mark.svg").write_text(alone, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
