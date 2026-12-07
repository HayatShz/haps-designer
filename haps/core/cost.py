"""Stage 11.1: DAPCA IV parametric cost (RAND), as implemented in the project workbook COSTS sheet.

Two coefficient sets (1970 and 1986 bases) are kept, exactly as the workbook has them. Hours are priced at
wrap rates for the chosen year (linear fits from the workbook). The CER model dates from 1970/1986 and was built
for conventional aircraft: use it to COMPARE configurations, and re-base (escalation) before quoting money.
Inputs are in the workbook's units (lb, knots, ft2) so the port can be checked cell by cell.
"""
from __future__ import annotations
from dataclasses import dataclass

LB_PER_KG = 2.2046226218
KT_PER_MS = 1.9438444924
FT2_PER_M2 = 10.763910417

CPI = dict(c70_98=4.2, c86_98=1.49, c98_08=1.3)
FUDGE = 20.0   # % fudge factor used on every line in the workbook (composite airframe)


@dataclass
class CostInputs:
    W_struct_lb: float
    V_max_kt: float
    m_batt_lb: float
    m_mppt_lb: float
    area_ft2: float
    n_dev: int = 2
    n_prod: int = 100
    rate_dev: float = 0.08           # aircraft per month
    rate_prod: float = 1.0
    year: int = 2008
    n_motors: int = 4
    cost_per_motor: float = 200.0
    cell_usd_per_ft2: float = 144 * 2.5 / 36   # $2.5 per 6x6 in cell, as in the workbook
    battery_usd_per_lb: float = 215.0
    mppt_usd_per_lb: float = 80.0
    avionics_usd: float = 250000.0
    profit_pct: float = 10.0
    fudge_dev_pct: float = FUDGE
    fudge_prod_pct: float = FUDGE
    escalation: float = 1.0          # user re-basing multiplier applied to the totals


def inputs_from_design(d, n_prod=100, n_dev=2, year=2008, escalation=1.0, **kw) -> CostInputs:
    cl, t = d.cl, d.study.technology
    return CostInputs(W_struct_lb=cl.m_airframe * LB_PER_KG, V_max_kt=2.0 * cl.V * KT_PER_MS,
                      m_batt_lb=cl.m_storage * LB_PER_KG, m_mppt_lb=cl.m_mppt * LB_PER_KG,
                      area_ft2=cl.S * FT2_PER_M2, n_dev=n_dev, n_prod=n_prod, year=year,
                      n_motors=int(d.study.config.n_motors), escalation=escalation, **kw)


def wrap_rates(year):
    return dict(eng=-5058 + 2.576 * year, tool=-5666 + 2.883 * year, mfg=-4552 + 2.316 * year, qc=-5112 + 2.6 * year)


def _basis(c: CostInputs, which: str, rr: dict):
    Ws, V, nd, npd = c.W_struct_lb, c.V_max_kt, c.n_dev, c.n_prod
    fd, fp = 1 + c.fudge_dev_pct / 100, 1 + c.fudge_prod_pct / 100
    cp = CPI
    if which == "1970":
        he = lambda n, f: 0.027 * Ws ** 0.791 * V ** 1.526 * n ** 0.183 * f
        dev = 0.00549 * Ws ** 0.873 * V ** 1.89 * nd ** 0.346 * fd * cp["c70_98"] * cp["c98_08"]
        hml = lambda n, f: 20.348 * Ws ** 0.74 * V ** 0.543 * n ** 0.524 * f
        mm = lambda n, f: 18.47 * Ws ** 0.689 * V ** 0.624 * n ** 0.792 * f * cp["c70_98"] * cp["c98_08"]
        ht = lambda n, r, f: 2.79 * Ws ** 0.764 * V ** 0.899 * n ** 0.178 * r ** 0.066 * f
        ft = 0.000714 * Ws ** 1.16 * V ** 1.371 * nd ** 1.281 * fd * cp["c70_98"] * cp["c98_08"]
    else:
        he = lambda n, f: 4.86 * Ws ** 0.777 * V ** 0.894 * n ** 0.163 * f
        dev = 45.42 * Ws ** 0.63 * V ** 1.3 * fd * cp["c86_98"] * cp["c98_08"]
        hml = lambda n, f: 7.37 * Ws ** 0.82 * V ** 0.484 * n ** 0.641 * f
        mm = lambda n, f: 11 * Ws ** 0.921 * V ** 0.621 * n ** 0.799 * f * cp["c86_98"] * cp["c98_08"]
        ht = lambda n, r, f: 5.99 * Ws ** 0.777 * V ** 0.696 * n ** 0.263 * f
        ft = 1243.03 * Ws ** 0.325 * V ** 0.822 * nd ** 1.21 * fd * cp["c86_98"] * cp["c98_08"]
    # RDT&E
    he_d = he(nd, fd); hml_d = hml(nd, fd); ht_d = ht(nd, c.rate_dev, fd)
    sol_unit = (c.n_motors * c.cost_per_motor + c.area_ft2 * c.cell_usd_per_ft2 + c.battery_usd_per_lb * c.m_batt_lb
                + c.mppt_usd_per_lb * c.m_mppt_lb)
    rd = dict(engineering=he_d * rr["eng"], development_support=dev, mfg_labour=hml_d * rr["mfg"], mfg_materials=mm(nd, fd),
              tooling=ht_d * rr["tool"], quality_control=0.13 * hml_d * rr["qc"], flight_test=ft,
              solar_equipment=sol_unit * nd, avionics=c.avionics_usd * nd)
    rd_sub = sum(rd.values()); rd_profit = rd_sub * c.profit_pct / 100
    # Acquisition (production run)
    hml_p = hml(npd, fp)
    ac = dict(engineering=he(npd, fp) * rr["eng"], mfg_labour=hml_p * rr["mfg"], mfg_materials=mm(npd, fp),
              tooling=ht(npd, c.rate_prod, fp) * rr["tool"], quality_control=0.13 * hml_p * fp * rr["qc"],
              solar_equipment=sol_unit * npd, avionics=c.avionics_usd * npd)
    ac_sub = sum(ac.values()); ac_profit = ac_sub * c.profit_pct / 100
    unit_marginal = (ac_sub + ac_profit) / npd
    unit_with_rdte = unit_marginal + (rd_sub + rd_profit) / (npd / 2.0)    # workbook amortises RDT&E over N_P/2
    return dict(rdte=rd, rdte_total=rd_sub + rd_profit, acq=ac, acq_total=ac_sub + ac_profit,
                unit_cost_production=unit_marginal, unit_cost_with_rdte=unit_with_rdte,
                total_programme=(rd_sub + rd_profit) + (ac_sub + ac_profit), solar_equipment_per_unit=sol_unit)


def cost(c: CostInputs) -> dict:
    rr = wrap_rates(c.year); out = {}
    for which in ("1970", "1986"):
        b = _basis(c, which, rr)
        k = c.escalation
        for key in ("rdte_total", "acq_total", "unit_cost_production", "unit_cost_with_rdte", "total_programme"):
            b[key] *= k
        out[which] = b
    out["wrap_rates"] = rr
    return out
