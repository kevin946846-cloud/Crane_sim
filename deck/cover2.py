"""Three calmer cover options.
A: tone-on-tone band, blocks as flat shapes with faint bay lines, cranes as thin light bars
B: line-art band, block outlines only, cranes in warm accent
C: one vertical block drawn as line art, transparent, for the right side of an all-navy cover"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

NAVY = "#1F3A5F"
OUT = "/home/claude/deck3/img/"
rng = np.random.default_rng(3)


def band(kind):
    W, H = 13.333, 3.2
    fig = plt.figure(figsize=(W, H), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color="#344F74" if kind == "A" else NAVY, zorder=0))
    nblk, bw, gap = 9, 0.82, 0.62
    x0s = (W - (nblk * bw + (nblk - 1) * gap)) / 2 + np.arange(nblk) * (bw + gap)
    Y0, Y1 = 0.35, 2.85
    for k, x0 in enumerate(x0s):
        if kind == "A":
            ax.add_patch(Rectangle((x0, Y0), bw, Y1 - Y0, color="#46638A", zorder=1, lw=0))
            for y in np.arange(Y0 + 0.125, Y1, 0.125):
                ax.plot([x0, x0 + bw], [y, y], color="#3B5780", lw=0.6, zorder=2)
            for r in range(1, 5):
                ax.plot([x0 + r * bw / 5] * 2, [Y0, Y1], color="#3B5780", lw=0.6, zorder=2)
            c = "#C9D6E8"
            lw = 2.2
        else:
            ax.add_patch(Rectangle((x0, Y0), bw, Y1 - Y0, fill=False, ec="#6F8DB5", lw=1.1, zorder=1))
            for r in range(1, 5):
                ax.plot([x0 + r * bw / 5] * 2, [Y0, Y1], color="#4C6A93", lw=0.6, zorder=1)
            c = "#FFFFFF"
            lw = 2.0
        ys = [Y1 - 0.75 - 0.35 * rng.random(), Y0 + 0.4 + 0.35 * rng.random()]
        for y in ys:
            ax.plot([x0 - 0.1, x0 + bw + 0.1], [y, y], color=c, lw=lw, solid_capstyle="butt", zorder=3)
            ax.plot([x0 - 0.1, x0 + bw + 0.1], [y + 0.14, y + 0.14], color=c, lw=lw, solid_capstyle="butt", zorder=3)
    fig.savefig(OUT + f"cover_{kind}.png"); plt.close(fig)


def single(light=False):
    W, H = 4.6, 6.6
    fig = plt.figure(figsize=(W, H), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    LC, DIM, ACC = ("#2A4A72", "#C3CEDD", "#2A5FA8") if light else ("#9DB4D3", "#55739B", "#FFFFFF")
    FACE = "#FFFFFF" if light else NAVY
    bx, bw, Y0, Y1 = 1.55, 1.5, 0.95, 5.65
    # sea and land ends
    ax.add_patch(FancyBboxPatch((bx - 0.35, Y1 + 0.25), bw + 0.7, 0.45, boxstyle="round,pad=0,rounding_size=0.06", fill=False, ec=DIM, lw=1.2))
    ax.text(bx + bw / 2, Y1 + 0.475, "SEA SIDE", ha="center", va="center", color=LC, fontsize=10, family="Freesentation", fontweight="bold")
    ax.add_patch(FancyBboxPatch((bx - 0.35, Y0 - 0.7), bw + 0.7, 0.45, boxstyle="round,pad=0,rounding_size=0.06", fill=False, ec=DIM, lw=1.2))
    ax.text(bx + bw / 2, Y0 - 0.475, "LAND SIDE", ha="center", va="center", color=LC, fontsize=10, family="Freesentation", fontweight="bold")
    # block grid
    ax.add_patch(Rectangle((bx, Y0), bw, Y1 - Y0, fill=False, ec=LC, lw=1.4))
    for r in range(1, 6):
        ax.plot([bx + r * bw / 6] * 2, [Y0, Y1], color=DIM, lw=0.7)
    for y in np.arange(Y0 + 0.235, Y1, 0.235):
        ax.plot([bx, bx + bw], [y, y], color=DIM, lw=0.5)
    # a few filled slots: relocation story (target box and boxes above it)
    cw, chh = bw / 6, 0.235
    pass
    # cranes
    for y in (Y1 - 1.25, Y0 + 1.05):
        ax.add_patch(Rectangle((bx - 0.22, y), bw + 0.44, 0.3, facecolor=FACE, ec=ACC, lw=2.2, zorder=5))
        ax.add_patch(Rectangle((bx + bw / 2 - 0.09, y + 0.06), 0.18, 0.18, color=ACC, lw=0, zorder=6))
    # interference gap
    ax.annotate("", xy=(bx + bw + 0.5, Y1 - 1.3), xytext=(bx + bw + 0.5, Y0 + 1.4),
                arrowprops=dict(arrowstyle="<->", color=LC, lw=1.1))
    fig.savefig(OUT + ("cover_C_light.png" if light else "cover_C.png"), transparent=True); plt.close(fig)


band("A"); band("B"); single(); single(light=True)
for k in "AB":
    from PIL import Image
    Image.open(OUT + f"cover_{k}.png").convert("RGB").save(OUT + f"cover_{k}.jpg", quality=90)
print("ok")
