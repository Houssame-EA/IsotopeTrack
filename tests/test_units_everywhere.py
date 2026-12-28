"""The units of the Settings in the windows and the files that are not a figure."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from save_export.concentrations import titled, written
from tools.particle_filter import ParticleFilterDialog, summarize_config
from ui.dialogs.calibration_info import CalibrationInfoDialog
from utils.unit import ExportUnits, units

SMALL = ExportUnits(mass_unit="pg", moles_unit="amol", diameter_unit="µm", concentration_unit="ng/L")


def fits():
    """What the sensitivity gives for an isotope, per ppb."""
    line = {"slope": 40000.0, "intercept": 10.0, "bec": 0.5, "lod": 0.002, "loq": 0.02, "r_squared": 0.999,
            "y_fit": [0.0]}
    return {"Ionic Calibration": {"56Fe": {"simple": line, "zero": line, "density": 7.874}}}


def test_calibration_info(project_window):
    """The titles followed the units, and the numbers of the sensitivity did not."""
    dialog = CalibrationInfoDialog(fits(), [], {"56Fe": "Simple linear"}, project_window)
    model = dialog.model

    def row():
        return {model.headerData(column, Qt.Orientation.Horizontal): model.index(0, column).data()
                for column in range(model.columnCount())}

    assert (row()["Slope (cps/ppb)"], row()["BEC (ppb)"], row()["LOD (ppb)"]) == ("40,000", "0.5", "0.002")
    units.set(SMALL)
    now = row()
    assert (now["Slope (cps per ng/L)"], now["BEC (ng/L)"], now["LOD (ng/L)"], now["LOQ (ng/L)"]) == (
        "40", "500", "2", "20")
    dialog.close()


@pytest.mark.parametrize("chosen, lod, slope", [
    (ExportUnits(), ("LOD (ppb)", "0.50"), "4.00e+04"), (SMALL, ("LOD (ng/L)", "500"), "4.00e+01")])
def test_the_concentrations_of_the_files(chosen, lod, slope):
    units.set(chosen)
    assert (titled("LOD (ppb)"), written(0.5, ".2f")) == lod
    assert written(40000.0, ".2e", per=True) == slope
    assert written(None, ".2f") == "N/A"


def test_a_background_that_is_saved_in_ppt():
    assert titled("Background (ppt)") == "Background (ppt)" and written(12.5, ".5f", "ppt") == "12.50000"
    units.set(ExportUnits(concentration_unit="ppm"))
    assert titled("Background (ppt)") == "Background (ppm)" and written(12.5, ".5f", "ppt") == "1.25e-05"


def test_the_particle_filter():
    """A mass is typed in the chosen unit, and kept in fg."""
    QApplication.instance() or QApplication([])
    particles = [{"elements": {"60Ni": 5.0}, "element_mass_fg": {"60Ni": mass}, "source_sample": "S"}
                 for mass in (100.0, 300.0)]
    sample = {"type": "sample_data", "sample_name": "S", "particle_data": particles, "data": {"S": {}},
              "selected_isotopes": [{"label": "60Ni", "symbol": "Ni", "mass": 60}], "total_particles": 2,
              "concentration_meta": {"S": {}}, "parent_window": None}
    kept = {"composition": {"enabled": True, "mode": "AND",
                            "isotopes": [{"label": "60Ni", "symbol": "Ni", "mass": 60}]},
            "count": {"enabled": False, "op": "min", "value": 2},
            "threshold": {"enabled": True, "unit": "element_mass_fg", "values": {"60Ni": 1234.567}},
            "particle_data": {"enabled": True, "mass": {"enabled": True, "expr": "at_least", "min": 1234.567,
                                                        "max": None},
                              "counts": {"enabled": True, "expr": "at_most", "min": None, "max": 1234.567}}}
    units.set(SMALL)
    dialog = ParticleFilterDialog(None, [sample], sample_filters={"S": kept})
    dialog._load_pane("S")
    assert dialog._thr_spins["60Ni"].text() == "1.234567  pg"
    assert dialog._pd_fields["mass"]["edit_min"].text() == "1.234567"
    assert dialog._pd_fields["counts"]["edit_max"].text() == "1234.567"
    config = dialog._pane_config()
    assert config["threshold"]["values"] == {"60Ni": 1234.567}
    assert config["particle_data"] == kept["particle_data"]
    assert "M≥1.234567pg" in summarize_config(kept)
    dialog._pd_fields["mass"]["edit_min"].setText("0.2")
    assert dialog._pane_config()["particle_data"]["mass"]["min"] == 200.0
    dialog.close()
