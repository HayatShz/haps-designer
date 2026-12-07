"""Stage 1.1: International Standard Atmosphere (0 to 47 km) and Sutherland viscosity."""
from __future__ import annotations

from dataclasses import dataclass
import math

R_AIR = 287.05287      # J/(kg K)
G0 = 9.80665           # m/s2, ISA reference gravity
GAMMA = 1.4

# (base altitude m, base temperature K, lapse K/m)
_LAYERS = [(0.0, 288.15, -0.0065), (11000.0, 216.65, 0.0), (20000.0, 216.65, 0.001),
           (32000.0, 228.65, 0.0028), (47000.0, 270.65, 0.0)]


@dataclass(frozen=True)
class Atmosphere:
    h: float
    T: float
    p: float
    rho: float
    mu: float
    a: float


def isa(h: float) -> Atmosphere:
    """Atmosphere at geometric-equals-geopotential altitude h (m), valid 0 to 47 km."""
    if h < 0 or h > 47000:
        raise ValueError("isa(h): altitude must be between 0 and 47000 m")
    p = 101325.0
    T = 288.15
    for i, (hb, Tb, L) in enumerate(_LAYERS[:-1]):
        ht = min(h, _LAYERS[i + 1][0])
        if ht <= hb:
            break
        if L == 0.0:
            p = p * math.exp(-G0 * (ht - hb) / (R_AIR * Tb))
            T = Tb
        else:
            Tt = Tb + L * (ht - hb)
            p = p * (Tt / Tb) ** (-G0 / (R_AIR * L))
            T = Tt
    else:
        pass
    # temperature at h (recompute exactly for the top layer reached)
    for i, (hb, Tb, L) in enumerate(_LAYERS):
        hn = _LAYERS[i + 1][0] if i + 1 < len(_LAYERS) else 1e9
        if hb <= h < hn or i == len(_LAYERS) - 1:
            T = Tb + L * (h - hb)
            break
    rho = p / (R_AIR * T)
    mu = 1.458e-6 * T ** 1.5 / (T + 110.4)
    return Atmosphere(h=h, T=T, p=p, rho=rho, mu=mu, a=math.sqrt(GAMMA * R_AIR * T))


def density(h: float) -> float:
    return isa(h).rho


def reynolds(rho: float, V: float, chord: float, mu: float) -> float:
    return rho * V * chord / mu
