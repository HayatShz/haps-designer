# HAPS Designer

Desktop design and analysis tool for high-altitude solar aircraft (HAPS). Change any input on the left; the 3D aircraft,
results, constraints and plots update live. Pin a baseline to see every change as a percentage.

![screenshot](screenshot.png)

## Run
    pip install -e .[dev]
    python -m haps          # or: haps-designer
    pytest                  # 25 tests

## Stages implemented
| Stage | What | Checked against |
|---|---|---|
| Atmosphere, solar day | ISA to 47 km, irradiance model, day length | Design Encyclopedia values |
| Sizing | Noth closed-form weight / energy balance with controller terms, RFC or battery storage, energy margin | workbook MASS sheet 200.19 kg (1e-4), Sky-Sailor (2%) |
| Design space | (b, AR) sweep, constraints, Pareto set, +/-10% sensitivity | internal consistency |
| Structure | envelope, gust load, box or tube spar sized to strain | box spar strain = limit; hand checks |
| Aeroelastic screening | beam bending and torsion modes, divergence, Theodorsen (C(k)=1) typical-section flutter | closed-form beam modes (1e-4); divergence = det K sign change; decoupled limit |
| Stability | tail volumes, neutral point, static margin | standard formulas |
| Propulsion, climb | Dantsker models, rate of climb, altitude penalty | formulas |
| Mission | 24 h state-of-charge simulation; "resize to pass" finds the energy margin | by construction |
| Take-off and landing | workbook method | workbook sheet (0.1-0.3%) |
| Cost | DAPCA IV 1970 and 1986 bases from the workbook | workbook COSTS sheet (1e-4) |
| Thermal, certification | battery heater estimate; facts that decide the permission route | screening only |

Also: reference database (published designs, six existing platforms, 28 paper-library entries with sources), safe user formulas
(Features tab), save/load JSON, Markdown report.

## Known limits (read before trusting a number)
- Flutter is a screening estimate: typical section at 70% span, Theodorsen terms with C(k)=1 (no wake lag), assumed section
  parameters. It can be non-conservative. Use ASWING or NASTRAN before claiming flutter freedom.
- The spar model is one spar under elliptical lift with inertia relief. It is not a wing-box FEA. For the SHAMPO preset it
  exceeds the fitted airframe wing mass by about 20%.
- The closed-form sizing is optimistic against the 24 h simulation; the app flags the gap (about +10% energy margin for SHAMPO).
- The SHAMPO preset is back-solved from the Design Encyclopedia and gives 1018 kg against 924 kg published (Cestino 2006).
  Solar cell mass matches (127 kg); storage accounting is the main gap (not yet resolved). See `haps/data/reference.json`.
- Cost uses 1970/1986 DAPCA IV relations for conventional aircraft: compare designs, do not quote money.
- Not implemented: certification outcomes, full thermal model, six-DOF dynamics, CFD, airship or other layouts.
- Numbers in the paper library beyond the headline designs have not been mined. Some PDFs are duplicates.
- Only tested headless on Linux. The Windows build and how the interface feels to use are untested.
