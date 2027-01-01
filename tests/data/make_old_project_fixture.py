"""Build the "old project" test fixture with the current code.

Run once, before a change to how the main window keeps its data, to freeze
what a project saved and loaded by the code of that time looks like:

    QT_QPA_PLATFORM=offscreen python tests/data/make_old_project_fixture.py

The project is made the way a user makes one, through the app's own code:
synthetic Nu-style signals go through the loader's entry point with a run
folder holding a ``Snapshot.tuning`` and a ``.method`` file, a dilution is
set, each sample is selected and detected, exclusion bands are drawn on the
plot, and the non-linearity filter is switched on. Every stored value
therefore has the shape the app really produces.

It writes two files next to this script:

- ``old_project_v2.itproj``: the saved project (two samples).
- ``old_project_v2_expected.pkl``: the main window state right after loading
  that project with the same code, which ``tests/test_old_project_load.py``
  compares against.

Do not run it again after the data structures have changed: the point of
the fixture is that it was made by the earlier code.
"""
from __future__ import annotations

import json
import pickle
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from core.model import isotopes_by_name
from ui.dialogs import saturation as saturation_ui

PROJECT = HERE / "old_project_v2.itproj"
EXPECTED = HERE / "old_project_v2_expected.pkl"

SAMPLES = ("Au_60nm_rep1", "Soil 2709a")
ISOTOPES = {"Au": [196.966569], "Fe": [55.934942], "Ti": [47.947947]}
N_POINTS = 20000
DWELL_S = 1e-4

STATE_ATTRIBUTES = (
    "data_by_sample", "time_array_by_sample", "sample_particle_data",
    "sample_to_folder_map", "sample_parameters", "sample_detected_peaks",
    "sample_dwell_times", "sample_analysis_dates",
    "element_thresholds", "element_limits", "sample_dilutions",
    "sample_run_info", "sample_method_info", "sample_tuning_info",
    "sample_status", "detection_states", "_exclusion_regions_by_sample",
    "saturation_filter_enabled", "saturation_filtered_peaks",
    "saturation_windows",
    "saturation_excluded_time_s", "needs_initial_detection",
    "selected_isotopes", "current_sample",
)
"""Main window attributes recorded after loading, and compared by the test."""

TUNING_XML = """<?xml version="1.0" encoding="utf-8"?>
<Tuning>
  <Register AliasOrName="plasma_rfpower" Value="{rf}" />
  <Register AliasOrName="plasma_nebflow" Value="{neb}" />
  <Register AliasOrName="plasma_coolantflow" Value="13.5" />
  <Register AliasOrName="plasma_auxflow" Value="0.8" />
  <Register AliasOrName="frontendhv_vsrcfocus" Value="-150.0" />
  <Register AliasOrName="quadrupole_vdc" Value="2.5" />
  <Register AliasOrName="backendhv_vtof" Value="-2500.0" />
  <Register AliasOrName="backendhv_vdetector" Value="-1850.0" />
  <Register AliasOrName="AverageSingleIonArea" Value="38.2" />
</Tuning>
"""


def _method(k):
    return {
        "InstrumentTickFrequencyNs": 0.5,
        "Segments": [{
            "StartMass": 20.0, "EndMass": 250.0 + k,
            "AcquisitionCount": N_POINTS, "AcquisitionPeriod": 10000,
            "HexapoleConfig": {"CellEntranceVoltage": -20.0, "EntranceApertureVoltage": -40.0,
                               "ExitApertureVoltage": -40.0, "CellExitVoltage": -20.0,
                               "RfReference": 400.0},
            "QuadrupoleConfig": {"BiasVoltage": -3.0, "RfReference": 300.0, "DcReference": 0.0},
            "AutoBlankingConfig": {"IsEnabled": True, "BlankerToUse": 1, "CombineThreshold": 5,
                                   "FilterThreshold": 10, "MinBlankingWidth": 2},
            "SkipMassRanges": [{"StartMass": 39.5, "EndMass": 40.5}],
        }],
    }


def _signals(rng):
    data = {}
    for isotope in isotopes_by_name(ISOTOPES):
        s = rng.poisson(0.3, N_POINTS).astype(np.float32)
        idx = rng.choice(N_POINTS, 60, replace=False)
        s[idx] += rng.lognormal(4.0, 0.6, 60).astype(np.float32)
        data[isotope] = s
    return data


def build(w, run_root):
    """Make a two-sample project in *w* through the app's own code paths.

    Args:
        w: A freshly created ``MainWindow``.
        run_root (Path): Folder for the samples' run folders.
    """
    from PySide6.QtWidgets import QApplication

    from app import samples
    app = QApplication.instance()
    rng = np.random.default_rng(20261202)
    w.selected_isotopes = {el: list(m) for el, m in ISOTOPES.items()}
    for k, name in enumerate(SAMPLES):
        folder = run_root / f"run_{k}" / name
        folder.mkdir(parents=True)
        (folder / "Snapshot.tuning").write_text(TUNING_XML.format(rf=1550 + 10 * k, neb=1.02 + k / 100))
        (folder / "run.method").write_text(json.dumps(_method(k)))
        w.sample_to_folder_map[name] = str(folder)
        stamp = f"2026-11-2{k}T14:32:05"
        run_info = {"SegmentInfo": [{"Num": 1, "AcquisitionPeriodNs": 10000,
                                     "AcquisitionTriggerDelayNs": 0}],
                    "NumAccumulations1": 10, "NumAccumulations2": 1,
                    "AnalysisDateTime": stamp}
        samples.fill(w, name, _signals(rng), run_info, np.arange(N_POINTS) * DWELL_S, stamp)
        w.needs_initial_detection.add(name)
    w.sample_table.refresh()
    for k, name in enumerate(SAMPLES):
        w.set_sample_dilution(name, 10.0 * (k + 1))
    for k, name in enumerate(SAMPLES):
        w.on_sample_selected(w.sample_table.item(k, 0))
        app.processEvents()
        w.detect_particles()
        app.processEvents()
        w.plot_widget.add_exclusion_region(0.05 + k / 100, 0.08 + k / 100, scope="sample")
        w.plot_widget.add_exclusion_region(1.20, 1.25, scope="element")
        app.processEvents()
    w.saturation_remove = True
    saturation_ui.on_toggled(w, True)
    app.processEvents()
    w.on_sample_selected(w.sample_table.item(0, 0))
    app.processEvents()


def snapshot(w):
    """The recorded part of a main window's state, as plain Python objects.

    Args:
        w: The main window.

    Returns:
        dict: ``{attribute: value}`` for :data:`STATE_ATTRIBUTES`, with dicts,
        lists and sets copied into plain types.
    """
    def plain(v):
        if isinstance(v, np.ndarray):
            return np.array(v, copy=True)
        if hasattr(v, "to_dicts"):
            return v.to_dicts()
        if isinstance(v, dict) or (hasattr(v, "items") and hasattr(v, "keys")):
            return {k: plain(x) for k, x in v.items()}
        if isinstance(v, tuple):
            return tuple(plain(x) for x in v)
        if isinstance(v, list):
            return [plain(x) for x in v]
        if isinstance(v, (set, frozenset)):
            return set(v)
        return v
    return {name: plain(getattr(w, name, None)) for name in STATE_ATTRIBUTES}


def main():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
    from save_export import fast_project_io as fio

    with tempfile.TemporaryDirectory(prefix="itk_old_project_") as tmp:
        w = MainWindow()
        build(w, Path(tmp))
        assert fio.save_project_v2(PROJECT, w, include_reserve=False)
        w.unsaved_changes = False
        w.close()

    loaded = MainWindow()
    fio.load_project_v2(PROJECT, loaded)
    with open(EXPECTED, "wb") as f:
        pickle.dump(snapshot(loaded), f, protocol=pickle.HIGHEST_PROTOCOL)
    loaded.unsaved_changes = False
    loaded.close()
    print(f"wrote {PROJECT.name} ({PROJECT.stat().st_size:,} bytes) and {EXPECTED.name}")


if __name__ == "__main__":
    main()
