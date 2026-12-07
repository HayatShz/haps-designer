import math
import pytest
from haps.core.isa import isa
from haps.core.solar import solar_day
from haps.core.closure import closure, solve_cubic, FEAS_LIMIT
from haps.core.presets import sky_sailor, workbook_case_b, shampo
from haps.core.design import evaluate
from haps.core.sweep import sweep, sensitivity
from haps.core.records import Study


def test_isa_sea_level_and_17km():
    a = isa(0)
    assert a.T == pytest.approx(288.15) and a.p == pytest.approx(101325, rel=1e-4) and a.rho == pytest.approx(1.225, rel=1e-3)
    assert isa(17000).rho == pytest.approx(0.1417, rel=5e-3)


def test_cubic_root_satisfies_equation():
    a12, a13 = 0.08, 0.3
    z = solve_cubic(a12, a13)
    assert z * z - a12 * z ** 3 - a13 == pytest.approx(0, abs=1e-9)
    assert z <= 2 / (3 * a12)


def test_infeasible_when_limit_exceeded():
    s = shampo(); s.config.b = 20.0
    r = closure(s)
    assert not r.feasible and r.feas_value > FEAS_LIMIT


def test_workbook_case_b():
    r = closure(workbook_case_b())
    assert r.m_total == pytest.approx(200.19, rel=1e-4)


def test_sky_sailor():
    r = closure(sky_sailor())
    assert r.m_total == pytest.approx(2.537, rel=0.02)


def test_shampo_loose_band():
    r = closure(shampo())
    assert 1000 < r.m_total < 1035 and 0.9 < r.area_ratio < 1.0


def test_mass_monotonic_in_payload():
    s = shampo(); m0 = closure(s).m_total
    s.mission.payload_mass += 20
    assert closure(s).m_total > m0


def test_weight_balance_closes():
    r = closure(shampo())
    parts = r.m_airframe + r.m_cells + r.m_mppt + r.m_storage + r.m_prop + r.m_fixed
    assert parts == pytest.approx(r.m_total, rel=1e-3)


def test_json_roundtrip():
    s = shampo()
    assert Study.from_json(s.to_json()).to_dict() == s.to_dict()


def test_evaluate_flags_and_sweep():
    d = evaluate(workbook_case_b())
    assert any("above 1" in w for w in d.warnings)
    s = shampo()
    res = sweep(s, [60, 73, 90], [20, 28])
    assert res.feasible.any()
    rows = sensitivity(s)
    assert rows[0]["swing"] >= rows[-1]["swing"]


# ---------------- new stages
def test_cost_matches_workbook_costs_sheet():
    from haps.core.cost import CostInputs, cost
    r = cost(CostInputs(W_struct_lb=163.8753, V_max_kt=48.702, m_batt_lb=153.8037, m_mppt_lb=7.5832, area_ft2=388.4701))
    assert r["1986"]["rdte_total"] == pytest.approx(5132266.7, rel=1e-4)
    assert r["1970"]["rdte_total"] == pytest.approx(3092313.4, rel=1e-4)
    assert r["1986"]["acq_total"] == pytest.approx(47522842.1, rel=1e-4)
    assert r["1986"]["unit_cost_with_rdte"] == pytest.approx(577873.8, rel=1e-4)


def test_takeoff_matches_workbook():
    from haps.core.takeoff import takeoff_landing
    lb, ft = 0.45359237, 0.3048
    t = takeoff_landing(441.3335 * lb, 388.4701 * ft ** 2, 0.002377 * 515.3788, 1.7, 1.7, 0.04820062, 0.02318979, 0.0698006,
                        0.02412367, 6490.546 * 1.355818, 0.95 * 0.85)
    assert t.s_takeoff / ft == pytest.approx(344.8, rel=2e-3)
    assert t.s_landing / ft == pytest.approx(1095.8, rel=3e-3)


def test_beam_modes_match_closed_form():
    import numpy as np
    from haps.core.flutter import bending_mode, torsion_mode
    y = np.linspace(0, 10, 200)
    assert bending_mode(y, np.full_like(y, 2e5), np.full_like(y, 5.0))[0] == pytest.approx(1.8751 ** 2 * math.sqrt(2e5 / (5 * 10 ** 4)), rel=1e-4)
    assert torsion_mode(y, np.full_like(y, 3e5), np.full_like(y, 2.0))[0] == pytest.approx(math.pi / 20 * math.sqrt(3e5 / 2.0), rel=1e-4)


def test_flutter_divergence_and_decoupled_limit():
    import numpy as np
    from haps.core.flutter import Section, divergence_speed, flutter_speed, _eom
    rho = 0.1
    dec = Section(m=2, I_ea=0.2, b=0.5, a=-0.5, x_cg=0.0, K_h=200, K_a=180)      # EA at AC, CG on EA: no coupling
    assert flutter_speed(dec, rho)[0] == float("inf") and divergence_speed(dec, rho) == float("inf")
    sec = Section(m=2, I_ea=0.2, b=0.5, a=-0.2, x_cg=0.05, K_h=200, K_a=180)
    vd = divergence_speed(sec, rho)
    d1 = np.linalg.det(_eom(sec, rho, vd * 0.99)[2]); d2 = np.linalg.det(_eom(sec, rho, vd * 1.01)[2])
    assert d1 > 0 > d2                                                           # stiffness matrix singular at V_div


def test_box_spar_lighter_than_tube_and_strain_at_limit():
    from haps.core.structure import spar_model
    kw = dict(b=73, S=190, m=1000, m_wing=300, n_load=3, taper=0.5, E=100e9, rho_mat=1600, strain_limit=1e-3, r_frac=0.04, t_min=5e-4)
    box = spar_model(spar_type="box", **kw); tube = spar_model(spar_type="tube", **kw)
    assert box.spar_mass < tube.spar_mass and box.max_strain == pytest.approx(1e-3, rel=0.02)


def test_energy_margin_closes_simulation():
    from haps.core.design import size_to_simulation
    mg, d = size_to_simulation(shampo())
    assert mg is not None and mg > 1.0 and d.mission.soc_min >= d.mission.soc_floor - 2e-3


def test_new_outputs_present():
    d = evaluate(shampo())
    assert d.aeroelastic and d.takeoff and d.cost and d.certification
    assert shampo().to_dict() == Study.from_json(shampo().to_json()).to_dict()
