"""Stage 10.5 and 11.2: thermal screening and certification screening (informational, assumption-driven)."""
from __future__ import annotations
import math


def battery_heater(m_batt_kg: float, T_amb_K: float, T_min_K: float, k_ins: float, t_ins: float, pack_density: float,
                   shape_factor: float = 1.5) -> dict:
    """Steady heat leak of an insulated cubic pack: Q = k A dT / t. Radiation and convection at altitude are not
    modelled separately, and the pack's own waste heat is ignored, so this is an upper bound for a sealed box."""
    V = m_batt_kg / pack_density
    A = shape_factor * 6.0 * V ** (2.0 / 3.0)
    dT = max(T_min_K - T_amb_K, 0.0)
    return dict(volume_m3=V, area_m2=A, delta_T=dT, heater_w=k_ins * A * dT / t_ins)


def certification_screen(mtow_kg: float, span_m: float, v_cruise: float, wing_loading_pa: float, altitude_m: float) -> list:
    """Facts that decide which permission route applies. No legal advice: the authority decides."""
    ke_kj = 0.5 * mtow_kg * v_cruise ** 2 / 1000.0
    rows = [
        ("Maximum take-off mass (kg)", "%.1f" % mtow_kg, "Above 25 kg: outside the EASA open category; above 55 lb (25 kg): outside US Part 107"),
        ("Largest dimension (m)", "%.1f" % span_m, "SORA classifies by largest dimension and kinetic energy"),
        ("Kinetic energy at cruise (kJ)", "%.1f" % ke_kj, "Input to the intrinsic ground-risk class"),
        ("Operating altitude (m)", "%.0f" % altitude_m, "Above controlled airspace: needs airspace integration with the regulator"),
        ("Wing loading (N/m2)", "%.1f" % wing_loading_pa, "Very low: sensitive to gusts at low altitude during climb"),
    ]
    flags = []
    if mtow_kg > 25: flags.append("MTOW above 25 kg: specific or certified category needed")
    if altitude_m > 6000: flags.append("Operation above FL200: coordinate with the air traffic authority")
    return rows, flags
