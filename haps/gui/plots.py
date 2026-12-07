"""Plot panels drawn on a matplotlib Figure from an evaluated Design (or sweep results)."""
from __future__ import annotations
import numpy as np


def mass_breakdown(fig, d):
    fig.clear(); ax = fig.add_subplot(111)
    if not d.cl.feasible: ax.text(0.5, 0.5, "infeasible", ha="center"); return
    cl = d.cl
    parts = [("Airframe", cl.m_airframe), ("Solar cells+encaps.", cl.m_cells), ("MPPT", cl.m_mppt),
             ("Storage", cl.m_storage), ("Propulsion", cl.m_prop), ("Payload+avionics", cl.m_fixed)]
    names, vals = zip(*parts)
    ax.barh(names, vals, color="#3b6fb6"); ax.invert_yaxis()
    for i, v in enumerate(vals): ax.text(v, i, " %.1f kg (%.0f%%)" % (v, 100 * v / cl.m_total), va="center", fontsize=8)
    ax.set_xlabel("mass (kg)"); ax.set_title("Mass breakdown, total %.1f kg" % cl.m_total, fontsize=10)
    ax.set_xlim(0, max(vals) * 1.35)


def soc_trace(fig, d):
    fig.clear(); ax = fig.add_subplot(111); m = d.mission
    if m is None: ax.text(0.5, 0.5, "no mission simulation", ha="center"); return
    ax.plot(m.t_h, 100 * m.soc, color="#1b7f3b", label="state of charge (%)")
    ax.axhline(100 * m.soc_floor, color="r", ls="--", lw=0.8, label="floor")
    ax2 = ax.twinx()
    ax2.plot(m.t_h, m.p_solar / 1000, color="#d88a00", label="solar (kW)")
    ax2.axhline(m.p_load / 1000, color="k", ls=":", label="load (kW)")
    ax.set_xlabel("local solar time (h)"); ax.set_ylabel("SOC (%)"); ax2.set_ylabel("power (kW)")
    ax.set_title("Design day: dawn SOC %.1f%%, end-start %.1f%%" % (100 * m.soc_dawn, 100 * (m.soc_end - m.soc_start)), fontsize=10)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels(); ax.legend(h1 + h2, l1 + l2, fontsize=7, loc="lower left")


def sweep_map(fig, res):
    fig.clear(); ax = fig.add_subplot(111)
    Z = np.where(res.feasible, res.mass, np.nan)
    im = ax.pcolormesh(res.b, res.AR, np.where(np.isnan(res.mass), np.nan, res.mass), shading="nearest", cmap="viridis_r")
    ax.contourf(res.b, res.AR, (~res.feasible).astype(float), levels=[0.5, 1.5], colors="none", hatches=["///"])
    fig.colorbar(im, ax=ax, label="mass (kg), hatched = violates constraints")
    bp = res.best_point()
    if bp: ax.plot(bp["b"], bp["AR"], "r*", ms=14); ax.set_title("Lightest feasible: b %.1f m, AR %.1f, %.1f kg" % (bp["b"], bp["AR"], bp["mass"]), fontsize=10)
    else: ax.set_title("No feasible point in this range", fontsize=10)
    ax.set_xlabel("span b (m)"); ax.set_ylabel("aspect ratio")


def tornado(fig, rows, top=14):
    fig.clear(); ax = fig.add_subplot(111)
    rows = [r for r in rows if np.isfinite(r["swing"])][:top][::-1]
    if not rows: ax.text(0.5, 0.5, "no sensitivity data", ha="center"); return
    base = rows[0]["base_mass"]
    for i, r in enumerate(rows):
        lo, hi = r["mass_minus"] - base, r["mass_plus"] - base
        ax.barh(i, hi, color="#c44"); ax.barh(i, lo, color="#3b6fb6")
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([r["name"] for r in rows], fontsize=8)
    ax.axvline(0, color="k", lw=0.6); ax.set_xlabel("change in total mass (kg) for -10% (blue) / +10% (red) of the input")
    ax.set_title("Sensitivity at base mass %.1f kg" % base, fontsize=10)


def structure(fig, d):
    fig.clear()
    if d.spar is None: return
    s = d.spar; a1 = fig.add_subplot(211); a2 = fig.add_subplot(212, sharex=a1)
    a1.plot(s.y, s.M / 1000, color="k"); a1.set_ylabel("bending moment (kN m)")
    a2.plot(s.y, 1000 * s.t, color="#3b6fb6", label="wall (mm)"); a2.set_ylabel("spar wall (mm)")
    a3 = a2.twinx(); a3.plot(s.y, s.deflection, color="#c44"); a3.set_ylabel("deflection (m)", color="#c44")
    a2.set_xlabel("semi-span station (m)")
    a1.set_title("Spar screening: tip deflection %.2f m (%.1f%% of span), spar %.1f kg" % (s.tip_deflection, 100 * s.tip_deflection_over_span, s.spar_mass), fontsize=9)


def altitude_climb(fig, d):
    fig.clear(); ax = fig.add_subplot(111); c = d.climb
    if c is None: return
    ax.plot(c.rc, c.h / 1000, color="#1b7f3b"); ax.axvline(0, color="k", lw=0.6)
    ax.set_xlabel("rate of climb (m/s)"); ax.set_ylabel("altitude (km)")
    ax.set_title("Climb: ceiling %.1f km at installed power factor %.1f" % (c.ceiling_m / 1000, d.study.config.installed_power_factor), fontsize=10)
