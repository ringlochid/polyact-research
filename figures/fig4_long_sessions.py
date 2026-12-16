"""Figure 4: what a single context loses as the work outgrows it, in six panels on one legend.

Top row, tasks solved: (a) and (b) against the number of tasks in a session (GPT-6 Luna, SWE-bench Pro, the same 240
tasks; N = 1 is the same tasks run singly), (c) the same QnA sessions under a 60k and a 272k window (GPT-6.1 Sol, 66
tasks in one message). Bottom row, three instructions given once in a session's first message and whether each answer
still follows them (GPT-6.1 Sol, QnA, tasks one by one, 67 answers in 7 sessions), for the answers written in the
first and in the second half of a session; the counts are the single agent's. The panels are on different
benchmarks, so each says which; heights compare within a panel only.
The form with a subagent tool was run for (a) and (b) only."""
import matplotlib.pyplot as plt
from style import FORMS, INK, MUTED, TEXT_WIDTH, save, table

fig, axes = plt.subplots(2, 3, figsize=(TEXT_WIDTH, 2.8))
fig.subplots_adjust(left=0.085, right=0.985, top=0.83, bottom=0.115, wspace=0.12, hspace=0.78)


def head(ax, letter, title, where):
    ax.text(0, 1.20, f"({letter}) {title}", transform=ax.transAxes, ha="left", va="bottom", fontsize=7.5, color=INK)
    ax.text(0, 1.06, where, transform=ax.transAxes, ha="left", va="bottom", fontsize=6.5, color=MUTED)


def frame(ax, first, top):
    ax.set_axisbelow(True)
    ax.yaxis.grid(True)
    ax.set_ylim(0, top)
    ax.set_yticks([0, 25, 50, 75, 100])
    if not first:
        ax.spines["left"].set_visible(False)
        ax.tick_params(labelleft=False)


# ---- (a), (b): tasks solved against the number of tasks in a session
rows = table("pro_by_n.csv")
single = {r["form"]: 100 * float(r["solved"]) for r in rows if r["delivery"] == "single"}
for ax, letter, delivery, title, ns in ((axes[0][0], "a", "one message", "Tasks together", [1, 5, 10]),
                                        (axes[0][1], "b", "one by one", "Tasks one by one", [1, 20, 40])):
    frame(ax, letter == "a", 100)
    for form, spec in FORMS.items():
        xs, ys = [], []
        for i, n in enumerate(ns):
            if n == 1:
                if form in single:
                    xs.append(i)
                    ys.append(single[form])
                continue
            hit = [r for r in rows if r["form"] == form and r["delivery"] == delivery and int(r["n"]) == n]
            if hit:
                xs.append(i)
                ys.append(100 * float(hit[0]["solved"]))
        ax.plot(xs, ys, color=spec["color"], marker=spec["marker"], label=spec["name"], clip_on=False, zorder=3)
    ax.set_xticks(range(len(ns)))
    ax.set_xticklabels([str(n) for n in ns])
    ax.set_xlim(-0.3, len(ns) - 0.7)
    ax.set_xlabel("Tasks in the session")
    head(ax, letter, title, "SWE-bench Pro, Luna")
axes[0][0].set_ylabel("Tasks solved (%)")
for form in FORMS:  # the values the text speaks of: the last point of each line in (a)
    hit = [r for r in rows if r["form"] == form and r["delivery"] == "one message" and int(r["n"]) == 10]
    yv = 100 * float(hit[0]["solved"])
    axes[0][0].text(2.0, yv + {"P": 8, "S": -11, "S+sub": 9}[form], f"{int(yv + 0.5)}", ha="center", va="center", fontsize=7, color=INK)

# ---- (c): the same sessions under two windows
ax = axes[0][2]
frame(ax, False, 100)
rows = table("window.csv")
for form in ("P", "S"):
    spec = FORMS[form]
    ys = [100 * float(next(r["solved"] for r in rows if r["form"] == form and r["window"] == w)) for w in ("60k", "272k")]
    ax.plot([0, 1], ys, color=spec["color"], marker=spec["marker"], clip_on=False, zorder=3)
    for x, yv in zip((0, 1), ys):
        ax.text(x, yv + (9 if form == "P" else -9), f"{int(yv + 0.5)}", ha="center", va="center", fontsize=7, color=INK)
ax.set_xticks([0, 1])
ax.set_xticklabels(["60k", "272k"])
ax.set_xlim(-0.4, 1.4)
ax.set_xlabel("Context window")
head(ax, "c", "A larger window", "QnA, Sol, tasks together")

# ---- (d), (e), (f): the three opening instructions, answer by answer
rows = [r for r in table("constraints.csv") if r["delivery"] == "one by one"]


def half(r):  # an answer's half of its session by its order; the middle answer of an odd session is in the first
    return 0 if 2 * int(r["position"]) <= int(r["session_tasks"]) + 1 else 1


for ax, letter, key, title in ((axes[1][0], "d", "summary", "Start with “Summary:”"),
                               (axes[1][1], "e", "files", "End with “Files:”"),
                               (axes[1][2], "f", "headings", "No markdown headings")):
    frame(ax, letter == "d", 105)
    for form in ("P", "S"):
        spec = FORMS[form]
        ys, counts = [], []
        for h in (0, 1):
            hit = [r for r in rows if r["form"] == form and half(r) == h]
            kept = sum(int(r[key]) for r in hit)
            ys.append(100 * kept / len(hit))
            counts.append((kept, len(hit)))
        ax.plot([0, 1], ys, color=spec["color"], marker=spec["marker"], clip_on=False, zorder=3)
        if form == "S":  # the single agent's counts, beside its points and clear of its line
            for x, yv, (kept, total), side in zip((0, 1), ys, counts, ("right", "left")):
                ax.text(x + (-0.11 if side == "right" else 0.11), yv, f"{kept} of {total}", ha=side, va="center", fontsize=7, color=INK)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["First half", "Second half"])
    ax.set_xlim(-0.75, 1.75)
    head(ax, letter, title, "QnA, Sol, tasks one by one")
axes[1][0].set_ylabel("Answers following\nthe instruction (%)", fontsize=7.5)
axes[1][1].set_xlabel("Half of the session in which the answer was written")

handles, labels = axes[0][0].get_legend_handles_labels()
fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.075, 1.0), ncol=3, handlelength=2.2, columnspacing=1.6, handletextpad=0.5)

save(fig, "fig4_long_sessions")
