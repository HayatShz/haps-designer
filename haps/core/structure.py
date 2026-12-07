"""Stage 7: flight envelope, gust load, spanwise loads and a tube-spar screening model.

This is a screening model of the main spar only (elliptical lift, uniform inertia relief,
thin-wall tube sized to a strain limit with a minimum wall). It is NOT a flutter, divergence or
full wing-box analysis; those need an aeroelastic solver and are reported as "not evaluated".
Geometry (spar radius as a fraction of chord, minimum wall) is an input, not a derived value.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

PI = math.pi


@dataclass
class Envelope:
    V_stall: float
    V_cruise: float
    V_manoeuvre: float
    V_dive: float


def flight_envelope(m: float, S: float, rho: float, CL_max: float, V_cruise: float, n_limit: float,
                    g: float = 9.81, dive_factor: float = 1.25) -> Envelope:
    Vs = math.sqrt(2 * m * g / (rho * S * CL_max))
    return Envelope(Vs, V_cruise, Vs * math.sqrt(n_limit), dive_factor * V_cruise)


def gust_factor_kg(mu_g: float) -> float:
    """Standard gust alleviation factor K_g = 0.88 mu / (5.3 + mu)."""
    return 0.88 * mu_g / (5.3 + mu_g)


def gust_load_increment(rho: float, V: float, U_de: float, CL_alpha: float, W_over_S: float,
                        c_bar: float, g: float = 9.81) -> float:
    """Delta n = rho V U_de CL_alpha K_g / (2 W/S), W/S in N/m2."""
    mu_g = 2.0 * W_over_S / (rho * c_bar * CL_alpha * g)
    return rho * V * U_de * CL_alpha * gust_factor_kg(mu_g) / (2.0 * W_over_S)


@dataclass
class SparResult:
    y: np.ndarray            # span stations, root to tip (m)
    chord: np.ndarray
    M: np.ndarray            # bending moment (N m), one semi-span
    t: np.ndarray            # wall thickness (m)
    r: np.ndarray            # tube radius (m)
    deflection: np.ndarray
    spar_mass: float         # both wings, kg
    tip_deflection: float
    tip_deflection_over_span: float
    max_strain: float
    stiffness_governed: bool # True when the minimum gauge sets the thickness over much of the span
    root_moment: float
    EI: np.ndarray = None
    GJ: np.ndarray = None
    depth: np.ndarray = None
    spar_type: str = 'tube'


def spar_model(b: float, S: float, m: float, m_wing: float, n_load: float, taper: float, E: float,
               rho_mat: float, strain_limit: float, r_frac: float, t_min: float,
               g: float = 9.81, N: int = 200, spar_type: str = "tube", tc: float = 0.12, depth_frac: float = 0.85,
               width_frac: float = 0.35, web_frac: float = 0.25, G: float = 25e9) -> SparResult:
    """Size a spar to the strain limit under elliptical lift at load factor n_load (screening, one spar).

    "tube": thin-wall circular tube of radius r_frac * chord (as before; a round tube cannot be as deep as the airfoil).
    "box": two caps separated by depth_frac * tc * chord carry all bending (I = 2 A_cap (h/2)^2, sigma = M h / (2 I)),
           plus web_frac of the cap mass for shear webs and joints; width_frac * chord sets the torsion box.
    m_wing is the structural wing mass used for inertia relief.
    """
    half = b / 2.0
    y = np.linspace(0.0, half, N)
    c_root = 2.0 * S / (b * (1.0 + taper))
    chord = c_root * (1.0 - (1.0 - taper) * y / half)
    L = n_load * m * g
    wL = (4.0 * L / (PI * b)) * np.sqrt(np.clip(1.0 - (2.0 * y / b) ** 2, 0, None))
    wI = n_load * g * m_wing / b * np.ones_like(y)
    q = wL - wI
    dy = y[1] - y[0]
    shear = np.zeros(N)
    for i in range(N - 2, -1, -1):
        shear[i] = shear[i + 1] + 0.5 * (q[i] + q[i + 1]) * dy
    M = np.zeros(N)
    for i in range(N - 2, -1, -1):
        M[i] = M[i + 1] + 0.5 * (shear[i] + shear[i + 1]) * dy
    sigma = strain_limit * E
    if spar_type == "box":
        h = depth_frac * tc * chord
        A_cap = np.maximum(np.abs(M) / (sigma * h), t_min * 0.05 * chord)      # minimum gauge: t_min over 5% chord
        EI = E * 2.0 * A_cap * (h / 2.0) ** 2
        w = width_frac * chord
        t_cap = A_cap / (0.5 * w)
        t_web = np.maximum(0.5 * t_cap, t_min)
        GJ = G * 4.0 * (w * h) ** 2 / (2.0 * w / t_cap + 2.0 * h / t_web)
        mass_per_len = rho_mat * 2.0 * A_cap * (1.0 + web_frac)
        strain = np.abs(M) * (h / 2.0) / EI * E / E
        bound = float(np.mean(A_cap <= t_min * 0.05 * chord * 1.0001))
        depth = h
        t_out = t_cap
        r_out = h / 2.0
    else:
        r = r_frac * chord
        t = np.maximum(t_min, np.abs(M) / (PI * r ** 2 * sigma))
        I = PI * r ** 3 * t
        EI = E * I
        GJ = G * 2.0 * PI * r ** 3 * t
        mass_per_len = rho_mat * 2.0 * PI * r * t
        strain = np.abs(M) / (PI * r ** 2 * t) / E
        bound = float(np.mean(t <= t_min * 1.0001))
        depth = 2.0 * r; t_out = t; r_out = r
    kappa = M / EI
    slope = np.zeros(N); defl = np.zeros(N)
    for i in range(1, N):
        slope[i] = slope[i - 1] + 0.5 * (kappa[i] + kappa[i - 1]) * dy
        defl[i] = defl[i - 1] + 0.5 * (slope[i] + slope[i - 1]) * dy
    tr = getattr(np, "trapezoid", None) or np.trapz
    mass = 2.0 * float(tr(mass_per_len, y))
    if spar_type == "box":
        strain = np.abs(M) * (depth / 2.0) / EI
    return SparResult(y, chord, M, t_out, r_out, defl, mass, float(defl[-1]), float(defl[-1] / b),
                      float(strain.max()), bound > 0.5, float(M[0]), EI, GJ, depth, spar_type)
