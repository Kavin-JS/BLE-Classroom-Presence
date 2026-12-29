"""Draw the paper's figures from results.json and real_results.json into paper/figures."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "paper" / "figures"
BLUE, ORANGE, AQUA, INK, GREY, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 8, "axes.edgecolor": GREY,
                     "axes.labelcolor": INK, "xtick.color": GREY, "ytick.color": GREY,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "legend.fontsize": 7.5, "lines.linewidth": 1.6,
                     "lines.markersize": 5, "axes.linewidth": 0.6})


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=400, facecolor="white")
    fig.savefig(OUT / f"{name}.pdf")
    plt.close(fig)


def architecture():
    fig, ax = plt.subplots(figsize=(3.45, 2.55))
    ax.set(xlim=(0, 100), ylim=(0, 74))
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)

    def box(x, y, w, h, title, body, fill="white", style="-"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.5",
                                    fc=fill, ec=INK, lw=0.8, ls=style))
        ax.text(x + w / 2, y + h - 4.3, title, ha="center", va="center", weight="bold", size=7.5)
        ax.text(x + w / 2, y + (h - 5.5) / 2, body, ha="center", va="center", size=6.6, linespacing=1.3)

    def arrow(a, b, style="-"):
        ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", lw=0.9, color=INK, ls=style,
                                              shrinkA=0, shrinkB=0))

    box(29, 58, 42, 14, "Registered phones", "advertise a fixed BLE local name")
    box(2, 35, 29, 14, "ESP32 Node 1", "4 s scan, one\nPOST per phone")
    box(35.5, 35, 29, 14, "ESP32 Node 2", "3 s scan, one\nPOST per phone")
    box(69, 35, 29, 14, "Node M", "further nodes,\nsimulated here", style="--")
    box(8, 13, 84, 14, "Flask server on a laptop",
        "check every 10 s: heard 3 times in 30 s by q of M nodes?\nskip the check if fewer than q nodes are reporting", "#eef4fc")
    box(12, 0.8, 34, 8, "", "")
    box(54, 0.8, 34, 8, "", "")
    ax.text(29, 4.8, "CSV record with reason", ha="center", va="center", size=6.6)
    ax.text(71, 4.8, "Live dashboard", ha="center", va="center", size=6.6)
    arrow((38, 58), (17, 49))
    arrow((50, 58), (50, 49))
    arrow((62, 58), (83, 49), "--")
    arrow((16.5, 35), (16.5, 27))
    arrow((50, 35), (50, 27))
    arrow((83.5, 35), (83.5, 27), "--")
    arrow((29, 13), (29, 8.8))
    arrow((71, 13), (71, 8.8))
    ax.text(18, 55, "BLE", ha="center", va="center", size=6.6, color=GREY)
    ax.text(33, 31, "Wi-Fi, HTTP", ha="center", va="center", size=6.6, color=GREY)
    save(fig, "fig1_architecture")


def radio(rows):
    fig, axes = plt.subplots(2, 1, figsize=(3.45, 3.9), sharex=True)
    series = [("full_300", "Both nodes", BLUE, "o", "-"), ("single_300", "Node 1 only", ORANGE, "s", "--"),
              ("either_300", "Either node", AQUA, "^", "-.")]
    for ax, bursty, title in ((axes[0], False, "(a) Independent misses"),
                              (axes[1], True, "(b) Misses in bursts (mean 30 s)")):
        data = sorted((r for r in rows if r["bursty"] == bursty), key=lambda r: r["p"])
        for key, name, color, marker, style in series:
            ax.plot([r["p"] for r in data], [100 * r[key][0] / r[key][1] for r in data], style,
                    color=color, marker=marker, label=name, mec="white", mew=0.6, clip_on=False, zorder=3)
        ax.set_title(title, size=8, loc="left", color=INK)
        ax.set(ylim=(0, 100), xlim=(0.28, 0.97), yticks=range(0, 101, 25))
        ax.set_ylabel("Marked ABSENT (%)")
    axes[1].set_xlabel("Chance that one scan hears a phone in the room, p")
    axes[0].legend(loc="upper right", borderaxespad=0.2)
    fig.tight_layout(pad=0.4, h_pad=0.9)
    save(fig, "fig2_radio")


def scale(rows):
    fig, ax = plt.subplots(figsize=(3.45, 2.45))
    for n, color, marker, style in ((10, BLUE, "o", "-"), (30, ORANGE, "s", "--"), (60, AQUA, "^", "-.")):
        data = sorted((r for r in rows if r["n"] == n and not r["batched"]), key=lambda r: r["rtt"])
        ax.plot([r["rtt"] for r in data], [100 * r["x"][0] / r["x"][1] for r in data], style,
                color=color, marker=marker, label=f"{n} phones", mec="white", mew=0.6, clip_on=False, zorder=3)
    data = sorted((r for r in rows if r["n"] == 60 and r["batched"]), key=lambda r: r["rtt"])
    ax.plot([r["rtt"] for r in data], [100 * r["x"][0] / r["x"][1] for r in data], ":", color=INK,
            marker="D", ms=4, label="60 phones, one POST per scan", mec="white", mew=0.6, clip_on=False, zorder=4)
    ax.set_xscale("log")
    ax.set(ylim=(0, 100), yticks=range(0, 101, 25), xlabel="Median time per HTTP POST (s)",
           ylabel="Marked ABSENT (%)")
    ax.set_xticks([0.02, 0.05, 0.1, 0.2, 0.5, 1, 2], ["0.02", "0.05", "0.1", "0.2", "0.5", "1", "2"])
    ax.minorticks_off()
    fig.legend(*ax.get_legend_handles_labels(), loc="upper center", ncol=2, columnspacing=1.4)
    fig.tight_layout(pad=0.4, rect=(0, 0, 1, 0.86))
    save(fig, "fig3_scale")


def gate(rows):
    """Real receptions, 2 of 3 nodes, +3 dBm, 1 Hz: errors against the RSSI cut-off."""
    fig, axes = plt.subplots(2, 1, figsize=(3.45, 3.3), sharex=True)
    for ax, zone, tag in zip(axes, ("south", "north"), "ab"):
        cells = next(r["cells"] for r in rows if (r["power"], r["rate"], r["zone"]) == ("3", 1, zone))
        gates = ["None"] + list(range(-95, -59, 5))
        share = {w: [100 * cells[f"2of3|{g}|{w}"][0] / cells[f"2of3|{g}|{w}"][1] for g in gates]
                 for w in ("inside", "corridor")}
        ax.plot(range(9), [100 - v for v in share["inside"]], "-o", color=BLUE, mec="white", mew=0.6,
                label="In the zone, marked ABSENT", clip_on=False, zorder=3)
        ax.plot(range(9), share["corridor"], "--s", color=ORANGE, mec="white", mew=0.6,
                label="In the corridor, marked PRESENT", clip_on=False, zorder=3)
        ax.set(ylim=(0, 100), yticks=range(0, 101, 25), ylabel="Share (%)")
        ax.set_title(f"({tag}) {zone.capitalize()} zone", loc="left", size=8, pad=6)
    axes[1].set_xticks(range(9), ["none"] + [f"\u2212{-g}" for g in range(-95, -59, 5)])
    axes[1].set_xlabel("Weakest signal that counts (dBm)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=1)
    fig.tight_layout(pad=0.4, h_pad=0.8, rect=(0, 0, 1, 0.9))
    save(fig, "fig4_gate")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    results = json.loads((HERE / "results.json").read_text())
    architecture()
    radio(results["radio"])
    scale(results["scale"])
    gate(json.loads((HERE / "real_results.json").read_text())["survey"])
