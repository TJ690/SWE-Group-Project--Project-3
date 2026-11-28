"""Shared settings for the presentation figures: matplotlib's standard colours and font.

Sizes are given in slide pixels. Each figure is drawn at 100 dpi, so one
figure inch is 100 slide pixels, and saved at 2x for sharp text.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402

# matplotlib's default (tab10) colours
INK = "black"
MUTED = "dimgray"
SIENNA = "tab:blue"     # main series
TAN = "tab:orange"      # second series
RULE = "tab:gray"
CREAM = "white"

DPI = 100
SAVE_SCALE = 2


def font(size_px: float, weight: str = "regular", serif: bool = False) -> FontProperties:
    """matplotlib's default font at a size given in slide pixels."""
    return FontProperties(size=size_px * 72 / DPI, weight="bold" if weight == "bold" else "normal")


def figure(width_px: int, height_px: int):
    return plt.figure(figsize=(width_px / DPI, height_px / DPI), dpi=DPI, facecolor="white")


def bare(ax):
    """Remove the frame and ticks; the charts label values directly."""
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)


def save(fig, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=DPI * SAVE_SCALE, facecolor="white")
    plt.close(fig)
    print(f"wrote {out}")


def short(n: float) -> str:
    """Round a count the way a speaker would say it: 2K, 46K, 1.4M."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.0f}K"
    return f"{n:,.0f}"


def swatch(fig, x: float, y: float, color: str, text: str, size_px: int = 20) -> float:
    """A legend entry at figure position (x, y); returns the x where the next one can start."""
    from matplotlib.patches import Rectangle

    w_px, h_px = fig.get_size_inches() * DPI
    box = size_px * 0.8
    fig.patches.append(Rectangle((x, y), box / w_px, box / h_px, color=color,
                                 transform=fig.transFigure, figure=fig))
    t = fig.text(x + (box + 8) / w_px, y + box / 2 / h_px, text, color=MUTED,
                 fontproperties=font(size_px), va="center")
    fig.canvas.draw()
    end = t.get_window_extent().x1 / (w_px * fig.dpi / DPI)
    return end + 28 / w_px
