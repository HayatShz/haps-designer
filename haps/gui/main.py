"""HAPS Designer main window (PySide6)."""
from __future__ import annotations
import json, math, sys
from dataclasses import fields

from PySide6 import QtCore, QtGui, QtWidgets as W
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as Canvas, NavigationToolbar2QT as Toolbar
from matplotlib.figure import Figure

from ..core.design import evaluate, PASS, FAIL
from ..core.presets import PRESETS
from ..core.records import Study, param_fields
from ..core.sweep import sweep, sensitivity
from . import plots
from .formulas import evaluate_formula, design_names
from .view3d import draw_aircraft, VIEWS
from ..data import load_reference
from ..core.design import size_to_simulation

KEY = [  # (label, getter, fmt, lower_is_better)
    ("Total mass (kg)", lambda d: d.cl.m_total, "%.2f", True),
    ("Span b (m)", lambda d: d.cl.b, "%.2f", None),
    ("Wing area S (m2)", lambda d: d.cl.S, "%.2f", None),
    ("Aspect ratio", lambda d: d.cl.AR, "%.1f", None),
    ("Cruise speed V (m/s)", lambda d: d.cl.V, "%.2f", None),
    ("L/D", lambda d: d.derived["L_over_D"], "%.1f", False),
    ("Required electrical power (W)", lambda d: d.cl.P_elec_total, "%.0f", True),
    ("Solar area / wing area", lambda d: d.cl.area_ratio, "%.3f", True),
    ("Wing loading (N/m2)", lambda d: d.derived["wing_loading"], "%.1f", None),
    ("Reynolds number", lambda d: d.derived["Re"], "%.3g", None),
    ("Storage mass (kg)", lambda d: d.cl.m_storage, "%.1f", True),
    ("Solar cell mass (kg)", lambda d: d.cl.m_cells, "%.1f", True),
    ("Tip deflection / span", lambda d: d.derived.get("tip_deflection_over_span", float("nan")), "%.3f", True),
    ("Static margin", lambda d: d.stability.static_margin, "%.3f", False),
]


def _num(d, getter):
    try:
        return float(getter(d)) if d.cl.feasible else float("nan")
    except Exception:
        return float("nan")


class ParamPanel(W.QScrollArea):
    changed = QtCore.Signal()

    def __init__(self):
        super().__init__(); self.setWidgetResizable(True); self.editors = {}
        self.box = W.QToolBox(); self.setWidget(self.box)
        self._lock = False

    def build(self, study: Study):
        self.editors.clear()
        while self.box.count(): self.box.removeItem(0)
        for grp in ("mission", "technology", "config"):
            rec = getattr(study, grp)
            groups = {}
            for name, md in param_fields(rec): groups.setdefault(md.get("group") or grp.capitalize(), []).append((name, md))
            for gname, items in groups.items():
                page = W.QWidget(); form = W.QFormLayout(page)
                for name, md in items:
                    val = getattr(rec, name)
                    ed = self._editor(grp, name, md, val)
                    label = md.get("label", name) + ((" [%s]" % md["unit"]) if md.get("unit") and md["unit"] != "-" else "")
                    ed.setToolTip("%s\nSource: %s" % (name, md.get("src") or "n/a"))
                    form.addRow(label, ed); self.editors[(grp, name)] = ed
                self.box.addItem(page, "%s: %s" % (grp.capitalize(), gname))

    def _editor(self, grp, name, md, val):
        if md.get("choices"):
            cb = W.QComboBox(); cb.addItems([str(c) for c in md["choices"]]); cb.setCurrentText(str(val))
            cb.currentTextChanged.connect(lambda _=None: self._emit()); return cb
        if isinstance(val, str):
            le = W.QLineEdit(val); le.editingFinished.connect(self._emit); return le
        if isinstance(val, int) and not isinstance(val, bool):
            sp = W.QSpinBox(); sp.setRange(int(md.get("lo") or 0), int(md.get("hi") if md.get("hi") is not None else 10**6)); sp.setValue(val)
            sp.valueChanged.connect(lambda _=None: self._emit()); return sp
        sp = W.QDoubleSpinBox(); sp.setDecimals(int(md.get("dec") or 4)); sp.setKeyboardTracking(False)
        lo = md.get("lo"); hi = md.get("hi")
        sp.setRange(-1e12 if lo is None else lo, 1e12 if hi is None else hi)
        sp.setSingleStep(md.get("step") or max(abs(val) * 0.01, 1e-4)); sp.setValue(float(val))
        sp.valueChanged.connect(lambda _=None: self._emit()); return sp

    def _emit(self):
        if not self._lock: self.changed.emit()

    def read(self, study: Study) -> Study:
        for (grp, name), ed in self.editors.items():
            rec = getattr(study, grp)
            if isinstance(ed, W.QComboBox): v = ed.currentText()
            elif isinstance(ed, W.QLineEdit): v = ed.text()
            else: v = ed.value()
            setattr(rec, name, v)
        return study

    def write(self, study: Study):
        self._lock = True
        for (grp, name), ed in self.editors.items():
            v = getattr(getattr(study, grp), name)
            if isinstance(ed, W.QComboBox): ed.setCurrentText(str(v))
            elif isinstance(ed, W.QLineEdit): ed.setText(str(v))
            else: ed.setValue(v)
        self._lock = False


class MplTab(W.QWidget):
    def __init__(self):
        super().__init__(); self.fig = Figure(figsize=(6, 4), tight_layout=True); self.canvas = Canvas(self.fig)
        lay = W.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(Toolbar(self.canvas, self)); lay.addWidget(self.canvas)

    def draw(self): self.canvas.draw_idle()


class MainWindow(W.QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("HAPS Designer"); self.resize(1700, 950); self.setDockOptions(self.dockOptions())
        self.study = PRESETS["SHAMPO scale (Cestino)"](); self.baseline = None; self.design = None
        self.sweep_res = None; self.sens_rows = None; self.custom = []
        self.timer = QtCore.QTimer(singleShot=True, interval=120); self.timer.timeout.connect(self.recompute)
        self._build_ui(); self.params.build(self.study); self.params.write(self.study); self.recompute()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        tb = self.addToolBar("main"); tb.setMovable(False)
        self.preset = W.QComboBox(); self.preset.addItems(list(PRESETS)); self.preset.setCurrentText("SHAMPO scale (Cestino)"); tb.addWidget(W.QLabel(" Start from: ")); tb.addWidget(self.preset)
        for text, fn in (("Load preset", self.load_preset), ("Pin as baseline", self.pin), ("Clear baseline", self.unpin),
                         ("Open...", self.open_file), ("Save...", self.save_file), ("Export report...", self.export_report)):
            a = tb.addAction(text); a.triggered.connect(fn)
        self.params = ParamPanel(); self.params.changed.connect(lambda: self.timer.start())
        dock = W.QDockWidget("Design parameters", self); dock.setWidget(self.params); dock.setMinimumWidth(330)
        self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)

        self.fig3d = Figure(figsize=(6, 5)); self.ax3d = self.fig3d.add_subplot(111, projection="3d"); self.c3d = Canvas(self.fig3d)
        self.tabs = W.QTabWidget()
        self.view_tabs = W.QTabWidget()
        w3 = W.QWidget(); l3 = W.QVBoxLayout(w3); l3.setContentsMargins(0, 0, 0, 0)
        bar = W.QHBoxLayout(); bar.addWidget(W.QLabel("View:")); self.view_cb = W.QComboBox(); self.view_cb.addItems(list(VIEWS)); bar.addWidget(self.view_cb)
        self.exag = W.QCheckBox("Exaggerate thickness x4"); bar.addWidget(self.exag); bar.addStretch(1)
        self.view_cb.currentTextChanged.connect(lambda _=None: self.redraw3d()); self.exag.toggled.connect(lambda _=None: self.redraw3d())
        l3.addLayout(bar); l3.addWidget(Toolbar(self.c3d, w3)); l3.addWidget(self.c3d)
        self.view_tabs.addTab(w3, "3D aircraft")
        self.mass_tab, self.soc_tab, self.struct_tab, self.climb_tab, self.sweep_tab, self.sens_tab = (MplTab() for _ in range(6))
        for t, n in ((self.mass_tab, "Mass"), (self.soc_tab, "Energy / SOC"), (self.struct_tab, "Structure"), (self.climb_tab, "Climb"),
                     (self.sweep_tab, "Design space"), (self.sens_tab, "Sensitivity")):
            self.view_tabs.addTab(t, n)
        self.sweep_ctl = self._sweep_controls(); 
        self.setCentralWidget(self.view_tabs)

        self.results = W.QTableWidget(0, 4); self.results.setHorizontalHeaderLabels(["Result", "Value", "Baseline", "Change"])
        self.results.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); self.results.verticalHeader().hide()
        self.cons = W.QTableWidget(0, 5); self.cons.setHorizontalHeaderLabels(["Constraint", "Value", "Limit", "Status", "Source"])
        self.cons.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); self.cons.verticalHeader().hide()
        self.warn = W.QPlainTextEdit(readOnly=True); self.warn.setMaximumHeight(110)
        self.compare = W.QTableWidget(0, 0); self.feat = self._features_tab(); self.db = self._db_tab()
        side = W.QTabWidget(); 
        w1 = W.QWidget(); l1 = W.QVBoxLayout(w1); l1.addWidget(self.results); l1.addWidget(self.warn)
        side.addTab(w1, "Results"); side.addTab(self.cons, "Constraints"); side.addTab(self.compare, "Compare")
        self.ae_tab, self.go_tab, self.cost_tab, self.cert_tab = (self._kv_table() for _ in range(4))
        for t, n in ((self.ae_tab, "Aeroelastic"), (self.go_tab, "Ground ops"), (self.cost_tab, "Cost"), (self.cert_tab, "Certification")):
            side.addTab(t, n)
        side.addTab(self.feat, "Features"); side.addTab(self.db, "Database"); side.addTab(self.sweep_ctl, "Studies")
        d2 = W.QDockWidget("Results and studies", self); d2.setWidget(side); d2.setMinimumWidth(460)
        self.addDockWidget(QtCore.Qt.RightDockWidgetArea, d2)
        self.status = self.statusBar()

    def _kv_table(self):
        t = W.QTableWidget(0, 3); t.setHorizontalHeaderLabels(["Item", "Value", "Note"]); t.verticalHeader().hide()
        t.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); return t

    def _fill_kv(self, t, rows):
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, x in enumerate(r): self._set(t, i, j, str(x))

    def fill_analysis(self):
        d = self.design
        if not d.cl.feasible or d.certification is None:
            for t in (self.ae_tab, self.go_tab, self.cost_tab, self.cert_tab): t.setRowCount(0)
            return
        f = lambda v, fmt="%.2f": ("n/a" if v is None or v != v or v in (float("inf"), float("-inf")) else fmt % v)
        ae = d.aeroelastic
        self._fill_kv(self.ae_tab, [] if ae is None else [
            ("First bending frequency (Hz)", f(ae.f_bend_hz, "%.3f"), "Euler-Bernoulli beam from the spar stiffness"),
            ("First torsion frequency (Hz)", f(ae.f_tors_hz, "%.3f"), "St Venant torsion of the spar box or tube"),
            ("Divergence speed (m/s)", f(ae.V_div, "%.1f"), "typical section at 70% span"),
            ("Flutter speed (m/s)", f(ae.V_flutter, "%.1f"), "Theodorsen terms with C(k)=1; may be non-conservative"),
            ("Dive speed (m/s)", f(ae.V_dive, "%.1f"), "dive factor x cruise"),
            ("Critical speed / dive speed", f(ae.ratio), "needs >= flutter margin"),
            ("Mass ratio at section", f(ae.mass_ratio, "%.1f"), "m / (pi rho b^2)"),
            ("Scope", "screening", "Not a substitute for an ASWING- or NASTRAN-type flutter analysis")])
        t = d.takeoff
        rows = [("Launch method", d.study.config.launch, "hand launch: no ground roll computed")]
        if t is not None:
            rows += [("Lift-off speed (m/s)", f(t.v_lof), ""), ("Thrust / weight at lift-off", f(t.thrust_over_weight, "%.3f"), "70% of installed power at lift-off speed"),
                     ("Ground roll (m)", f(t.s_ground, "%.0f"), "inf/n/a: thrust below rolling resistance"), ("Rotation (m)", f(t.s_rotation, "%.0f"), ""),
                     ("Transition (m)", f(t.s_transition, "%.0f"), ""), ("Climb to 15 m obstacle (m)", f(t.s_climb, "%.0f"), ""),
                     ("Take-off distance (m)", f(t.s_takeoff, "%.0f"), "Cestino SHAMPO: 804 m"), ("Landing distance (m)", f(t.s_landing, "%.0f"), "3 degree approach; Cestino SHAMPO: 420 m")]
        if d.thermal:
            th = d.thermal; rows += [("Battery pack volume (m3)", f(th["volume_m3"], "%.3f"), ""), ("Heater power estimate (W)", f(th["heater_w"], "%.0f"),
                                     "steady heat leak of an insulated pack; use the button below to put it in the mission power")]
        else:
            rows.append(("Thermal", "not evaluated", "only the battery storage option has a heater estimate"))
        self._fill_kv(self.go_tab, rows)
        c = d.cost
        if c:
            k = c["1986"]; k0 = c["1970"]
            self._fill_kv(self.cost_tab, [("Unit cost incl. RDT&E share, 1986 base (USD)", f(k["unit_cost_with_rdte"], "%.0f"), "workbook COSTS sheet method, 2008 wage rates"),
                          ("Unit cost incl. RDT&E share, 1970 base (USD)", f(k0["unit_cost_with_rdte"], "%.0f"), ""),
                          ("RDT&E total, 1986 base (USD)", f(k["rdte_total"], "%.0f"), "2 development aircraft"), ("Production total, 1986 base (USD)", f(k["acq_total"], "%.0f"), "100 aircraft"),
                          ("Solar equipment per aircraft (USD)", f(k["solar_equipment_per_unit"], "%.0f"), "motors, cells, battery, MPPT"),
                          ("Caution", "dated model", "1970/1986 DAPCA IV, conventional aircraft; compare designs, do not quote money")])
        rows, flags = d.certification
        self._fill_kv(self.cert_tab, list(rows) + [("Flag", x, "") for x in flags] + [("Note", "screening only", "The aviation authority decides the category; this is not legal advice")])

    def _sweep_controls(self):
        w = W.QWidget(); f = W.QFormLayout(w)
        self.sb = [W.QDoubleSpinBox() for _ in range(3)]; self.sa = [W.QDoubleSpinBox() for _ in range(3)]
        for s, v in zip(self.sb, (10, 120, 12)): s.setRange(0.5, 500); s.setValue(v)
        for s, v in zip(self.sa, (8, 40, 9)): s.setRange(2, 80); s.setValue(v)
        f.addRow("Span min / max (m) / points", self._row(self.sb)); f.addRow("AR min / max / points", self._row(self.sa))
        b1 = W.QPushButton("Run (b, AR) design-space sweep"); b1.clicked.connect(self.run_sweep)
        b2 = W.QPushButton("Run +/-10% sensitivity"); b2.clicked.connect(self.run_sens)
        b3 = W.QPushButton("Apply lightest feasible point to design"); b3.clicked.connect(self.apply_best)
        b4 = W.QPushButton("Resize to pass the 24 h simulation (sets energy margin)"); b4.clicked.connect(self.resize_to_sim)
        b5 = W.QPushButton("Put heater estimate into mission power"); b5.clicked.connect(self.apply_heater)
        for b in (b1, b2, b3, b4, b5): f.addRow(b)
        self.study_note = W.QLabel("Sweeps use the current design's other inputs. Results appear in the Design space and Sensitivity tabs."); self.study_note.setWordWrap(True)
        f.addRow(self.study_note); return w

    @staticmethod
    def _row(spins):
        w = W.QWidget(); l = W.QHBoxLayout(w); l.setContentsMargins(0, 0, 0, 0)
        for s in spins: l.addWidget(s)
        return w

    def _features_tab(self):
        w = W.QWidget(); l = W.QVBoxLayout(w)
        l.addWidget(W.QLabel("Add a derived quantity. Use any input or result name (e.g. m_total, P_elec_total, b, AR, V) with + - * / ** and sqrt, exp, log, sin, cos, pi, min, max."))
        row = W.QHBoxLayout(); self.f_name = W.QLineEdit(); self.f_name.setPlaceholderText("name"); self.f_expr = W.QLineEdit(); self.f_expr.setPlaceholderText("expression, e.g. m_total / P_elec_total")
        self.f_unit = W.QLineEdit(); self.f_unit.setPlaceholderText("unit"); self.f_unit.setMaximumWidth(70)
        add = W.QPushButton("Add"); add.clicked.connect(self.add_feature)
        for x in (self.f_name, self.f_expr, self.f_unit, add): row.addWidget(x)
        l.addLayout(row); self.f_table = W.QTableWidget(0, 3); self.f_table.setHorizontalHeaderLabels(["Name", "Expression", "Value"])
        self.f_table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); l.addWidget(self.f_table)
        l.addWidget(W.QLabel("Names available now: " + ", ".join(sorted(design_names(self.design).keys())) if self.design else ""))
        return w

    def _db_tab(self):
        w = W.QWidget(); l = W.QVBoxLayout(w); self.db_ref = load_reference()
        l.addWidget(W.QLabel("Presets recomputed by this software")); self.db_table = W.QTableWidget(0, 0); l.addWidget(self.db_table, 3)
        b = W.QPushButton("Recompute presets"); b.clicked.connect(self.fill_db); l.addWidget(b)
        l.addWidget(W.QLabel("Published designs and platforms (numbers copied from the papers, source in each row)"))
        self.db_pub = W.QTableWidget(0, 6); self.db_pub.setHorizontalHeaderLabels(["Name", "Span (m)", "Mass (kg)", "Altitude (m)", "Source", "Notes"])
        self.db_pub.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); l.addWidget(self.db_pub, 4)
        l.addWidget(W.QLabel("Paper library (%d entries; duplicates are listed once)" % len(self.db_ref["papers"])))
        self.db_papers = W.QTableWidget(0, 4); self.db_papers.setHorizontalHeaderLabels(["Authors", "Year", "Title", "Topic / use"])
        self.db_papers.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch); l.addWidget(self.db_papers, 5)
        self.fill_db(); self._fill_pub(); return w

    def _fill_pub(self):
        rows = [(d["name"], d.get("span_m", ""), d.get("mtow_kg", d.get("mass_kg", "")), d.get("altitude_m", ""), d["source"], d.get("note", d.get("where", ""))) for d in self.db_ref["designs"]]
        rows += [("%s (%s)" % (r["name"], r["maker"]), r["span_m"], r["togw_kg"], r["ceiling_km"] * 1000, self.db_ref["existing_platforms_table"]["source"], r["fuel"]) for r in self.db_ref["existing_platforms_table"]["rows"]]
        self.db_pub.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, x in enumerate(r): self._set(self.db_pub, i, j, str(x))
        ps = self.db_ref["papers"]; self.db_papers.setRowCount(len(ps))
        for i, p in enumerate(ps):
            for j, x in enumerate((p["authors"], p["year"] or "", p["title"], "%s | %s" % (p["topic"], p["used_for"]))): self._set(self.db_papers, i, j, str(x))

    # ---------------------------------------------------------------- logic
    def recompute(self):
        self.study = self.params.read(self.study)
        try:
            self.design = evaluate(self.study)
        except Exception as e:
            self.status.showMessage("Calculation error: %s" % e); return
        d = self.design
        self.redraw3d()
        if d.cl.feasible:
            for fn, tab in ((plots.mass_breakdown, self.mass_tab), (plots.soc_trace, self.soc_tab), (plots.structure, self.struct_tab), (plots.altitude_climb, self.climb_tab)):
                fn(tab.fig, d); tab.draw()
        self.fill_results(); self.fill_constraints(); self.fill_compare(); self.refresh_features(); self.fill_analysis()
        nfail = sum(c.status == FAIL for c in d.constraints)
        self.status.showMessage("%s | m = %s kg | %d constraint(s) failing" % ("FEASIBLE" if d.feasible else "NOT FEASIBLE",
                                "%.1f" % d.cl.m_total if d.cl.feasible else "n/a", nfail))

    def redraw3d(self):
        if self.design is None: return
        draw_aircraft(self.ax3d, self.design, self.view_cb.currentText(), 4.0 if self.exag.isChecked() else 1.0); self.c3d.draw_idle()

    def fill_results(self):
        d, b = self.design, self.baseline; self.results.setRowCount(len(KEY))
        for i, (lab, g, fmt, low) in enumerate(KEY):
            v = _num(d, g); bv = _num(b, g) if b else float("nan")
            self._set(self.results, i, 0, lab); self._set(self.results, i, 1, fmt % v if v == v else "n/a")
            self._set(self.results, i, 2, fmt % bv if bv == bv else "")
            if b and v == v and bv == bv and bv != 0:
                ch = 100 * (v - bv) / abs(bv); it = self._set(self.results, i, 3, "%+.1f%%" % ch)
                if low is not None and abs(ch) > 0.05:
                    good = (ch < 0) == low; it.setForeground(QtGui.QColor("#1b7f3b" if good else "#b00020"))
            else: self._set(self.results, i, 3, "")
        self.warn.setPlainText("\n".join(d.warnings) or "No warnings.")

    def fill_constraints(self):
        cs = self.design.constraints; self.cons.setRowCount(len(cs))
        for i, c in enumerate(cs):
            vals = [c.name, "" if c.value is None else "%.4g" % c.value, "" if c.limit is None else "%s %.4g" % (c.op, c.limit), c.status, c.source]
            for j, t in enumerate(vals):
                it = self._set(self.cons, i, j, t)
                if j == 3: it.setForeground(QtGui.QColor({"pass": "#1b7f3b", "fail": "#b00020"}.get(c.status, "#777")))
            self.cons.item(i, 0).setToolTip(c.note)

    def fill_compare(self):
        if not self.baseline: self.compare.setRowCount(0); self.compare.setColumnCount(0); return
        cs, bs = self.design.constraints, self.baseline.constraints
        self.compare.setColumnCount(3); self.compare.setHorizontalHeaderLabels(["Constraint", "Baseline", "Current"]); self.compare.setRowCount(len(cs))
        bm = {c.name: c for c in bs}
        for i, c in enumerate(cs):
            o = bm.get(c.name); self._set(self.compare, i, 0, c.name)
            self._set(self.compare, i, 1, "" if not o else "%s %s" % (o.status, "" if o.value is None else "%.4g" % o.value))
            self._set(self.compare, i, 2, "%s %s" % (c.status, "" if c.value is None else "%.4g" % c.value))
        self.compare.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)

    def fill_db(self):
        names = list(PRESETS); rows = [(lab, g, fmt) for lab, g, fmt, _ in KEY] + [("Feasible (all constraints)", None, None)]
        self.db_table.setColumnCount(len(names)); self.db_table.setHorizontalHeaderLabels(names); self.db_table.setRowCount(len(rows))
        self.db_table.setVerticalHeaderLabels([r[0] for r in rows])
        for j, n in enumerate(names):
            d = evaluate(PRESETS[n](), with_mission=False)
            for i, (lab, g, fmt) in enumerate(rows):
                t = ("yes" if d.feasible else "no") if g is None else (fmt % _num(d, g) if _num(d, g) == _num(d, g) else "n/a")
                self._set(self.db_table, i, j, t)
        self.db_table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)

    def add_feature(self):
        n, e = self.f_name.text().strip(), self.f_expr.text().strip()
        if not n or not e: return
        try: evaluate_formula(e, design_names(self.design))
        except Exception as ex:
            self.status.showMessage("Formula not added: %s (the design may be infeasible right now)" % ex, 8000); return
        self.custom.append((n, e, self.f_unit.text().strip())); self.refresh_features()

    def refresh_features(self):
        if not hasattr(self, "f_table") or self.design is None: return
        names = design_names(self.design); self.f_table.setRowCount(len(self.custom))
        for i, (n, e, u) in enumerate(self.custom):
            try: v = "%.5g %s" % (evaluate_formula(e, names), u)
            except Exception as ex: v = "error: %s" % ex
            for j, t in enumerate((n, e, v)): self._set(self.f_table, i, j, t)

    @staticmethod
    def _set(tbl, r, c, text):
        it = W.QTableWidgetItem(text); it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable); tbl.setItem(r, c, it); return it

    def pin(self): self.baseline = evaluate(self.study.copy()); self.recompute()
    def unpin(self): self.baseline = None; self.recompute()

    def load_preset(self):
        self.study = PRESETS[self.preset.currentText()](); self.params.write(self.study); self.baseline = None; self.recompute()

    def open_file(self):
        p, _ = W.QFileDialog.getOpenFileName(self, "Open design", "", "HAPS design (*.json)")
        if p:
            self.study = Study.from_json(open(p).read()); self.params.write(self.study); self.recompute()

    def save_file(self):
        p, _ = W.QFileDialog.getSaveFileName(self, "Save design", "design.json", "HAPS design (*.json)")
        if p: open(p, "w").write(self.study.to_json())

    def run_sweep(self):
        import numpy as np
        b = np.linspace(self.sb[0].value(), self.sb[1].value(), int(self.sb[2].value())); a = np.linspace(self.sa[0].value(), self.sa[1].value(), int(self.sa[2].value()))
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: self.sweep_res = sweep(self.study, b, a)
        finally: W.QApplication.restoreOverrideCursor()
        plots.sweep_map(self.sweep_tab.fig, self.sweep_res); self.sweep_tab.draw(); self.view_tabs.setCurrentWidget(self.sweep_tab)

    def run_sens(self):
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try: self.sens_rows = sensitivity(self.study)
        finally: W.QApplication.restoreOverrideCursor()
        plots.tornado(self.sens_tab.fig, self.sens_rows); self.sens_tab.draw(); self.view_tabs.setCurrentWidget(self.sens_tab)

    def resize_to_sim(self):
        mg, dd = size_to_simulation(self.study)
        if mg is None: self.status.showMessage("No energy margin up to the feasibility limit closes the simulation.", 9000); return
        self.study.technology.energy_margin = mg; self.params.write(self.study); self.recompute()
        self.status.showMessage("Energy margin set to %.3f: mass now %.1f kg" % (mg, self.design.cl.m_total), 9000)

    def apply_heater(self):
        if not self.design or not self.design.thermal: self.status.showMessage("Heater estimate exists only for battery storage.", 6000); return
        self.study.mission.heater_power = round(self.design.thermal["heater_w"], 1); self.params.write(self.study); self.recompute()

    def apply_best(self):
        bp = self.sweep_res.best_point() if self.sweep_res else None
        if not bp: self.status.showMessage("Run a sweep with a feasible point first.", 8000); return
        self.study.config.b, self.study.config.AR = bp["b"], bp["AR"]; self.params.write(self.study); self.recompute()

    def export_report(self):
        p, _ = W.QFileDialog.getSaveFileName(self, "Export report", "haps_report.md", "Markdown (*.md)")
        if not p: return
        d = self.design; L = ["# HAPS design report: %s" % d.study.mission.name, "", "## Results"]
        L += ["- %s: %s" % (lab, (fmt % _num(d, g)) if _num(d, g) == _num(d, g) else "n/a") for lab, g, fmt, _ in KEY]
        L += ["", "## Constraints"] + ["- [%s] %s: %s (limit %s %s)" % (c.status, c.name, c.value, c.op, c.limit) for c in d.constraints]
        L += ["", "## Warnings"] + ["- " + w for w in d.warnings] + ["", "## Inputs (JSON)", "```json", d.study.to_json(), "```"]
        open(p, "w").write("\n".join(L))


def main():
    app = W.QApplication(sys.argv); app.setStyle("Fusion"); w = MainWindow(); w.show(); sys.exit(app.exec())


if __name__ == "__main__":
    main()
