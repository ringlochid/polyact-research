"""Shared look of the paper's figures: sizes for a 5.5 in text width, one sans face, three series colours.

The three series colours are the blue, vermillion and bluish green of the Okabe-Ito palette (Wong, Nature Methods
2011), the one most journals recommend. As a set they pass every check of the palette validator on a white surface,
over all pairs: colour-vision deficiency 11.0, normal vision 18.7, each at least 3:1 against white. Every series
still has its own marker and a direct label or legend entry. No fourth hue is used anywhere: annotations are in ink."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
DATA = HERE / "data"
TEXT_WIDTH = 5.5  # inches, NeurIPS-style single column

INK = "#191919"
MUTED = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"

# Colour and marker follow the form everywhere, never its rank in a chart.
FORMS = {
    "P": {"name": "PolyAct", "color": "#0072b2", "marker": "o"},
    "S": {"name": "Single agent", "color": "#d55e00", "marker": "s"},
    "S+sub": {"name": "Single agent + subagent tool", "color": "#009e73", "marker": "^"},
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5,
    "text.color": INK,
    "axes.labelcolor": MUTED,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.edgecolor": AXIS,
    "axes.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": False,
    "grid.color": GRID,
    "grid.linewidth": 0.5,
    "grid.linestyle": "-",
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "xtick.major.pad": 3,
    "ytick.major.pad": 3,
    "lines.linewidth": 1.5,
    "lines.markersize": 5.5,
    "lines.markeredgecolor": SURFACE,
    "lines.markeredgewidth": 1.0,
    "legend.frameon": False,
    "pdf.fonttype": 42,  # embed TrueType, no Type 3 fonts
    "ps.fonttype": 42,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.02,
    "figure.dpi": 150,
})


def table(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def save(fig, name: str) -> None:
    fig.savefig(HERE / f"{name}.pdf")
    fig.savefig(HERE / f"{name}.png", dpi=300)
    plt.close(fig)
    print(f"wrote {name}.pdf and {name}.png")
