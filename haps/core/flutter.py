"""Stage 7.4-7.5: aeroelastic SCREENING (divergence and quasi-steady typical-section flutter).

Beam modes (Euler-Bernoulli bending, St Venant torsion) come from the spar stiffness; a typical section at 70% of the
semi-span with quasi-steady aerodynamics gives divergence and flutter speeds. C(k) = 1 ignores the wake lag, so results can be non-conservative: treat as a go/no-go flag that needs a Theodorsen or ASWING-type
check before any claim of flutter freedom. Theodorsen's equations with C(k) = 1 (circulatory lift scaled by the 3D lift slope, apparent-mass terms kept).
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from scipy.linalg import eigh, eig


def bending_mode(y, EI, mpl, n_modes=1):
    """Cantilever Euler-Bernoulli eigenfrequencies (rad/s), Hermite finite elements. y root->tip."""
    n = len(y) - 1; ndof = 2 * (n + 1)
    K = np.zeros((ndof, ndof)); M = np.zeros((ndof, ndof))
    for i in range(n):
        L = y[i + 1] - y[i]; ei = 0.5 * (EI[i] + EI[i + 1]); m = 0.5 * (mpl[i] + mpl[i + 1])
        ke = ei / L ** 3 * np.array([[12, 6 * L, -12, 6 * L], [6 * L, 4 * L ** 2, -6 * L, 2 * L ** 2],
                                     [-12, -6 * L, 12, -6 * L], [6 * L, 2 * L ** 2, -6 * L, 4 * L ** 2]])
        me = m * L / 420 * np.array([[156, 22 * L, 54, -13 * L], [22 * L, 4 * L ** 2, 13 * L, -3 * L ** 2],
                                     [54, 13 * L, 156, -22 * L], [-13 * L, -3 * L ** 2, -22 * L, 4 * L ** 2]])
        idx = slice(2 * i, 2 * i + 4); K[idx, idx] += ke; M[idx, idx] += me
    free = slice(2, None)
    w2 = eigh(K[free, free], M[free, free], eigvals_only=True)
    return np.sqrt(np.maximum(w2[:n_modes], 0))


def torsion_mode(y, GJ, Ipl, n_modes=1):
    """Cantilever torsion eigenfrequencies (rad/s), linear elements."""
    n = len(y) - 1
    K = np.zeros((n + 1, n + 1)); M = np.zeros((n + 1, n + 1))
    for i in range(n):
        L = y[i + 1] - y[i]; gj = 0.5 * (GJ[i] + GJ[i + 1]); ip = 0.5 * (Ipl[i] + Ipl[i + 1])
        K[i:i + 2, i:i + 2] += gj / L * np.array([[1, -1], [-1, 1]])
        M[i:i + 2, i:i + 2] += ip * L / 6 * np.array([[2, 1], [1, 2]])
    w2 = eigh(K[1:, 1:], M[1:, 1:], eigvals_only=True)
    return np.sqrt(np.maximum(w2[:n_modes], 0))


@dataclass
class Section:
    """Typical section per unit span. b semi-chord, a elastic-axis position in semi-chords from mid-chord (aft +),
    x_cg length the CG lies aft of the EA, kappa = 3D lift slope / 2 pi applied to the circulatory (lift-slope) terms."""
    m: float; I_ea: float; b: float; a: float; x_cg: float; K_h: float; K_a: float; kappa: float = 1.0


def divergence_speed(sec: Section, rho: float) -> float:
    """q_D = K_a / (kappa 4 pi b^2 (a + 1/2)); infinite when the EA is not aft of the aerodynamic centre."""
    lever = sec.a + 0.5
    if lever <= 0: return float("inf")
    qd = sec.K_a / (sec.kappa * 4.0 * math.pi * sec.b ** 2 * lever)
    return math.sqrt(2 * qd / rho)


def _eom(sec: Section, rho: float, V: float):
    """(M, C, K) of  M q'' + C q' + K q = 0,  q = (h down, alpha nose-up), Theodorsen terms with C(k) = 1."""
    b, a, k, pi = sec.b, sec.a, sec.kappa, math.pi
    S = sec.m * sec.x_cg
    Ms = np.array([[sec.m, S], [S, sec.I_ea]]); Ks = np.diag([sec.K_h, sec.K_a])
    Qm = np.array([[-pi * rho * b ** 2, pi * rho * b ** 3 * a], [pi * rho * b ** 3 * a, -pi * rho * b ** 4 * (1 / 8 + a ** 2)]])
    Qc = np.array([[-2 * k * pi * rho * V * b, -pi * rho * b ** 2 * V - 2 * k * pi * rho * V * b ** 2 * (0.5 - a)],
                   [2 * k * pi * rho * V * b ** 2 * (a + 0.5),
                    -pi * rho * b ** 3 * V * (0.5 - a) + 2 * k * pi * rho * V * b ** 3 * (a + 0.5) * (0.5 - a)]])
    Qk = np.array([[0.0, -2 * k * pi * rho * V ** 2 * b], [0.0, 2 * k * pi * rho * V ** 2 * b ** 2 * (a + 0.5)]])
    return Ms - Qm, -Qc, Ks - Qk


def _growth(sec, rho, V):
    M, C, K = _eom(sec, rho, V)
    A = np.block([[np.zeros((2, 2)), np.eye(2)], [-np.linalg.solve(M, K), -np.linalg.solve(M, C)]])
    return [l for l in np.linalg.eigvals(A) if l.real > 1e-9 and abs(l.imag) > 1e-6]


def flutter_speed(sec: Section, rho: float, V_max: float = 400.0, n: int = 800):
    """Lowest speed with an oscillatory mode of positive growth: (V, omega rad/s), or (inf, 0) when none up to V_max."""
    prev = None
    for V in np.linspace(1.0, V_max, n):
        g = _growth(sec, rho, V)
        if g:
            if prev is None: return float(V), float(abs(max(g, key=lambda l: l.real).imag))
            lo, hi = prev, V
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                lo, hi = (lo, mid) if _growth(sec, rho, mid) else (mid, hi)
            return float(hi), float(abs(max(_growth(sec, rho, hi), key=lambda l: l.real).imag))
        prev = V
    return float("inf"), 0.0


@dataclass
class Aeroelastic:
    f_bend_hz: float; f_tors_hz: float; V_div: float; V_flutter: float; omega_flutter: float; V_dive: float
    ratio: float; section_chord: float; mass_ratio: float


def screen(spar, chord, m_wing, rho, CL_alpha, V_cruise, c_params) -> Aeroelastic:
    """spar: SparResult; c_params: Configuration. Spreads m_wing (kg, whole aircraft) along the semi-span with chord."""
    y = spar.y; half = y[-1]
    tr = getattr(np, "trapezoid", None) or np.trapz
    mpl = (m_wing / 2.0) * chord / float(tr(chord, y))              # kg/m, one semi-span
    Ipl = mpl * (c_params.r_gyr_frac * chord) ** 2
    wb = float(bending_mode(y, spar.EI, mpl)[0]); wt = float(torsion_mode(y, spar.GJ, Ipl)[0])
    i = int(0.7 * (len(y) - 1)); c = float(chord[i])
    ea, xcg = c_params.ea_frac, c_params.x_cg_frac
    sec = Section(m=float(mpl[i]), I_ea=float(Ipl[i]), b=c / 2.0, a=2.0 * ea - 1.0, x_cg=xcg * c, K_h=float(mpl[i]) * wb ** 2,
                  K_a=float(Ipl[i]) * wt ** 2, kappa=CL_alpha / (2.0 * math.pi))
    Vd = divergence_speed(sec, rho); Vf, om = flutter_speed(sec, rho)
    V_dive = c_params.V_D_factor * V_cruise
    crit = min(Vd, Vf)
    return Aeroelastic(wb / (2 * math.pi), wt / (2 * math.pi), Vd, Vf, om, V_dive, crit / V_dive, c,
                       sec.m / (math.pi * rho * (c / 2) ** 2))
