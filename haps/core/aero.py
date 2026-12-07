"""Stage 2: aerodynamics. Drag polar, endurance parameter, speed, Reynolds number.

An optional airfoil surrogate (NeuralFoil via AeroSandbox) supplies CD_af and the lift-curve
slope for a named airfoil at the design Reynolds number. NeuralFoil is a trained approximation
of XFOIL, so use it for screening and confirm the chosen airfoil with a 2D solver.
"""
from __future__ import annotations

import math
from functools import lru_cache

PI = math.pi


def drag_coefficient(CL: float, AR: float, cd_af: float, cd_par: float, e: float) -> float:
    """CD = CD_af + CL^2/(pi e AR) + CD_par  (Noth)."""
    return cd_af + cd_par + CL * CL / (PI * e * AR)


def endurance_parameter(CL: float, AR: float, cd_af: float, cd_par: float, e: float) -> float:
    """CD / CL^1.5 : the quantity that sets level-flight power."""
    return drag_coefficient(CL, AR, cd_af, cd_par, e) / CL ** 1.5


def cl_optimal(AR: float, cd0: float, e: float) -> float:
    """CL for minimum power: sqrt(3 CD0 pi e AR)."""
    return math.sqrt(3.0 * cd0 * PI * e * AR)


def lift_speed(m: float, S: float, CL: float, rho: float, g: float = 9.81) -> float:
    """Level flight speed V = sqrt(2 m g / (rho S CL))."""
    return math.sqrt(2.0 * m * g / (rho * S * CL))


def lift_slope_3d(AR: float, e: float = 0.95, a2d: float = 2.0 * PI) -> float:
    """Finite-wing lift-curve slope (per rad) from a lifting-line correction."""
    return a2d / (1.0 + a2d / (PI * e * AR))


def mean_chord(b: float, AR: float) -> float:
    return b / AR


@lru_cache(maxsize=256)
def airfoil_point(airfoil: str, CL: float, Re: float) -> dict:
    """CD_af, alpha and CL_max for a named airfoil via NeuralFoil. Raises ImportError if absent.

    The result is cached on rounded inputs so the live GUI stays responsive.
    """
    import numpy as np
    import aerosandbox as asb
    import neuralfoil as nf

    af = asb.Airfoil(airfoil)
    alphas = np.linspace(-4, 16, 41)
    r = nf.get_aero_from_airfoil(airfoil=af, alpha=alphas, Re=Re, model_size="large")
    CLs = np.ravel(r["CL"])
    CDs = np.ravel(r["CD"])
    conf = np.ravel(r["analysis_confidence"])
    clmax = float(CLs.max())
    if CL > clmax:
        raise ValueError(f"CL {CL:.2f} exceeds {airfoil} CL_max {clmax:.2f} at Re {Re:.0f}")
    i = int(np.argmin(np.abs(CLs - CL)))
    # use the attached-flow branch (below the CL peak)
    imax = int(np.argmax(CLs))
    j = int(np.argmin(np.abs(CLs[: imax + 1] - CL)))
    slope = float(np.polyfit(np.radians(alphas[:imax + 1][CLs[:imax + 1] < 0.9 * clmax]),
                             CLs[:imax + 1][CLs[:imax + 1] < 0.9 * clmax], 1)[0])
    return dict(airfoil=airfoil, Re=Re, CL=float(CLs[j]), cd_af=float(CDs[j]), alpha_deg=float(alphas[j]),
                cl_max=clmax, a2d=slope, confidence=float(conf[j]))


def polar(airfoil: str, Re: float, alphas=None) -> dict:
    """Full 2D polar (arrays) for plotting."""
    import numpy as np
    import aerosandbox as asb
    import neuralfoil as nf
    a = np.linspace(-6, 18, 49) if alphas is None else np.asarray(alphas, float)
    r = nf.get_aero_from_airfoil(airfoil=asb.Airfoil(airfoil), alpha=a, Re=Re, model_size="large")
    return dict(alpha=a, CL=np.ravel(r["CL"]), CD=np.ravel(r["CD"]), CM=np.ravel(r["CM"]),
                confidence=np.ravel(r["analysis_confidence"]))
