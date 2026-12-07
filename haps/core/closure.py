"""Stages 3 to 5: power chain, energy balance, mass model and Noth's closed-form solution.

The weight balance and the daily energy balance collapse to one cubic in z = sqrt(m):

    z^2 - a12 z^3 - a13 = 0,     a12 = a10 / b,   a13 = a11 + a4 b^x1

Only the root below 2/(3 a12) is physical. Symbols a0..a13 follow Noth and the workbook.
Circular terms the workbook uses (controller mass and power as fractions of the totals) are
solved by damped fixed-point iteration around the closed form.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

from .aero import drag_coefficient, lift_speed
from .environment import Environment, environment
from .records import Study

PI = math.pi
FEAS_LIMIT = 4.0 / 27.0


@dataclass
class Closure:
    feasible: bool                 # a12^2 a13 <= 4/27 (a root exists)
    b: float = float("nan")
    AR: float = float("nan")
    CL: float = float("nan")
    S: float = float("nan")
    CD: float = float("nan")
    cd_over_cl15: float = float("nan")
    m_total: float = float("nan")
    m_airframe: float = float("nan")
    m_cells: float = float("nan")
    m_mppt: float = float("nan")
    m_storage: float = float("nan")
    m_prop: float = float("nan")
    m_fixed: float = float("nan")     # payload + avionics + controller
    P_lev: float = float("nan")       # mechanical level-flight power, W
    P_elec_flight: float = float("nan")
    P_elec_total: float = float("nan")
    A_sc: float = float("nan")
    area_ratio: float = float("nan")
    V: float = float("nan")
    feas_value: float = float("nan")  # a12^2 a13
    iterations: int = 0
    a: dict = field(default_factory=dict)

    def breakdown(self) -> dict:
        return {"Airframe": self.m_airframe, "Solar cells": self.m_cells, "MPPT": self.m_mppt,
                "Storage": self.m_storage, "Propulsion": self.m_prop, "Payload and avionics": self.m_fixed}


def solve_cubic(a12: float, a13: float) -> float | None:
    """Smaller positive root z of z^2 - a12 z^3 = a13 by bisection on [0, 2/(3 a12)]."""
    if a12 <= 0:
        return math.sqrt(a13) if a13 >= 0 else None
    zpk = 2.0 / (3.0 * a12)
    fpk = zpk * zpk - a12 * zpk ** 3
    if fpk < a13:
        return None
    lo, hi = 0.0, zpk
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if mid * mid - a12 * mid ** 3 < a13:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-14 * max(1.0, zpk):
            break
    return 0.5 * (lo + hi)


def storage_terms(tech, t_night_s: float, t_day_s: float):
    """Return (a7, eta_round_trip) for the chosen storage model (Stage 5)."""
    if tech.storage == "rfc":
        eta_rt = tech.eta_rfc
        eta_d = math.sqrt(eta_rt)            # assumption: round trip split equally
    else:
        eta_rt = tech.eta_chrg * tech.eta_dchrg
        eta_d = tech.eta_dchrg
    k_j = tech.k_store_wh * 3600.0           # Wh/kg to J/kg, once, here
    a7 = t_night_s / (eta_d * k_j * tech.dod)
    return a7, eta_rt


def closure(study: Study, b: float | None = None, AR: float | None = None, CL: float | None = None,
            env: Environment | None = None) -> Closure:
    m, t, c = study.mission, study.technology, study.config
    b = c.b if b is None else b
    AR = c.AR if AR is None else AR
    CL = c.CL if CL is None else CL
    env = environment(m) if env is None else env
    g = t.g
    S = b * b / AR
    CD = drag_coefficient(CL, AR, t.cd_af, t.cd_par, t.e)
    a0 = CD / CL ** 1.5 * math.sqrt(2.0 * AR * g ** 3 / env.rho)
    a1 = 1.0 / (t.eta_ctrl * t.eta_mot * t.eta_grb * t.eta_plr)
    a7, eta_rt = storage_terms(t, env.t_night_s, env.t_day_s)
    a7 = a7 * t.energy_margin
    X = t.eta_sc * t.eta_cbr * t.eta_mppt
    a9 = t.energy_margin * PI / (2.0 * X * env.imax * t.eta_wthr) * (1.0 + env.t_night_s / (env.t_day_s * eta_rt))
    a5 = t.k_cell + t.k_enc
    a6 = t.k_mppt * env.imax * X
    a8 = t.k_prop
    a4 = t.k_af * AR ** t.x2
    a10 = a0 * a1 * (a7 + a8 + a9 * (a5 + a6))

    # fixed-point loop over the workbook's circular controller terms
    m_ctrl = 0.0
    P_ctrl = 0.0
    out = Closure(feasible=False, b=b, AR=AR, CL=CL, S=S, CD=CD, cd_over_cl15=CD / CL ** 1.5)
    for it in range(1, 501):
        a2 = (m.avionics_power + m.heater_power + m.payload_power + P_ctrl) / t.eta_bec
        a3 = m.avionics_mass + m.payload_mass + m_ctrl
        a11 = a2 * (a7 + a9 * (a5 + a6)) + a3
        a12 = a10 / b
        a13 = a11 + a4 * b ** t.x1
        out.feas_value = a12 * a12 * a13
        z = solve_cubic(a12, a13)
        out.a = dict(a0=a0, a1=a1, a2=a2, a3=a3, a4=a4, a5=a5, a6=a6, a7=a7, a8=a8, a9=a9,
                     a10=a10, a11=a11, a12=a12, a13=a13)
        out.iterations = it
        if z is None:
            return out
        mt = z * z
        P_lev = a0 * mt ** 1.5 / b
        P_flt = a1 * P_lev
        P_tot = P_flt + a2
        m_ctrl_new = t.ctrl_mass_frac * mt
        P_ctrl_new = t.ctrl_power_frac * P_tot
        if abs(m_ctrl_new - m_ctrl) < 1e-12 and abs(P_ctrl_new - P_ctrl) < 1e-10:
            break
        m_ctrl = 0.5 * (m_ctrl + m_ctrl_new)
        P_ctrl = 0.5 * (P_ctrl + P_ctrl_new)
    A_sc = a9 * P_tot
    out.feasible = True
    out.m_total = mt
    out.m_airframe = a4 * b ** t.x1
    out.m_cells = A_sc * a5
    out.m_mppt = A_sc * a6
    out.m_storage = a7 * P_tot
    out.m_prop = a8 * P_flt
    out.m_fixed = a3
    out.P_lev = P_lev
    out.P_elec_flight = P_flt
    out.P_elec_total = P_tot
    out.A_sc = A_sc
    out.area_ratio = A_sc / S
    out.V = lift_speed(mt, S, CL, env.rho, g)
    return out
