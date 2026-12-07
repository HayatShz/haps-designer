import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
from PySide6 import QtWidgets as W


def test_window_edit_pin_sweep_formula():
    app = W.QApplication.instance() or W.QApplication(sys.argv)
    from haps.gui.main import MainWindow
    w = MainWindow(); w.show(); app.processEvents()
    assert w.design.cl.feasible
    m0 = w.design.cl.m_total
    w.pin(); w.params.editors[("mission", "payload_mass")].setValue(120); w.recompute()
    assert w.design.cl.m_total > m0 and w.baseline is not None
    w.sb[2].setValue(4); w.sa[2].setValue(3); w.run_sweep(); w.run_sens()
    w.f_name.setText("x"); w.f_expr.setText("m_total / b"); w.add_feature()
    assert len(w.custom) == 1
    w.params.editors[("config", "b")].setValue(10); w.recompute()   # infeasible must not crash
    assert not w.design.cl.feasible


def test_new_tabs_resize_and_database():
    app = W.QApplication.instance() or W.QApplication(sys.argv)
    from haps.gui.main import MainWindow
    w = MainWindow(); w.show(); app.processEvents()
    assert w.cost_tab.rowCount() > 3 and w.ae_tab.rowCount() > 3 and w.go_tab.rowCount() > 3 and w.db_pub.rowCount() > 10
    assert w.db_papers.rowCount() >= 20
    for v in ("Top", "Front", "Side", "Root close-up", "Rear iso"):
        w.view_cb.setCurrentText(v); app.processEvents()
    w.exag.setChecked(True); app.processEvents()
    m0 = w.design.cl.m_total; w.resize_to_sim(); assert w.design.cl.m_total >= m0
    assert w.design.mission.soc_min >= w.design.mission.soc_floor - 2e-3
