"""Stage 9: propulsion relations (propeller, brushless motor, total power, mass constants)."""
from __future__ import annotations

import math

# kg per kW by launch method (Noth Table 3.4 as given in the Encyclopedia)
PROP_MASS_KG_PER_KW = {"maximum power": 0.80, "normal take-off": 1.21, "hand launch": 8.0}


def propeller_efficiency(T: float, V: float, torque: float, omega: float) -> float:
    """eta = T V / (M omega)."""
    return T * V / (torque * omega)


def motor_efficiency(i0: float, R_m: float, U_m: float, n: float, K_v: float) -> float:
    """Dantsker first-order motor efficiency.

    eta = (1 - i0 R_m / (U_m - n/K_v)) * (1 - n / (K_v U_m)); n rotational speed (rpm), K_v rpm/V.
    """
    back_emf = n / K_v
    if U_m - back_emf <= 0:
        raise ValueError("motor speed exceeds no-load speed for this voltage")
    return (1.0 - i0 * R_m / (U_m - back_emf)) * (1.0 - n / (K_v * U_m))


def total_power(rho: float, S: float, CD0: float, e: float, AR: float, m: float, v: float,
                eta_prop: float, eta_motor: float, n_load: float = 1.0, g: float = 9.81) -> float:
    """Dantsker cruise power P = (Kp v^3 + Ki n^2 / v) / (eta_prop eta_motor)."""
    K = 1.0 / (math.pi * e * AR)
    Kp = 0.5 * rho * S * CD0
    Ki = 2.0 * K * (m * g) ** 2 / (rho * S)
    return (Kp * v ** 3 + Ki * n_load ** 2 / v) / (eta_prop * eta_motor)


def tip_mach(rpm: float, radius: float, V: float, a: float) -> float:
    """Helical tip Mach number."""
    omega = rpm * 2.0 * math.pi / 60.0
    return math.sqrt((omega * radius) ** 2 + V ** 2) / a


def propulsion_mass(P_max_w: float, launch: str = "maximum power") -> float:
    """Motor + controller + gearbox + propeller mass from the largest power case (kg)."""
    return PROP_MASS_KG_PER_KW[launch] * P_max_w / 1000.0
