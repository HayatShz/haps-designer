"""Stage 10.7: time-stepped mission energy simulation (state of charge over the design day).

Solar power uses the Stage 1 irradiance on a horizontal plate times the cell area and chain
efficiencies. Storage is an energy store with charge and discharge efficiencies and a 100% cap
(surplus is curtailed). The closed-form sizing assumes a sinusoidal day, so this check can show a
small deficit that the sizing hides.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .closure import Closure
from .environment import Environment
from .records import Study
from .solar import irradiance


@dataclass
class MissionTrace:
    t_h: np.ndarray
    irradiance: np.ndarray
    p_solar: np.ndarray
    p_load: float
    soc: np.ndarray
    soc_min: float
    soc_dawn: float
    soc_start: float
    soc_end: float
    energy_neutral: bool
    passes: bool
    soc_floor: float
    days_simulated: int


def mission_sim(study: Study, cl: Closure, env: Environment, dt_min: float = 15.0, days: int = 4,
                soc_floor: float = 0.20, tol: float = 0.005) -> MissionTrace:
    m, t = study.mission, study.technology
    if not cl.feasible:
        raise ValueError("mission_sim needs a feasible closure")
    if t.storage == "rfc":
        eta_c = eta_d = math.sqrt(t.eta_rfc)
    else:
        eta_c, eta_d = t.eta_chrg, t.eta_dchrg
    dt = dt_min * 60.0
    steps = int(round(24 * 3600 / dt))
    tod = (np.arange(steps) + 0.5) * dt / 3600.0
    I = irradiance(m.latitude_deg, m.day_of_year, m.altitude_m, tod)
    if env.source == "manual":
        # manual environment: use a sinusoid with the stated peak and day length
        half = env.t_day_s / 7200.0
        I = np.where(np.abs(tod - 12.0) < half, env.imax * np.cos(math.pi / 2 * (tod - 12.0) / half), 0.0)
    X = t.eta_sc * t.eta_cbr * t.eta_mppt * t.eta_wthr
    p_solar = I * cl.A_sc * X
    p_load = cl.P_elec_total
    cap = cl.m_storage * t.k_store_wh * 3600.0       # J stored at 100%
    soc = 1.0
    series = []
    start_of_last = soc
    for day in range(days):
        start_of_last = soc
        day_soc = np.zeros(steps)
        for k in range(steps):
            net = p_solar[k] - p_load
            if net >= 0:
                soc = min(1.0, soc + eta_c * net * dt / cap)
            else:
                soc = soc + net * dt / (eta_d * cap)
            day_soc[k] = soc
        series = day_soc
    sunrise = int(np.argmax(I > 0))
    soc_dawn = float(series[max(sunrise - 1, 0)])
    neutral = series[-1] >= start_of_last - tol
    return MissionTrace(tod, I, p_solar, p_load, series, float(series.min()), soc_dawn, float(start_of_last),
                        float(series[-1]), bool(neutral), bool(neutral and series.min() >= soc_floor),
                        soc_floor, days)
