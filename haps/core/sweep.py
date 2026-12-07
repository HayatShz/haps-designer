"""Stage 6: design-space sweep over (b, AR) with constraints, Pareto set and sensitivity."""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .closure import closure, FEAS_LIMIT
from .environment import environment
from .records import Study


@dataclass
class SweepResult:
    b: np.ndarray
    AR: np.ndarray
    mass: np.ndarray          # NaN where no root exists
    area_ratio: np.ndarray
    power: np.ndarray         # total electrical power, W
    V: np.ndarray
    feasible: np.ndarray      # bool: root exists and all constraints pass
    best: tuple | None        # (i_AR, j_b) of the lightest feasible point

    def best_point(self):
        if self.best is None:
            return None
        i, j = self.best
        return dict(b=float(self.b[j]), AR=float(self.AR[i]), mass=float(self.mass[i, j]),
                    area_ratio=float(self.area_ratio[i, j]), power=float(self.power[i, j]), V=float(self.V[i, j]))


def sweep(study: Study, b_values, AR_values, CL: float | None = None, area_limit: float = 1.0,
          wind_ms: float | None = None, cl_margin: float | None = 0.8) -> SweepResult:
    """Run the closure at every (b, AR) and keep the lightest feasible point (Stage 6.1)."""
    env = environment(study.mission)
    b_values = np.asarray(b_values, float)
    AR_values = np.asarray(AR_values, float)
    shape = (len(AR_values), len(b_values))
    mass = np.full(shape, np.nan)
    ar = np.full(shape, np.nan)
    pw = np.full(shape, np.nan)
    V = np.full(shape, np.nan)
    ok = np.zeros(shape, bool)
    CLv = study.config.CL if CL is None else CL
    for i, AR in enumerate(AR_values):
        for j, b in enumerate(b_values):
            r = closure(study, b=b, AR=AR, CL=CLv, env=env)
            if not r.feasible:
                continue
            mass[i, j], ar[i, j], pw[i, j], V[i, j] = r.m_total, r.area_ratio, r.P_elec_total, r.V
            good = r.area_ratio <= area_limit
            if wind_ms is not None:
                good = good and r.V >= wind_ms
            if cl_margin is not None:
                good = good and CLv <= cl_margin * study.config.CL_max
            ok[i, j] = good
    best = None
    if ok.any():
        mm = np.where(ok, mass, np.inf)
        best = np.unravel_index(int(np.argmin(mm)), mm.shape)
    return SweepResult(b_values, AR_values, mass, ar, pw, V, ok, best)


def pareto(result: SweepResult):
    """Non-dominated feasible points for (mass, span, power), all minimised."""
    pts = []
    for i in range(len(result.AR)):
        for j in range(len(result.b)):
            if result.feasible[i, j]:
                pts.append((result.mass[i, j], result.b[j], result.power[i, j], result.AR[i], i, j))
    keep = []
    for p in pts:
        if not any(q[0] <= p[0] and q[1] <= p[1] and q[2] <= p[2] and q[:3] != p[:3] for q in pts):
            keep.append(p)
    return sorted(keep)


# technology constants for the +/-10% sensitivity ranking (Stage 6.5)
SENSITIVITY_PARAMS = [("technology", n) for n in
                      ("k_af", "x1", "k_cell", "k_enc", "k_mppt", "eta_sc", "eta_cbr", "eta_mppt", "eta_wthr",
                       "k_store_wh", "eta_rfc", "eta_mot", "eta_grb", "eta_plr", "eta_bec", "k_prop", "cd_af", "e")] + \
                     [("mission", n) for n in ("payload_mass", "payload_power", "avionics_mass", "avionics_power")]


def sensitivity(study: Study, frac: float = 0.10, params=None) -> list:
    """Effect on total mass of +/- frac on each constant at fixed (b, AR, CL). Returns sorted list of dicts."""
    base = closure(study)
    rows = []
    for grp, name in (params or SENSITIVITY_PARAMS):
        val = getattr(getattr(study, grp), name)
        if val == 0:
            continue
        res = {}
        for sign in (-1, +1):
            s = study.copy()
            setattr(getattr(s, grp), name, val * (1 + sign * frac))
            r = closure(s)
            res[sign] = r.m_total if r.feasible else float("nan")
        lo, hi = res[-1], res[+1]
        rows.append(dict(group=grp, name=name, base=val, mass_minus=lo, mass_plus=hi,
                         swing=abs(hi - lo) if not (math.isnan(lo) or math.isnan(hi)) else float("inf"),
                         base_mass=base.m_total))
    rows.sort(key=lambda r: -r["swing"])
    return rows


def one_at_a_time(study: Study, group: str, name: str, values) -> list:
    """Closure result for a list of values of one parameter (trade-off line)."""
    out = []
    for v in values:
        s = study.copy()
        setattr(getattr(s, group), name, v)
        r = closure(s)
        out.append((v, r))
    return out
