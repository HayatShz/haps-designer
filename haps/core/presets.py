"""Reference studies used for verification and as starting points.

Each preset records where its numbers come from. ``sky_sailor`` and ``workbook_case_b`` reproduce
published or workbook results (see tests). ``shampo`` is a HALE-scale starting point whose inputs
were partly inferred from the Design Encyclopedia's coded results; see the note on the preset.
"""
from __future__ import annotations

from .records import Study, Mission, Technology, Configuration, calibrate_k_af


def sky_sailor() -> Study:
    """Noth (2008) Sky-Sailor: b 3.2 m, AR 13. Published: m 2.55 kg, P_lev 9.42 W, V 8.3 m/s."""
    m = Mission(name="Sky-Sailor (Noth 2008)", altitude_m=0.0, latitude_deg=47.0, day_of_year=172,
                endurance_h=24, payload_mass=0.05, payload_power=0.5, avionics_mass=0.15, avionics_power=1.5,
                env_source="manual", manual_imax=950.0, manual_tday_h=13.206, manual_rho=1.1655)
    t = Technology(g=9.81, cd_af=0.013, cd_par=0.006, e=0.9, k_af=0.44 / 9.81, x1=3.1, x2=-0.25,
                   k_cell=0.32, k_enc=0.26, k_mppt=0.00042, eta_sc=0.169, eta_cbr=0.9, eta_mppt=0.97,
                   eta_wthr=0.7, storage="battery", k_store_wh=190.0, eta_chrg=0.95, eta_dchrg=0.95,
                   eta_ctrl=0.95, eta_mot=0.85, eta_grb=0.97, eta_plr=0.85, eta_bec=0.65, k_prop=0.008)
    c = Configuration(b=3.2, AR=13.0, CL=0.8, launch="hand launch")
    return Study(m, t, c, notes="Noth thesis Sky-Sailor set. Air density and day length were back-solved from "
                                "the coefficients the Encyclopedia reports (a7 = 0.0598).")


def workbook_case_b() -> Study:
    """Project workbook MASS sheet: AR 16, b 24.03 m. Workbook values: 200.19 kg, 1369 W, 0.9999."""
    m = Mission(name="Project workbook (MASS sheet)", altitude_m=4572.0, latitude_deg=28.0, day_of_year=355,
                endurance_h=24, payload_mass=25.0, payload_power=225.0, avionics_mass=0.0, avionics_power=0.0,
                env_source="manual", manual_imax=926.345, manual_tday_h=10.25, manual_rho=0.77109)
    t = Technology(g=9.81, cd_af=0.016736232603581196, cd_par=0.0, e=1.011230793916002,
                   k_af=12.31 / 9.81, x1=1.555, x2=-0.311, k_cell=0.32, k_enc=0.22, k_mppt=0.00042,
                   eta_sc=0.25, eta_cbr=1.0, eta_mppt=0.98, eta_wthr=0.8, storage="battery",
                   k_store_wh=350.0, eta_chrg=0.98, eta_dchrg=0.98, eta_ctrl=0.95, eta_mot=0.85,
                   eta_grb=0.95, eta_plr=0.85, eta_bec=0.7, k_prop=0.0045,
                   ctrl_mass_frac=0.01, ctrl_power_frac=0.02)
    c = Configuration(b=24.03, AR=16.0, CL=0.9)
    return Study(m, t, c, notes="The workbook's span efficiency e = 1.0112 (AERO!I45) exceeds 1, which is not "
                                "physical for a planar wing. It is kept here only to reproduce the workbook.")


def shampo() -> Study:
    """SHAMPO-scale HALE (Cestino): b 73 m, AR 28, 17 km, 38N, 1 April. Published mass 924 kg."""
    m = Mission(name="SHAMPO scale (Cestino)", altitude_m=17000.0, latitude_deg=38.0, day_of_year=91,
                endurance_h=24, payload_mass=100.0, payload_power=1300.0, avionics_mass=32.0,
                avionics_power=325.0)
    t = Technology(cd_af=0.0134, cd_par=0.0, e=0.95, k_af=calibrate_k_af(430.0, 73.0, 28.0, 3.1, -0.25),
                   x1=3.1, x2=-0.25, k_cell=0.32, k_enc=0.28, eta_sc=0.21, eta_cbr=0.95, eta_mppt=0.97,
                   eta_wthr=1.0, storage="rfc", k_store_wh=550.0, eta_rfc=0.60, eta_ctrl=1.0,
                   eta_mot=0.95, eta_grb=0.97, eta_plr=0.85, eta_bec=0.95)
    c = Configuration(b=73.0, AR=28.0, CL=1.2)
    return Study(m, t, c, notes="Aero inputs (CD_af 0.0134, e 0.95) and the efficiency chain were recovered by "
                                "matching the Encyclopedia's Case C outputs; the airframe constant is calibrated "
                                "to Cestino's 430 kg. Treat as a screening point, good to about 10%.")


PRESETS = {"Sky-Sailor (Noth 2008)": sky_sailor, "Project workbook (MASS sheet)": workbook_case_b,
           "SHAMPO scale (Cestino)": shampo}
