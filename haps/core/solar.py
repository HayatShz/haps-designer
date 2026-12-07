"""Stage 1.2 and 1.3: solar geometry and high-altitude irradiance on a horizontal plate.

The altitude model follows the Alsahlani / Zhu form given in the Design Encyclopedia.
Its constants were partly garbled in the source extraction, so absolute values at altitude
are a model to calibrate (the Encyclopedia says so too). Self-consistency checks are in the tests.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

C_S = 0.357
H_S = 7.0          # km
H_B = 40.0         # km
S_S = 0.678
R_E = 6356.8       # km
SOLAR_CONSTANT = 1367.0


@dataclass(frozen=True)
class SolarDay:
    lat_deg: float
    day: int
    alt_m: float
    imax: float          # W/m2 peak on a horizontal plate
    t_day_h: float       # h, geometric sunrise to sunset
    t_night_h: float
    energy_wh_m2: float  # daily energy on the horizontal plate
    energy_sinusoid_wh_m2: float  # (2/pi) Imax T_day, Noth's closed form


def declination_deg(day: float) -> float:
    return 23.45 * math.sin(math.radians(360.0 * (284 + day) / 365.0))


def day_length_h(lat_deg: float, day: float) -> float:
    d = math.radians(declination_deg(day))
    phi = math.radians(lat_deg)
    x = -math.tan(phi) * math.tan(d)
    if x >= 1:
        return 0.0
    if x <= -1:
        return 24.0
    return 2.0 * math.degrees(math.acos(x)) / 15.0


def irradiance(lat_deg: float, day: float, alt_m: float, solar_hour) -> np.ndarray:
    """Total irradiance on a horizontal plate (W/m2) at solar time(s) in hours."""
    t = np.atleast_1d(np.asarray(solar_hour, dtype=float))
    phi = math.radians(lat_deg)
    d = math.radians(declination_deg(day))
    w = np.radians(15.0 * (t - 12.0))
    cos_tz = math.cos(phi) * math.cos(d) * np.cos(w) + math.sin(phi) * math.sin(d)
    cos_tz = np.clip(cos_tz, -1.0, 1.0)
    alpha_s = np.degrees(np.arcsin(cos_tz))            # solar elevation
    h_km = alt_m / 1000.0
    I0n = SOLAR_CONSTANT * (1.0 + 0.033 * math.cos(math.radians(360.0 * day / 365.0)))
    a_dep = 0.57 + math.degrees(math.acos(R_E / (R_E + h_km)))
    corr = a_dep * math.exp(-h_km / H_B) / (1.0 + a_dep / 90.0)
    s = np.sin(np.radians(np.maximum(alpha_s + corr, 1e-6)))
    I_dir = I0n * np.exp(-C_S * math.exp(-h_km / H_S) / s ** S_S)
    I_dif = 0.08 * I_dir * math.exp(-h_km / H_S)
    tot = I_dir * np.maximum(cos_tz, 0.0) + I_dif
    return np.where(alpha_s > 0.0, tot, 0.0)


def solar_day(lat_deg: float, day: float, alt_m: float, n: int = 2881) -> SolarDay:
    """Peak irradiance, day length and integrated daily energy for a horizontal plate."""
    t = np.linspace(0.0, 24.0, n)
    I = irradiance(lat_deg, day, alt_m, t)
    energy = float(np.trapezoid(I, t))
    imax = float(I.max())
    td = day_length_h(lat_deg, day)
    return SolarDay(lat_deg, int(day), alt_m, imax, td, 24.0 - td, energy, 2.0 / math.pi * imax * td)
