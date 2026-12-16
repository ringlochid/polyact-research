"""Figure 5: one session with dependencies (sftpgo, ten tasks in one message, GPT-6.1 Sol) under the three forms,
on one time axis. Bars are contexts at work, labelled with the questions they were given; the small boxes at the
right say which of the ten answers were judged correct (filled) and which were not (outlined)."""
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from style import AXIS, FORMS, GRID, INK, MUTED, SURFACE, TEXT_WIDTH, save, table

rows = table("timeline.csv")
solved = table("timeline_solved.csv")
for r in rows:
    r["start"], r["end"] = float(r["start"]) / 60, float(r["end"]) / 60  # minutes

BAR = 0.56  # bar height in lane units
# The user's correction is an annotation, not a series: its line and tag are in ink, and the bars that work on it
# (a star in timeline.csv) keep their form's colour and get an ink outline.


def pack(nodes):
    """Greedy lanes for bars that have no lane of their own (sub-contexts): first lane free at the bar's start."""
    lanes = []
    out = {}
    for r in sorted(nodes, key=lambda r: r["start"]):
        for i, end in enumerate(lanes):
            if r["start"] >= end + 0.15:
                lanes[i] = r["end"]
                out[r["lane"]] = i
                break
        else:
            lanes.append(r["end"])
            out[r["lane"]] = len(lanes) - 1
    return out, len(lanes)


# ---- lay out the lanes of the three blocks, top to bottom
blocks = []  # (form, title, [(lane label, y)], lane -> y)
y = 0.0
layout = {}
for form, title in (("P", "PolyAct"), ("S+sub", "Single agent + subagent tool"), ("S", "Single agent")):
    mine = [r for r in rows if r["form"] == form]
    top = y
    y -= 1.0  # the block's title line
    labels = []
    where = {}
    if form == "P":
        where["scheduler"] = y
        labels.append(("scheduler", y))
        y -= 1.0
        for lane in sorted({r["lane"] for r in mine if r["kind"] == "node"}):
            where[lane] = y
            labels.append((f"thread {lane}", y))
            y -= 1.0
    elif form == "S+sub":
        where["main"] = y
        labels.append(("main context", y))
        y -= 1.0
        slots, n = pack([r for r in mine if r["kind"] == "node" and r["lane"] != "main"])
        for lane, slot in slots.items():
            where[lane] = y - slot
        labels.append(("sub-contexts", y - (n - 1) / 2))
        y -= n
    else:
        where["main"] = y
        labels.append(("its one context", y))
        y -= 1.0
    blocks.append((form, title, labels, top))
    layout[form] = where
    y -= 0.55

fig, ax = plt.subplots(figsize=(TEXT_WIDTH, 3.3))
fig.subplots_adjust(left=0.165, right=0.985, top=0.99, bottom=0.105)
xmax = 32
bottom = y + 0.15
ax.set_xlim(0, xmax)
ax.set_ylim(bottom, 1.25)

for x in range(5, xmax, 5):
    ax.plot([x, x], [bottom, -0.5], color=GRID, lw=0.5, zorder=0)
HEAD = 0.85
change = 200 / 60
# The correction is drawn over the bars: a dashed line down the three blocks, with its tag sitting on top of it.
ax.plot([change, change], [bottom, HEAD], color=INK, lw=0.8, linestyle=(0, (3, 2)), zorder=3)
ax.text(change, HEAD, "user message to correct q6", ha="center", va="center", fontsize=6.5, color=SURFACE, zorder=7,
        bbox={"facecolor": INK, "edgecolor": "none", "boxstyle": "round,pad=0.3"})
ax.add_patch(Rectangle((9.2, HEAD - 0.22), 0.9, 0.44, facecolor=AXIS, edgecolor=INK, lw=1.1, clip_on=False))
ax.text(10.4, HEAD, "work on the correction", ha="left", va="center", fontsize=6.5, color=MUTED)
ax.plot([17.7], [HEAD + 0.05], marker="v", ms=3.6, color=INK, mec="none", clip_on=False)
ax.text(18.1, HEAD, "compaction", ha="left", va="center", fontsize=6.5, color=MUTED)
ax.add_patch(Rectangle((22.6, HEAD - 0.25), 0.3, 0.5, facecolor=INK, edgecolor="none", clip_on=False))
ax.text(23.2, HEAD, "scheduler awake", ha="left", va="center", fontsize=6.5, color=MUTED)

for form, title, labels, top in blocks:
    color = FORMS[form]["color"]
    where = layout[form]
    mine = [r for r in rows if r["form"] == form]
    done = max(r["end"] for r in mine)
    right = sum(int(s["solved"]) for s in solved if s["form"] == form)
    ax.text(-0.19, top, title, transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=8, fontweight="bold", color=INK,
            bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1.5}, zorder=6)
    for text, yy in labels:
        ax.text(-0.015, yy, text, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=7, color=MUTED)
    # outcome boxes: one per question, filled when the answer was judged correct
    x0 = xmax - 10 * 0.78
    ax.text(x0 - 0.3, top, f"{right} of 10 correct, {done:.0f} min", ha="right", va="center", fontsize=7.5, color=INK)
    for i in range(10):
        ok = any(s["form"] == form and s["question"] == f"q{i + 1}" and s["solved"] == "1" for s in solved)
        ax.add_patch(Rectangle((x0 + i * 0.78, top - 0.3), 0.68, 0.6, facecolor=color if ok else SURFACE, edgecolor=color, lw=0.8, zorder=3))
        ax.text(x0 + i * 0.78 + 0.34, top, str(i + 1), ha="center", va="center", fontsize=5.8, color=SURFACE if ok else INK, zorder=4)
    for r in mine:
        yy = where[r["lane"]]
        if r["kind"] == "wake":
            ax.add_patch(Rectangle((r["start"], yy - BAR / 2), max(r["end"] - r["start"], 0.12), BAR, facecolor=INK, edgecolor="none", zorder=3))
        elif r["kind"] == "node":
            thin = form != "P" and r["lane"] == "main"
            h = BAR * (0.5 if thin and form == "S+sub" else 1.0)
            corrects = r["label"].endswith("*")
            label = r["label"].rstrip("*")
            ax.add_patch(FancyBboxPatch((r["start"], yy - h / 2), r["end"] - r["start"], h, boxstyle="round,pad=0,rounding_size=0.12",
                                        facecolor=color, edgecolor=INK if corrects else SURFACE, lw=1.1 if corrects else 0.8,
                                        zorder=2.5 if corrects else 2, mutation_aspect=0.6))
            if label:
                need = 0.33 * len(label) + 0.35  # minutes of axis a 6.5 pt label takes at this width
                if r["end"] - r["start"] >= need:
                    ax.text(r["start"] + 0.2, yy, label, ha="left", va="center", fontsize=6.5, color=SURFACE, zorder=4)
                elif not any(o is not r and o["kind"] == "node" and where[o["lane"]] == yy and r["end"] <= o["start"] < r["end"] + need for o in mine):
                    ax.text(r["end"] + 0.15, yy, label, ha="left", va="center", fontsize=6.5, color=INK, zorder=4)
        elif r["kind"] == "reduction" and form == "P":
            # A thread of PolyAct is not compacted: its context goes down a tier (tool outputs become placeholders).
            ax.plot([r["start"]], [yy + BAR / 2 + 0.13], marker="v", ms=3.6, mfc=SURFACE, mec=INK, mew=0.7, zorder=5, clip_on=False)
            ax.text(r["start"] + 0.3, yy + BAR / 2 + 0.16, "tiered reduction", ha="left", va="center", fontsize=6, color=MUTED, zorder=5)
        elif r["kind"] == "reduction":
            ax.plot([r["start"]], [yy + BAR / 2 + 0.13], marker="v", ms=3.6, color=INK, mec="none", zorder=5, clip_on=False)
        elif r["kind"] == "answer":
            ax.plot([r["start"], r["start"]], [yy - BAR / 2 - 0.05, yy - BAR / 2 - 0.32], color=INK, lw=0.7, zorder=5)

# what the single agent's ticks are, said once beside them
s_y = layout["S"]["main"]
answers = [r["start"] for r in rows if r["form"] == "S" and r["kind"] == "answer"]
ax.text((min(answers) + max(answers)) / 2, s_y - BAR / 2 - 0.62, "its ten answers, written here", ha="center", va="center", fontsize=6.5, color=MUTED,
        bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1.0}, zorder=6)

ax.set_yticks([])
ax.set_xticks(range(0, xmax + 1, 5))
ax.set_xlabel("Minutes since the session's first message")
ax.spines["left"].set_visible(False)
ax.spines["bottom"].set_color(AXIS)

save(fig, "fig5_timeline")
