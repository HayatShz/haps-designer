"""Stage 10: altitude penalty, climb, wind and station keeping.

Power required at constant CL scales as rho^-0.5 (a0 is proportional to rho^-1/2), so the same aircraft
needs about 4x the power at 21 km as at sea level (Noth; the Encyclopedia quotes the same trend).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .isa import isa


def power_required(P_lev_design: float, rho_design: float, h: float) -> float:
    """Level-flight mechanical power at altitude h for the same aircraft and CL."""
    return P_lev_design * math.sqrt(rho_design / isa(h).rho)


def altitude_penalty(h_values, P_lev_design: float, rho_design: float):
    return [(h, power_required(P_lev_design, rho_design, h) / power_required(P_lev_design, rho_design, 0.0))
            for h in h_values]


@dataclass
class Climb:
    h: np.ndarray
    rc: np.ndarray            # m/s
    time_s: float
    energy_j: float
    reachable: bool
    ceiling_m: float


def climb(m: float, P_lev_design: float, rho_design: float, eta_total: float, P_elec_max: float,
          h_top: float, g: float = 9.81, h_start: float = 0.0, N: int = 120) -> Climb:
    """Rate of climb RC = (P_thrust_available - P_required) / (m g), integrated from h_start to h_top.

    P_thrust_available = eta_total * P_elec_max, where eta_total = 1/a1 (controller x motor x gearbox x propeller).
    """
    h = np.linspace(h_start, h_top, N)
    P_avail = eta_total * P_elec_max
    Preq = np.array([power_required(P_lev_design, rho_design, x) for x in h])
    rc = (P_avail - Preq) / (m * g)
    ceiling = float(h[np.argmax(rc <= 0)]) if np.any(rc <= 0) else h_top
    reachable = bool(np.all(rc > 0))
    if reachable:
        time_s = float(np.trapezoid(1.0 / rc, h)) if hasattr(np, "trapezoid") else float(np.trapz(1.0 / rc, h))
        energy = P_elec_max * time_s
    else:
        time_s, energy = float("inf"), float("inf")
    return Climb(h, rc, time_s, energy, reachable, ceiling)


def wind_margin(V: float, wind: float) -> float:
    """Station keeping margin (m/s); negative means the aircraft cannot hold station."""
    return V - wind
