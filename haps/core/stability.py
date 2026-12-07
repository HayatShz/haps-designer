"""Stage 8: tail volume sizing, neutral point and static margin (conventional layout).

Positions are fractions of the mean aerodynamic chord. Handbook tail volumes and the lifting-line
and downwash estimates are standard practice (the Encyclopedia marks them as not from the papers).
Lateral-directional modes, trim and the six-DOF model are not implemented in this version.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .aero import lift_slope_3d

PI = math.pi


@dataclass
class Stability:
    S_H: float
    S_V: float
    l_H: float
    l_V: float
    a_w: float
    a_t: float
    deps_dalpha: float
    h_np: float
    static_margin: float
    stable: bool


def tail_areas(S: float, b: float, V_H: float, V_V: float, l_tail: float):
    c_bar = S / b
    S_H = V_H * S * c_bar / l_tail
    S_V = V_V * S * b / l_tail
    return S_H, S_V


def neutral_point(h_ac_w: float, V_H: float, a_t: float, a_w: float, deps_dalpha: float) -> float:
    """h_np = h_ac_w + V_H (a_t / a_w) (1 - d eps / d alpha)."""
    return h_ac_w + V_H * (a_t / a_w) * (1.0 - deps_dalpha)


def static_margin(h_np: float, h_cg: float) -> float:
    return h_np - h_cg


def analyse(S: float, b: float, AR: float, e: float, V_H: float, V_V: float, l_tail_frac: float,
            cg_frac: float, tail_AR: float = 5.0, layout: str = "conventional", min_margin: float = 0.05) -> Stability:
    l_tail = l_tail_frac * b
    S_H, S_V = tail_areas(S, b, V_H, V_V, l_tail)
    a_w = lift_slope_3d(AR, e)
    a_t = lift_slope_3d(tail_AR, 0.9)
    d_eps = 2.0 * a_w / (PI * AR)
    if layout == "flying wing":
        # no tail: the neutral point is the wing aerodynamic centre; trim needs reflex or elevons (not modelled)
        h_np = 0.25
        S_H = S_V = 0.0
    else:
        h_np = neutral_point(0.25, V_H, a_t, a_w, d_eps)
    sm = static_margin(h_np, cg_frac)
    return Stability(S_H, S_V, l_tail, l_tail, a_w, a_t, d_eps, h_np, sm, sm >= min_margin)
