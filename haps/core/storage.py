"""Stage 5: regenerative fuel cell relations (hydrogen use, tank volume)."""
from __future__ import annotations

LHV_H2_J_PER_KG_FACTOR = 1.158e8   # J/kg per unit efficiency in the doc's relation
R_H2 = 4124.0                       # J/(kg K)


def h2_mass_flow(power_w: float, eta_fc: float) -> float:
    """Hydrogen mass flow kg/s for a fuel-cell electrical power: P / (1.158e8 eta_FC)."""
    return power_w / (LHV_H2_J_PER_KG_FACTOR * eta_fc)


def h2_mass(power_w: float, eta_fc: float, hours: float) -> float:
    return h2_mass_flow(power_w, eta_fc) * hours * 3600.0


def o2_mass(h2_kg: float) -> float:
    """Oxygen in the closed loop: eight times the hydrogen mass (water stoichiometry)."""
    return 8.0 * h2_kg


def tank_volume(mass_kg: float, pressure_pa: float, temperature_k: float = 288.15, R: float = R_H2) -> float:
    """Ideal-gas volume P V = m R T for stored gas (m3)."""
    return mass_kg * R * temperature_k / pressure_pa


def cell_voltage(eta_fc: float) -> float:
    return 1.2 * eta_fc


def area_penalty_battery_to_rfc(t_night_over_day: float, eta_rfc: float, eta_batt_rt: float = 0.9) -> float:
    """Stage 5.4: factor on required cell area when replacing a battery round trip by an RFC."""
    return (1 + t_night_over_day / eta_rfc) / (1 + t_night_over_day / eta_batt_rt)
