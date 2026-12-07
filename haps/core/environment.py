"""Stage 1 output: the environment record used by the sizing."""
from __future__ import annotations

from dataclasses import dataclass

from .isa import isa
from .records import Mission
from .solar import solar_day


@dataclass(frozen=True)
class Environment:
    rho: float
    mu: float
    a: float
    imax: float          # W/m2 peak irradiance on a horizontal plate
    t_day_s: float
    t_night_s: float
    daily_energy_wh_m2: float
    source: str


def environment(m: Mission) -> Environment:
    atm = isa(m.altitude_m)
    rho = m.manual_rho if (m.env_source == "manual" and m.manual_rho > 0) else atm.rho
    if m.env_source == "manual":
        td = m.manual_tday_h * 3600.0
        imax = m.manual_imax
        energy = 2.0 / 3.141592653589793 * imax * m.manual_tday_h
        src = "manual"
    else:
        sd = solar_day(m.latitude_deg, m.day_of_year, m.altitude_m)
        td = sd.t_day_h * 3600.0
        imax = sd.imax
        energy = sd.energy_wh_m2
        src = "model"
    return Environment(rho=rho, mu=atm.mu, a=atm.a, imax=imax, t_day_s=td,
                       t_night_s=86400.0 - td, daily_energy_wh_m2=energy, source=src)
