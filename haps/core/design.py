"""Orchestrator: evaluate a Study through every implemented stage and apply the Stage 6.2 constraints."""
from __future__ import annotations

from dataclasses import dataclass, field
import math

from .aero import lift_slope_3d
from .closure import Closure, closure, FEAS_LIMIT
from .environment import Environment, environment
from .isa import reynolds, isa
from .mission import MissionTrace, mission_sim
from .phases import Climb, climb
from .records import Study
from .stability import Stability, analyse as stability_analyse
from .flutter import Aeroelastic, screen as aeroelastic_screen
from .cost import cost as cost_model, inputs_from_design
from .takeoff import TakeoffLanding, takeoff_landing
from .ops import battery_heater, certification_screen
from .structure import (Envelope, SparResult, flight_envelope, gust_load_increment, spar_model)

PASS, FAIL, NOT_EVAL = "pass", "fail", "not evaluated"


@dataclass
class Constraint:
    name: str
    value: float | None
    limit: float | None
    op: str                      # "<=" or ">="
    status: str
    source: str
    note: str = ""


@dataclass
class Design:
    study: Study
    env: Environment
    cl: Closure
    derived: dict = field(default_factory=dict)
    envelope: Envelope | None = None
    spar: SparResult | None = None
    stability: Stability | None = None
    climb: Climb | None = None
    mission: MissionTrace | None = None
    aeroelastic: Aeroelastic | None = None
    takeoff: TakeoffLanding | None = None
    cost: dict | None = None
    thermal: dict | None = None
    certification: tuple | None = None
    constraints: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        return self.cl.feasible and all(c.status != FAIL for c in self.constraints)


def _chk(name, value, limit, op, source, note=""):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return Constraint(name, None, limit, op, NOT_EVAL, source, note or "no value")
    ok = value <= limit if op == "<=" else value >= limit
    return Constraint(name, float(value), limit, op, PASS if ok else FAIL, source, note)


def evaluate(study: Study, with_mission: bool = True, with_structure: bool = True) -> Design:
    m, t, c = study.mission, study.technology, study.config
    env = environment(m)
    cl = closure(study, env=env)
    d = Design(study=study, env=env, cl=cl)
    if not cl.feasible:
        d.warnings.append("No feasible weight balance: a12^2 a13 = %.4f exceeds 4/27 = %.4f. Increase span, cut "
                          "payload or power, or improve technology." % (cl.feas_value, FEAS_LIMIT))
        d.constraints.append(_chk("Weight-balance feasibility (a12^2 a13)", cl.feas_value, FEAS_LIMIT, "<=", "Noth"))
        return d

    S, V = cl.S, cl.V
    chord = S / c.b
    atm = isa(m.altitude_m)
    Re = reynolds(env.rho, V, chord, atm.mu)
    CLa = lift_slope_3d(c.AR, t.e)
    d.derived = dict(S=S, chord=chord, Re=Re, V=V, mach=V / env.a, wing_loading=cl.m_total * t.g / S,
                     power_loading=cl.P_elec_total / cl.m_total, L_over_D=c.CL / cl.CD, CD=cl.CD,
                     cd_over_cl15=cl.cd_over_cl15, CL_alpha=CLa, V_stall=None, solar_fraction=cl.m_cells / cl.m_total,
                     storage_fraction=cl.m_storage / cl.m_total, airframe_fraction=cl.m_airframe / cl.m_total,
                     eta_total=1.0 / cl.a["a1"], daily_energy_wh_m2=env.daily_energy_wh_m2)

    d.envelope = flight_envelope(cl.m_total, S, env.rho, c.CL_max, V, c.n_limit, t.g)
    d.derived["V_stall"] = d.envelope.V_stall
    gust_dn = gust_load_increment(env.rho, V, c.U_gust, CLa, cl.m_total * t.g / S, chord, t.g)
    d.derived["gust_dn"] = gust_dn
    d.derived["n_gust"] = 1.0 + gust_dn

    d.stability = stability_analyse(S, c.b, c.AR, t.e, c.V_H, c.V_V, c.l_tail_frac, c.cg_frac, c.tail_AR, c.layout)

    if with_structure:
        m_wing = c.wing_share * cl.m_airframe
        n_design = max(c.n_limit, d.derived["n_gust"])
        d.spar = spar_model(c.b, S, cl.m_total, m_wing, n_design, c.taper, c.E_spar, c.rho_spar, c.strain_limit,
                            c.spar_radius_frac, c.t_min, t.g, spar_type=c.spar_type, tc=c.tc, depth_frac=c.spar_depth_frac,
                            width_frac=c.spar_width_frac, web_frac=c.web_frac, G=c.G_spar)
        d.derived.update(spar_mass=d.spar.spar_mass, tip_deflection=d.spar.tip_deflection,
                         tip_deflection_over_span=d.spar.tip_deflection_over_span, spar_to_airframe=d.spar.spar_mass / cl.m_airframe,
                         wing_mass_budget=m_wing)
        try:
            d.aeroelastic = aeroelastic_screen(d.spar, d.spar.chord, m_wing, env.rho, CLa, V, c)
            d.derived.update(f_bend_hz=d.aeroelastic.f_bend_hz, f_tors_hz=d.aeroelastic.f_tors_hz,
                             V_flutter=d.aeroelastic.V_flutter, V_divergence=d.aeroelastic.V_div)
        except Exception as ex:
            d.warnings.append("Aeroelastic screening failed: %s" % ex)

    P_max = c.installed_power_factor * cl.P_elec_total
    d.climb = climb(cl.m_total, cl.P_lev, env.rho, 1.0 / cl.a["a1"], P_max, m.altitude_m, t.g)
    d.derived.update(climb_time_h=d.climb.time_s / 3600.0, climb_ceiling_m=d.climb.ceiling_m)

    # ---- ground operations, thermal, certification, cost
    P_av = c.installed_power_factor * cl.P_elec_total * (1.0 / cl.a["a1"])
    cd0_to = t.cd_af + t.cd_par + c.cd_gear_to; cd0_ld = t.cd_af + t.cd_par + c.cd_land_add
    k_ind = 1.0 / (math.pi * t.e * c.AR)
    sl = isa(0.0)
    d.takeoff = takeoff_landing(cl.m_total, S, sl.rho, c.CL_max, c.CL_max, cd0_to, k_ind, cd0_ld, k_ind, P_av, 0.95 * 0.85,
                                mu_roll=c.mu_roll, mu_brake=c.mu_brake, g=t.g)
    d.derived.update(takeoff_m=d.takeoff.s_takeoff, landing_m=d.takeoff.s_landing)
    if t.storage == "battery":
        d.thermal = battery_heater(cl.m_storage, atm.T, c.batt_T_min_K, c.insul_k, c.insul_t, c.pack_density)
        d.derived["heater_estimate_w"] = d.thermal["heater_w"]
    d.certification = certification_screen(cl.m_total, c.b, V, cl.m_total * t.g / S, m.altitude_m)
    try:
        d.cost = cost_model(inputs_from_design(d))
        d.derived.update(unit_cost_usd=d.cost["1986"]["unit_cost_with_rdte"], rdte_usd=d.cost["1986"]["rdte_total"])
    except Exception as ex:
        d.warnings.append("Cost model failed: %s" % ex)

    if with_mission:
        floor = (1.0 - t.dod) if t.dod < 1.0 else 0.0
        d.mission = mission_sim(study, cl, env, soc_floor=floor)

    # ---- constraints (Stage 6.2)
    d.constraints.append(_chk("Weight-balance feasibility (a12^2 a13)", cl.feas_value, FEAS_LIMIT, "<=", "Noth"))
    d.constraints.append(_chk("Solar area ratio A_sc / S", cl.area_ratio, 1.0, "<=", "Noth, workbook"))
    if d.mission is not None:
        d.constraints.append(_chk("State of charge at dawn", d.mission.soc_dawn, d.mission.soc_floor, ">=", "Hwang, DLR",
                                  "depth of discharge 1.0 sizes storage with no reserve (floor 0); set it below 1 for a reserve"))
        d.constraints.append(_chk("Energy neutral over 24 h (end - start SOC)", d.mission.soc_end - d.mission.soc_start,
                                  -0.005, ">=", "DLR mission simulation"))
        d.constraints.append(_chk("Peak solar power / load", float(d.mission.p_solar.max()) / d.mission.p_load, 1.0, ">=", "Hwang"))
    d.constraints.append(_chk("Lift margin CL / CL_max", c.CL / c.CL_max, 0.8, "<=", "Hwang (CL margin)"))
    d.constraints.append(_chk("Station keeping margin (V - wind) m/s", V - m.wind_design_ms, 0.0, ">=", "Cestino",
                              "design wind %.1f m/s" % m.wind_design_ms))
    if d.spar is not None:
        d.constraints.append(_chk("Spar mass / wing mass budget", d.spar.spar_mass / (c.wing_share * cl.m_airframe), 1.0, "<=",
                                  "Stage 7 screening", "spar-only model against the fitted airframe"))
        d.constraints.append(_chk("Strain at limit load", d.spar.max_strain, c.strain_limit * 1.001, "<=", "Cestino 1000 ue"))
    if d.aeroelastic is not None:
        ae = d.aeroelastic
        d.constraints.append(_chk("Flutter / divergence speed over dive speed (screening)", ae.ratio, c.flutter_margin, ">=",
                                  "Cestino, Colas", "typical section at 70%% span, C(k)=1; V_flutter %.1f, V_div %.1f, V_dive %.1f m/s"
                                  % (ae.V_flutter, ae.V_div, ae.V_dive)))
    else:
        d.constraints.append(Constraint("Flutter speed >= 1.2 V_dive", None, None, ">=", NOT_EVAL, "Cestino, Colas", "needs the structure model"))
    if c.launch == "ground roll":
        d.constraints.append(_chk("Take-off distance to 15 m obstacle (m)", d.takeoff.s_takeoff, 1000.0, "<=", "Cestino 804 m",
                                  "limit is a placeholder runway length; set your own"))
    d.constraints.append(_chk("Static margin (fraction of MAC)", d.stability.static_margin, 0.05, ">=", "Cestino 9-10%"))
    d.constraints.append(_chk("Climb to operating altitude is possible (ceiling m)", d.climb.ceiling_m, m.altitude_m * 0.999,
                              ">=", "Stage 10.2", "installed power factor %.1f" % c.installed_power_factor))

    # ---- warnings
    if t.e > 1.0:
        d.warnings.append("Span efficiency e = %.3f is above 1, which is not physical for a planar wing." % t.e)
    if c.CL > c.CL_max:
        d.warnings.append("Cruise CL exceeds CL_max.")
    if env.source == "manual":
        d.warnings.append("Environment uses manual values, not the Stage 1 model.")
    if c.launch == "hand launch" and False: pass
    if d.mission is not None and not d.mission.passes:
        d.warnings.append("Mission simulation does not close: the sinusoidal sizing leaves no storage reserve or the "
                          "irradiance profile differs from the sinusoid.")
    return d


def size_to_simulation(study: Study, step: float = 0.005, max_margin: float = 2.0) -> tuple:
    """Smallest energy_margin (stepping up from the study's value) for which the 24 h simulation passes: energy neutral
    and state of charge never below the floor. Returns (margin, design), or (None, design at the start margin) when the
    weight balance stops closing before any margin passes."""
    m0 = study.technology.energy_margin
    first = None; mg = m0
    while mg <= max_margin + 1e-9:
        s = study.copy(); s.technology.energy_margin = mg
        dd = evaluate(s, with_structure=False)
        if first is None: first = dd
        if not dd.cl.feasible: break
        mi = dd.mission
        if mi is not None and mi.soc_min >= mi.soc_floor - 1e-3 and mi.soc_end >= mi.soc_start - 0.005:
            return mg, dd
        mg += step
    return None, first
