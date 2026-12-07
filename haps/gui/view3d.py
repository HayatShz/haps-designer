"""Live 3D view of the aircraft, drawn from the evaluated design (matplotlib 3D), true proportions."""
from __future__ import annotations
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

VIEWS = {"Iso": (24, -58), "Top": (90, -90), "Front": (0, 0), "Side": (0, -90), "Rear iso": (24, 125), "Root close-up": (28, -50)}


def _poly(ax, quads, color, edge="none", alpha=1.0, lw=0.2):
    if quads:
        ax.add_collection3d(Poly3DCollection(quads, facecolor=color, edgecolor=edge, linewidths=lw, alpha=alpha))


def _naca_thickness(x, tc):
    return 5 * tc * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)


def draw_aircraft(ax, d, view="Iso", z_exag=1.0):
    ax.clear(); ax.set_axis_on()
    c, cl = d.study.config, d.cl
    if not cl.feasible:
        ax.text2D(0.5, 0.5, "No feasible design\n(see Results)", transform=ax.transAxes, ha="center"); ax.set_axis_off(); return
    b, S, tp = c.b, cl.S, c.taper
    sw, dih = np.radians(c.sweep_deg), np.radians(c.dihedral_deg)
    half = b / 2; cr = 2 * S / (b * (1 + tp)); tc = c.tc
    xs = np.linspace(0, 1, 15); th = _naca_thickness(xs, tc)
    ys = np.linspace(-half, half, 61)
    frac_cells = min(1.0, max(0.0, cl.area_ratio))
    up, cells, low = [], [], []
    def sec(y):
        ch = cr * (1 - (1 - tp) * abs(y) / half); x0 = np.tan(sw) * abs(y); z0 = np.tan(dih) * abs(y)
        return ch, x0, z0
    for y0, y1 in zip(ys[:-1], ys[1:]):
        c0, x00, z00 = sec(y0); c1, x01, z01 = sec(y1)
        for i in range(len(xs) - 1):
            q = [[x00 + xs[i] * c0, y0, z00 + z_exag * th[i] * c0], [x01 + xs[i] * c1, y1, z01 + z_exag * th[i] * c1],
                 [x01 + xs[i + 1] * c1, y1, z01 + z_exag * th[i + 1] * c1], [x00 + xs[i + 1] * c0, y0, z00 + z_exag * th[i + 1] * c0]]
            (cells if xs[i + 1] <= frac_cells + 1e-9 else up).append(q)
            ql = [[p[0], p[1], p[2] - 2 * z_exag * (th[i] if k < 2 else th[i + 1]) * (c0 if k in (0, 3) else c1)] for k, p in enumerate(q)]
            low.append(ql)
    _poly(ax, low, "#8f98a8"); _poly(ax, up, "#cfd6e0"); _poly(ax, cells, "#1f3b73", edge="#2b57a8", lw=0.05)
    st = d.stability
    L = c.l_tail_frac * b
    if c.layout != "flying wing":
        r = max(0.012 * b, 0.25); tt = np.linspace(0, 2 * np.pi, 14); xx = np.linspace(-0.25 * cr, L, 14)
        X, TH = np.meshgrid(xx, tt); R = r * (1 - 0.7 * np.clip(X / L, 0, 1) ** 2)
        ax.plot_surface(X, R * np.cos(TH), R * np.sin(TH), color="#7a7a7a", linewidth=0, alpha=0.95, shade=True)
        if st is not None and st.S_H > 0:
            bh = np.sqrt(st.S_H * c.tail_AR); ch = st.S_H / bh
            _poly(ax, [[[L, -bh / 2, 0], [L, bh / 2, 0], [L + ch, bh / 2, 0], [L + ch, -bh / 2, 0]]], "#c44", "k", 0.95)
            hv = np.sqrt(st.S_V * 1.5); cv = st.S_V / hv
            _poly(ax, [[[L, 0, 0], [L, 0, hv], [L + cv, 0, hv], [L + cv, 0, 0]]], "#c44", "k", 0.95)
    n = max(int(c.n_motors), 1)
    ypos = np.linspace(-0.62, 0.62, n) * half if n > 1 else [0.0]
    for y in ypos:
        cc, x0, z0 = sec(y); ax.scatter([x0 - 0.12 * cc], [y], [z0], s=30, color="k", depthshade=False)
    ext = max(b, L + 3, 1.0)
    if view == "Root close-up":
        ax.set_xlim(-0.6 * cr, 2.4 * cr); ax.set_ylim(-4.5 * cr, 4.5 * cr); zr = max(1.2 * cr * tc * z_exag, 0.6 * cr * 0.3)
        ax.set_zlim(-zr, zr); ax.set_box_aspect((3.0 * cr, 9.0 * cr, 2 * zr))
    else:
        ax.set_xlim(-0.05 * ext, max(L, cr) + 0.05 * ext) if view == "Top" else ax.set_xlim(-0.05 * ext, 0.95 * ext)
        ax.set_ylim(-half, half); zr = max(0.05 * half, 0.5); ax.set_zlim(-zr, zr)
        xr = ax.get_xlim(); ax.set_box_aspect((xr[1] - xr[0], b, 2 * zr))
    if view != "Root close-up": ax.set_zticks([])
    ax.set_xlabel("x aft (m)"); ax.set_ylabel("y span (m)"); ax.set_zlabel("z (m)")
    el, az = VIEWS.get(view, VIEWS["Iso"]); ax.view_init(elev=el, azim=az)
    ax.set_title("%s | b %.1f m, AR %.1f, S %.1f m2, chord %.2f m, m %.1f kg" % (d.study.mission.name, b, c.AR, S, S / b, cl.m_total), fontsize=9)
