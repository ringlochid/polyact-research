"""Figure 3: PolyAct minus the single agent in every cell of the main comparison, with 95% intervals.

One series (the paired difference), so one colour and no legend. The column on the right gives each estimate and
its interval in points, which is the table view of the same rows."""
import matplotlib.pyplot as plt
from matplotlib import transforms
from style import AXIS, FORMS, GRID, INK, MUTED, TEXT_WIDTH, save, table

rows = table("main_diffs.csv")
color = FORMS["P"]["color"]

# Lay the rows out top to bottom with a header line above each group.
layout = []  # (y, kind, payload)
y = 0.0
group = None
for r in rows:
    if r["group"] != group:
        group = r["group"]
        y -= 0.45 if layout else 0.0
        layout.append((y, "header", group))
        y -= 1.0
    layout.append((y, "row", r))
    y -= 1.0

def num(v: float) -> str:
    """Signed, one decimal, with a true minus; zero has no sign."""
    if abs(v) < 0.05:
        return "0.0"
    return f"{v:+.1f}".replace("-", "−")


fig, ax = plt.subplots(figsize=(0.88 * TEXT_WIDTH, 2.15))
LEFT, RIGHT = 0.46, 0.74
fig.subplots_adjust(left=LEFT, right=RIGHT, top=0.93, bottom=0.12)
bottom = y + 0.4
col = transforms.blended_transform_factory(fig.transFigure, ax.transData)  # x in figure fractions, y in rows

for x in (-20, 20, 40, 60):
    ax.plot([x, x], [bottom, 0.4], color=GRID, lw=0.5, zorder=0)
ax.plot([0, 0], [bottom, 0.4], color=AXIS, lw=0.9, zorder=1)

for yy, kind, payload in layout:
    if kind == "header":
        ax.text(0.0, yy, payload, transform=col, ha="left", va="center", fontsize=8, fontweight="bold", color=INK)
        continue
    r = payload
    d, lo, hi = (100 * float(r[k]) for k in ("diff", "lo", "hi"))
    pooled = "pooled" in r["cell"]
    ax.plot([lo, hi], [yy, yy], color=color, lw=1.5, solid_capstyle="round", zorder=2)
    ax.plot([d], [yy], marker="D" if pooled else "o", ms=6 if pooled else 5.5, color=color, mec="white", mew=1.0, zorder=3)
    ax.text(0.015, yy, r["cell"], transform=col, ha="left", va="center", fontsize=8, color=INK)
    ax.text(LEFT - 0.012, yy, f"{r['tasks']} tasks", transform=col, ha="right", va="center", fontsize=7, color=MUTED)
    ax.text(RIGHT + 0.075, yy, num(d), transform=col, ha="right", va="center", fontsize=8, color=INK)
    ax.text(RIGHT + 0.095, yy, f"[{num(lo)}, {num(hi)}]", transform=col, ha="left", va="center", fontsize=8, color=MUTED)

ax.text(RIGHT + 0.075, 0.75, "Difference", transform=col, ha="right", va="center", fontsize=7.5, color=MUTED)
ax.text(RIGHT + 0.095, 0.75, "95% interval", transform=col, ha="left", va="center", fontsize=7.5, color=MUTED)

ax.set_xlim(-25, 68)
ax.set_ylim(bottom, 0.9)
ax.set_yticks([])
ax.set_xticks([-20, 0, 20, 40, 60])
ax.set_xticklabels(["−20", "0", "+20", "+40", "+60"])
ax.set_xlabel("PolyAct minus single agent,\ntasks solved (percentage points)")
ax.spines["left"].set_visible(False)
ax.spines["bottom"].set_color(AXIS)

save(fig, "fig3_main_diffs")
