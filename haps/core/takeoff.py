"""Stage 10.6: take-off and landing distances, following the workbook 'Takeoff & Landing' sheet (SI units).

Ground roll uses the constant-acceleration form with KA, KT; rotation is tR * V_LOF; transition is a circular arc with
R = 0.205 V_stall^2 (workbook, ft units; converted below); climb-out to a 50 ft (15.24 m) obstacle. Landing: approach,
flare, 1 s free roll, braking with no thrust. The workbook uses 70% of available power at lift-off speed for thrust.
Hand-launched or dolly-launched aircraft replace this with a launch-speed check.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

G = 9.80665
FT = 0.3048
R_COEF_SI = 0.205 * FT * (1 / FT) ** 2     # R[m] = coef * V[m/s]^2  (0.205 ft per (ft/s)^2)


@dataclass
class TakeoffLanding:
    v_stall_to: float
    v_lof: float
    thrust_over_weight: float
    s_ground: float
    s_rotation: float
    s_transition: float
    s_climb: float
    s_takeoff: float
    climb_angle_deg: float
    v_stall_land: float
    v_touchdown: float
    s_approach: float
    s_flare: float
    s_free_roll: float
    s_braking: float
    s_landing: float
    thrust_needed_land: float = 0.0


def takeoff_landing(m: float, S: float, rho: float, CL_max_to: float, CL_max_land: float, CD0_to: float, k_to: float,
                    CD0_land: float, k_land: float, P_avail_w: float, eta_pr_gear: float, mu_roll: float = 0.07,
                    mu_brake: float = 0.2, K_lof: float = 1.1, t_rot: float = 1.0, h_obst: float = 50 * FT,
                    thrust_fraction: float = 0.7, glide_deg: float = 3.0, g: float = G) -> TakeoffLanding:
    W = m * g; WS = W / S
    CL = 0.8 * CL_max_to
    vs_to = math.sqrt(2 * WS / (rho * CL))              # stall at 80% CLmax (workbook D23)
    v_lof = K_lof * vs_to
    tw = thrust_fraction * (P_avail_w * eta_pr_gear / v_lof) / W
    KT = tw - mu_roll
    KA = rho / (2 * WS) * (mu_roll * CL - CD0_to - k_to * CL ** 2)
    if KT <= 0:
        s_g = float("inf")
    elif abs(KA) < 1e-12:
        s_g = v_lof ** 2 / (2 * g * KT)
    else:
        arg = 1 + KA * v_lof ** 2 / KT
        s_g = math.log(arg) / (2 * g * KA) if arg > 0 else float("inf")
    s_r = t_rot * v_lof
    R = R_COEF_SI * vs_to ** 2
    D = rho * 0.5 * v_lof ** 2 * S * (CD0_to + k_to * CL ** 2)
    sin_th = (tw * W - D) / W
    th = math.asin(min(max(sin_th, -1), 1))
    htr = R * (1 - math.cos(th)); s_tr = math.sqrt(max(R ** 2 - (R - htr) ** 2, 0))
    s_cl = max((h_obst - htr) / math.tan(th), 0) if th > 1e-9 else float("inf")
    # landing
    vs_l = math.sqrt(2 * WS / (rho * CL_max_land)); v_app = 1.3 * vs_l; v_td = 1.15 * vs_l
    gam = math.radians(glide_deg)      # the workbook tunes its thrust factor (0.496) to land on 3 deg; here the angle is the input
    q = 0.5 * rho * v_app ** 2; CDl = CD0_land + k_land * CL_max_land ** 2
    thrust_needed = q * S * CDl - W * math.sin(gam)   # N, power-on glide thrust (negative: idle, drag exceeds glide need)
    R_fl = (1.23 * vs_l) ** 2 / (0.2 * g); h_fl = R_fl * (1 - math.cos(gam))
    s_app = (h_obst - h_fl) / math.tan(gam) if gam > 1e-9 else float("inf")
    s_fl = R_fl * math.sin(gam); s_free = v_td * 1.0
    KA_l = rho / (2 * WS) * (mu_brake * CL_max_land - CD0_land - k_land * CL_max_land ** 2)
    if abs(KA_l) < 1e-12: s_b = v_td ** 2 / (2 * g * mu_brake)
    else:
        arg = (-mu_brake) / ((-mu_brake) + KA_l * v_td ** 2)
        s_b = math.log(arg) / (2 * KA_l * g) if arg > 0 else float("inf")
    return TakeoffLanding(vs_to, v_lof, tw, s_g, s_r, s_tr, s_cl, s_g + s_r + s_tr + s_cl, math.degrees(th), vs_l, v_td,
                          s_app, s_fl, s_free, s_b, s_free + s_app + s_fl + s_b, thrust_needed)
