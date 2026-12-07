"""Versioned design records (Stage 0 data model).

Every field carries metadata (label, unit, range, source, group) so the GUI can build its
parameter editors automatically and every constant keeps its provenance.
All values are SI; times in hours for inputs unless the unit says otherwise.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field, fields, asdict, replace
from typing import Any

SCHEMA_VERSION = 1


def P(default, label, unit="", lo=None, hi=None, step=None, src="", group="", dec=4, choices=None):
    """A parameter with metadata for the GUI and for provenance."""
    return field(default=default, metadata=dict(label=label, unit=unit, lo=lo, hi=hi, step=step,
                                                src=src, group=group, dec=dec, choices=choices))


@dataclass
class Mission:
    """Stage 0: the seven mission inputs plus the environment source."""
    name: str = P("Untitled HAPS", "Study name", group="Mission")
    altitude_m: float = P(17000.0, "Operating altitude", "m", 0, 30000, 500, "Alsahlani, Cestino", "Mission", 0)
    latitude_deg: float = P(38.0, "Latitude", "deg N", -80, 80, 1, "SHAMPO 38N; workbook RAD 28", "Mission", 2)
    day_of_year: int = P(91, "Design day of year", "day", 1, 365, 1, "Winter solstice n=355 for year-round", "Mission", 0)
    endurance_h: float = P(24.0, "Endurance", "h", 1, 4380, 1, "DLR 30 d, SHAMPO 6 months", "Mission", 0)
    payload_mass: float = P(100.0, "Payload mass", "kg", 0, 1000, 1, "DLR 5 kg to SHAMPO 100-130 kg", "Mission", 2)
    payload_power: float = P(1300.0, "Payload power", "W", 0, 20000, 10, "SHAMPO 1300 W", "Mission", 1)
    avionics_mass: float = P(32.0, "Avionics mass", "kg", 0, 500, 0.5, "Doc assumption (SHAMPO check)", "Mission", 2)
    heater_power: float = P(0.0, "Heater / thermal power", "W", 0, 5000, 5, "Use the thermal estimate (Ground ops tab)", "Mission", 1)
    avionics_power: float = P(325.0, "Avionics power", "W", 0, 5000, 5, "SHAMPO 325 W", "Mission", 1)
    wind_design_ms: float = P(17.1, "Design wind", "m/s", 0, 80, 0.5, "Cestino: 17.1 m/s mean at 18 km, January", "Mission", 1)
    env_source: str = P("model", "Environment source", "", src="model = Stage 1; manual = typed values", group="Mission",
                        choices=["model", "manual"])
    manual_imax: float = P(926.345, "Manual peak irradiance", "W/m2", 100, 1500, 5, "Workbook RAD!M3", "Mission", 2)
    manual_tday_h: float = P(10.25, "Manual day length", "h", 2, 22, 0.05, "Workbook RAD (36900 s)", "Mission", 3)
    manual_rho: float = P(0.0, "Manual air density (0 = ISA)", "kg/m3", 0, 1.3, 0.001, "Workbook 0.77109 at 15000 ft", "Mission", 5)


@dataclass
class Technology:
    """Stages 3 to 5 and 9 constants (Noth's a0..a14 inputs)."""
    g: float = P(9.81, "Gravity used in sizing", "m/s2", 9.7, 9.9, 0.01, "Workbook uses 9.81", "Technology", 3)
    # aerodynamics
    cd_af: float = P(0.0134, "Airfoil profile drag CD_af", "-", 0.003, 0.05, 0.0005, "Cestino 0.0118-0.0134", "Aerodynamics", 5)
    cd_par: float = P(0.0, "Parasite drag CD_par", "-", 0.0, 0.05, 0.0005, "Noth 0.006", "Aerodynamics", 5)
    e: float = P(0.95, "Span efficiency e", "-", 0.5, 1.1, 0.01, "Noth 0.9; Cestino 0.95 (above 1 is flagged)", "Aerodynamics", 3)
    # airframe fit  m_af = k_af * AR^x2 * b^x1
    k_af: float = P(0.0016566, "Airframe constant k_af", "kg/m^x1", 1e-6, 20, 1e-4, "Calibrated to 430 kg at b=73, AR=28", "Structure", 7)
    x1: float = P(3.1, "Airframe span exponent x1", "-", 0.5, 4, 0.01, "Noth 3.1; workbook 1.555", "Structure", 3)
    x2: float = P(-0.25, "Airframe AR exponent x2", "-", -1, 1, 0.01, "Noth -0.25; workbook -0.311", "Structure", 3)
    # solar chain
    k_cell: float = P(0.32, "Cell mass", "kg/m2", 0, 2, 0.01, "Noth 0.32", "Solar", 3)
    k_enc: float = P(0.28, "Encapsulation mass", "kg/m2", 0, 2, 0.01, "Cestino 0.6 total", "Solar", 3)
    k_mppt: float = P(0.00042, "MPPT mass", "kg/W", 0, 0.01, 0.00001, "Noth 0.00042", "Solar", 6)
    eta_sc: float = P(0.21, "Cell efficiency", "-", 0.05, 0.45, 0.005, "Doc HAPS value 0.21", "Solar", 3)
    eta_cbr: float = P(0.95, "Cell-to-bus efficiency", "-", 0.5, 1.0, 0.01, "Noth 0.9", "Solar", 3)
    eta_mppt: float = P(0.97, "MPPT efficiency", "-", 0.5, 1.0, 0.01, "Noth 0.97", "Solar", 3)
    eta_wthr: float = P(1.0, "Weather / margin factor", "-", 0.3, 1.0, 0.01, "Noth 0.7; workbook solar margin 0.8", "Solar", 3)
    # storage
    storage: str = P("rfc", "Storage type", "", src="Stage 5", group="Storage", choices=["battery", "rfc"])
    k_store_wh: float = P(550.0, "Storage specific energy", "Wh/kg", 50, 2000, 10, "Battery 190/265/350; RFC 550", "Storage", 1)
    eta_chrg: float = P(0.95, "Charge efficiency (battery)", "-", 0.5, 1.0, 0.01, "Noth 0.95", "Storage", 3)
    eta_dchrg: float = P(0.95, "Discharge efficiency (battery)", "-", 0.5, 1.0, 0.01, "Noth 0.95", "Storage", 3)
    eta_rfc: float = P(0.60, "RFC round-trip efficiency", "-", 0.3, 0.9, 0.01, "Cestino 55-60%", "Storage", 3)
    energy_margin: float = P(1.0, "Energy margin (storage and solar area)", "-", 1.0, 2.0, 0.01,
                             "1.0 = closed-form sizing; use 'Resize to pass simulation' for the factor that closes the day", "Storage", 3)
    dod: float = P(1.0, "Usable depth of discharge", "-", 0.3, 1.0, 0.05,
                   "1.0 reproduces Noth; 0.8 keeps the 20% floor of Hwang/DLR", "Storage", 3)
    # propulsion chain
    eta_ctrl: float = P(1.0, "Controller efficiency", "-", 0.5, 1.0, 0.01, "Noth 0.95", "Propulsion", 3)
    eta_mot: float = P(0.95, "Motor efficiency", "-", 0.5, 1.0, 0.01, "Cestino 0.95; workbook 0.85", "Propulsion", 3)
    eta_grb: float = P(0.97, "Gearbox efficiency", "-", 0.5, 1.0, 0.01, "Noth 0.97", "Propulsion", 3)
    eta_plr: float = P(0.85, "Propeller efficiency", "-", 0.3, 1.0, 0.01, "Cestino 0.85", "Propulsion", 3)
    eta_bec: float = P(0.95, "Payload/avionics converter efficiency", "-", 0.3, 1.0, 0.01, "Noth 0.65; workbook 0.7", "Propulsion", 3)
    k_prop: float = P(0.0077, "Propulsion mass per power", "kg/W", 0.0003, 0.02, 0.0001, "Noth 0.0008 max power .. 0.008 hand launch", "Propulsion", 5)
    # circular terms used by the workbook (controller mass and power as fractions of the total)
    ctrl_mass_frac: float = P(0.0, "Controller mass / total mass", "-", 0, 0.1, 0.001, "Workbook 0.01", "Propulsion", 4)
    ctrl_power_frac: float = P(0.0, "Controller power / total power", "-", 0, 0.1, 0.001, "Workbook 0.02", "Propulsion", 4)


@dataclass
class Configuration:
    """Design variables and configuration choices."""
    b: float = P(73.0, "Wing span b", "m", 1, 200, 1, "Design variable", "Configuration", 2)
    AR: float = P(28.0, "Aspect ratio AR", "-", 4, 50, 0.5, "Design variable", "Configuration", 2)
    CL: float = P(1.2, "Cruise lift coefficient", "-", 0.3, 1.8, 0.05, "Cestino flies near 1.2", "Configuration", 3)
    CL_max: float = P(1.6, "Maximum lift coefficient", "-", 0.8, 2.5, 0.05, "Assumed; set from airfoil polar", "Configuration", 3)
    taper: float = P(0.5, "Taper ratio", "-", 0.2, 1.0, 0.05, "Bhutta: taper gives endurance gain", "Configuration", 3)
    sweep_deg: float = P(0.0, "Wing sweep (quarter chord)", "deg", 0, 30, 0.5, "Flying wings 5-7 deg", "Configuration", 2)
    dihedral_deg: float = P(2.0, "Dihedral", "deg", -5, 15, 0.5, "", "Configuration", 2)
    layout: str = P("conventional", "Layout", "", src="Stage 8.7", group="Configuration",
                    choices=["conventional", "flying wing"])
    airfoil: str = P("e387", "Airfoil", "", src="Stage 2.4", group="Configuration")
    n_motors: int = P(4, "Number of motors", "-", 1, 16, 1, "SHAMPO 8", "Configuration", 0)
    V_H: float = P(0.5, "Horizontal tail volume V_H", "-", 0.1, 1.2, 0.01, "Handbook 0.4-0.6", "Stability", 3)
    V_V: float = P(0.03, "Vertical tail volume V_V", "-", 0.005, 0.1, 0.005, "Handbook 0.02-0.04", "Stability", 3)
    l_tail_frac: float = P(0.45, "Tail arm / span", "-", 0.15, 0.8, 0.01, "Layout choice", "Stability", 3)
    cg_frac: float = P(0.20, "CG position / MAC", "-", 0.0, 1.0, 0.01, "Layout choice", "Stability", 3)
    tail_AR: float = P(5.0, "Tail aspect ratio", "-", 2, 12, 0.5, "Assumption", "Stability", 2)
    # structure (Stage 7)
    n_limit: float = P(3.0, "Limit load factor", "-", 1.5, 6, 0.1, "JAR-VLA 3; Zephyr-like 3.8", "Structure", 2)
    strain_limit: float = P(1000e-6, "Strain limit", "-", 200e-6, 5000e-6, 100e-6, "Cestino 1000 ue; Romeo 3000 ue", "Structure", 6)
    E_spar: float = P(100e9, "Spar modulus", "Pa", 20e9, 300e9, 5e9, "Carbon fibre 100 GPa (doc)", "Structure", 0)
    rho_spar: float = P(1600.0, "Spar material density", "kg/m3", 800, 8000, 50, "CFRP typical", "Structure", 0)
    spar_type: float = P("box", "Spar type", "-", None, None, None, "Box caps use the airfoil depth; a single tube is far heavier", "Structure", 0, choices=["box", "tube"])
    tc: float = P(0.12, "Airfoil thickness ratio", "-", 0.06, 0.2, 0.01, "Assumption (e387 is about 0.09)", "Structure", 3)
    spar_depth_frac: float = P(0.85, "Spar depth / airfoil depth", "-", 0.3, 0.95, 0.05, "Assumption", "Structure", 2)
    spar_width_frac: float = P(0.35, "Box width / chord", "-", 0.1, 0.6, 0.05, "Assumption", "Structure", 2)
    web_frac: float = P(0.25, "Shear web + joints, fraction of cap mass", "-", 0.0, 1.0, 0.05, "Assumption", "Structure", 2)
    G_spar: float = P(25e9, "Shear modulus (torsion)", "Pa", 2e9, 100e9, 1e9, "Quasi-isotropic CFRP, assumption", "Structure", 0)
    ea_frac: float = P(0.38, "Elastic axis / chord", "-", 0.2, 0.6, 0.01, "Assumption", "Aeroelasticity", 2)
    x_cg_frac: float = P(0.03, "CG behind elastic axis / chord", "-", -0.1, 0.2, 0.01, "Assumption; mass-balance to reduce flutter", "Aeroelasticity", 3)
    r_gyr_frac: float = P(0.25, "Section radius of gyration / chord", "-", 0.1, 0.5, 0.01, "Assumption", "Aeroelasticity", 3)
    V_D_factor: float = P(1.25, "Dive speed / cruise speed", "-", 1.0, 2.0, 0.05, "Assumption", "Aeroelasticity", 2)
    flutter_margin: float = P(1.2, "Flutter speed / dive speed required", "-", 1.0, 2.0, 0.05, "Cestino, Colas", "Aeroelasticity", 2)
    launch: float = P("ground roll", "Launch method", "-", None, None, None, "Hand launch: 8 kg/kW propulsion constant (Noth)", "Ground ops", 0, choices=["ground roll", "hand launch"])
    mu_roll: float = P(0.07, "Rolling friction", "-", 0.01, 0.3, 0.01, "Workbook 0.07", "Ground ops", 3)
    mu_brake: float = P(0.2, "Braking friction", "-", 0.05, 0.8, 0.05, "Workbook 0.2", "Ground ops", 2)
    cd_gear_to: float = P(0.03, "Take-off drag increment (gear, flaps)", "-", 0.0, 0.1, 0.005, "Assumption; workbook CD0 0.048", "Ground ops", 3)
    cd_land_add: float = P(0.05, "Landing drag increment", "-", 0.0, 0.15, 0.005, "Assumption; workbook CD0 0.070", "Ground ops", 3)
    batt_T_min_K: float = P(273.15, "Battery minimum temperature", "K", 240, 300, 1, "Typical Li-ion lower limit", "Thermal", 1)
    insul_k: float = P(0.03, "Insulation conductivity", "W/m/K", 0.005, 0.2, 0.005, "Foam, assumption", "Thermal", 3)
    insul_t: float = P(0.03, "Insulation thickness", "m", 0.005, 0.15, 0.005, "Assumption", "Thermal", 3)
    pack_density: float = P(1500.0, "Battery pack bulk density", "kg/m3", 500, 3000, 50, "Assumption", "Thermal", 0)
    spar_radius_frac: float = P(0.04, "Root spar radius / mean chord", "-", 0.01, 0.15, 0.005, "Geometry assumption", "Structure", 3)
    t_min: float = P(0.0005, "Minimum spar wall", "m", 0.0002, 0.01, 0.0001, "Manufacturing limit (assumption)", "Structure", 4)
    wing_share: float = P(0.73, "Wing share of airframe mass", "-", 0.3, 0.95, 0.01, "Cestino: wing 314 of 430 kg", "Structure", 3)
    U_gust: float = P(5.0, "Design gust velocity U_de", "m/s", 0, 30, 0.5, "Assumption: replace with turbulence data", "Structure", 1)
    installed_power_factor: float = P(2.0, "Installed electrical power / cruise power", "-", 1.0, 6.0, 0.1,
                                      "Assumption: sets climb performance", "Propulsion", 2)


@dataclass
class Study:
    """One reproducible design study: mission + technology + configuration."""
    mission: Mission = field(default_factory=Mission)
    technology: Technology = field(default_factory=Technology)
    config: Configuration = field(default_factory=Configuration)
    notes: str = ""
    schema_version: int = SCHEMA_VERSION

    def copy(self) -> "Study":
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, **kw) -> str:
        return json.dumps(self.to_dict(), indent=2, **kw)

    @staticmethod
    def from_dict(d: dict) -> "Study":
        def build(cls, src):
            names = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in (src or {}).items() if k in names})
        return Study(mission=build(Mission, d.get("mission")), technology=build(Technology, d.get("technology")),
                     config=build(Configuration, d.get("config")), notes=d.get("notes", ""),
                     schema_version=d.get("schema_version", SCHEMA_VERSION))

    @staticmethod
    def from_json(s: str) -> "Study":
        return Study.from_dict(json.loads(s))


def param_fields(rec) -> list:
    """List of (name, metadata) for a record, for the GUI."""
    return [(f.name, dict(f.metadata)) for f in fields(rec)]


def calibrate_k_af(m_airframe: float, b: float, AR: float, x1: float, x2: float) -> float:
    """Airframe constant that reproduces a known airframe mass at (b, AR) (Stage 4.5)."""
    return m_airframe / (AR ** x2 * b ** x1)
