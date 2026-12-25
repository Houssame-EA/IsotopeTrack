"""Instrument settings, notch filter and analysis time of a TOFWERK file."""

import h5py
import numpy as np
import pytest

from loading import nu_blanking, tofwerk_loading
from loading.instrument_tuning import read_tuning
from loading.sample_reader import SampleReader
from loading.tofwerk_loading import read_tofwerk_masses, tofwerk_analysis_time
from loading.tofwerk_tuning import (near_notch, notch_blanking, notch_masses_text, parse_channel,
                                    read_tofwerk_tuning)

ICAP = {"Plasma Power (W) [0;1600]": 1550.0, "Plasma Power (W) monitor": (1548.0, 1550.0),
        "Nebulizer Flow (lmin) [0;1.5]": 1.09, "Nebulizer Flow (lmin) monitor": (1.08, 1.10),
        "Analyzer Pressure (mbar) monitor": (5.1e-7, 5.3e-7),
        "CCT Bias (V) [-35;35]": -2.0}
TPS2 = {"MCP target [V]": 1950.0, "MCP monitor [V]": (1947.0, 1947.4),
        "MCP current limit flag": 0.0,
        "QUAD1_RFAMPL target [V]": 385.0, "QUAD1_RFFREQ target [Hz]": 4.25e6,
        "QUAD1_REXAMPL1 target [V]": 1.2, "QUAD1_REXMASSE1 target [Th]": 39.0,
        "QUAD1_REXAMPL2 target [V]": 1.15, "QUAD1_REXMASSE2 target [Th]": 31.0,
        "QUAD1_REXAMPL3 target [V]": 1.5, "QUAD1_REXMASSE3 target [Th]": 34.05,
        "QUAD1_REXAMPL4 target [V]": 2.0, "QUAD1_REXMASSE4 target [Th]": 29.0}
PEAKS = [("[27Al]+", 26.981), ("[28Si]+", 27.976), ("[29Si]+", 28.976), ("[30Si]+", 29.973),
         ("[31P]+", 30.973), ("[39K]+", 38.963), ("[41K]+", 40.961), ("[56Fe]+", 55.934)]


def write_file(path, tps2=TPS2, icap=ICAP, log=True, single_ion=True):
    """Write a small file laid out like the ones TofPilot saves."""
    points = 40
    with h5py.File(path, "w") as h5:
        for key, value in (("NbrWaveforms", 66), ("NbrBlocks", 1), ("NbrMemories", 1), ("NbrCubes", 1)):
            h5.attrs[key] = np.array([value])
        h5.attrs["HDF5 File Creation Time"] = np.bytes_("13.12.2022 15:42:14")
        h5.attrs["TofPilot Version"] = np.bytes_("2.11.3.0")
        timing = h5.create_group("TimingData")
        timing.attrs["TofPeriod"] = np.array([30300])
        timing.attrs["LocalTimeOffsetToUTC"] = np.array([-5.0])
        full = h5.create_group("FullSpectra")
        full.attrs["Single Ion Signal"] = np.array([2.38])
        full.attrs["SampleInterval"] = np.array([6.25e-10])
        table = np.array([(n.encode(), m, m - 0.05, m + 0.05) for n, m in PEAKS],
                         dtype=[("label", "S32"), ("mass", "f8"), ("lower integration limit", "f8"),
                                ("upper integration limit", "f8")])
        peak = h5.create_group("PeakData")
        peak["PeakTable"] = table
        peak["PeakData"] = np.random.default_rng(0).poisson(1.0, (points, 5, 1, len(PEAKS))).astype("f4")
        method = h5.create_group("QuantData")
        method.attrs["TuneSettings"] = np.bytes_("Liquid_STDS")
        method.attrs["DilutionFactor"] = np.array([1.0])
        method.attrs["LiquidFlow"] = np.array([np.nan])
        for name, channels in (("ICAP", icap), ("TPS2", tps2)):
            if not channels:
                continue
            group = h5.create_group(name)
            group["TwInfo"] = np.array([k.encode() for k in channels], dtype="S256")
            group["TwData"] = np.column_stack([
                np.linspace(*v, points) if isinstance(v, tuple) else np.full(points, v)
                for v in channels.values()])
        if log:
            entry = np.zeros(1, dtype=[("timestamp", "i8"), ("timestring", "S26"), ("logtext", "S256")])
            entry["timestring"] = b"2022-12-13T15:42:14-05:00"
            h5.create_group("AcquisitionLog")["Log"] = entry
        if single_ion:
            ion = h5.create_group("SingleIon")
            ion.attrs["DateTime"] = np.bytes_("2022-11-09T13:07:27.8655639-05:00")
            ion["Data"] = np.array([[1.0, 3.0], [2.0, 5.0]])
    return path


@pytest.fixture
def tofwerk_file(tmp_path):
    return write_file(tmp_path / "sample.h5")


@pytest.mark.parametrize("label, expected", [
    ("Plasma Power (W) [0;1600]", ("Plasma Power", "W", False)),
    ("Plasma Power (W) monitor", ("Plasma Power", "W", True)),
    ("CCT1 Flow (mlmin) [0;10]", ("CCT1 Flow", "mL/min", False)),
    ("MCP target [V]", ("MCP", "V", False)),
    ("HV neg monitor [V]", ("HV neg", "V", True)),
    ("IONMODE target [-]", ("IONMODE", "", False)),
    ("MCP current limit flag", ("MCP current limit flag", "", False)),
])
def test_channel_names_are_split(label, expected):
    assert parse_channel(label) == expected


def test_settings_and_readbacks_are_read(tofwerk_file):
    tuning = read_tuning(str(tofwerk_file))
    power = tuning["readings"]["ICAP/Plasma Power"]
    assert power["set"] == 1550.0 and power["measured"] == pytest.approx(1549.0)
    assert (power["low"], power["high"], power["unit"]) == (1548.0, 1550.0, "W")
    assert tuning["readings"]["TPS2/MCP"]["set"] == 1950.0
    assert tuning["method"] == {"tune": "Liquid_STDS", "dilution": 1.0}
    assert tuning["single_ion"]["ions"] == 8
    assert tuning["single_ion"]["days_before"] == pytest.approx(34.1, abs=0.05)
    assert tuning["notches"] == [29.0, 31.0, 34.05, 39.0]


def test_a_notch_that_is_off_is_left_out(tmp_path):
    off = {**TPS2, "QUAD1_REXAMPL2 target [V]": 0.0}
    assert read_tofwerk_tuning(write_file(tmp_path / "a.h5", off))["notches"] == [29.0, 34.05, 39.0]
    no_rf = {**TPS2, "QUAD1_RFAMPL target [V]": 0.0}
    tuning = read_tofwerk_tuning(write_file(tmp_path / "b.h5", no_rf))
    assert tuning["notches"] == [] and notch_blanking(tuning) is None


def test_isotopes_next_to_a_notch_are_attenuated():
    notches = [29.0, 31.0, 34.05, 39.0]
    assert notch_masses_text(notches) == "28–32, 34–35, 38–40"
    assert near_notch(27.977, notches) and near_notch(38.964, notches)
    assert not near_notch(26.982, notches) and not near_notch(40.962, notches)


def test_analysis_time_from_the_log_or_the_file_date(tmp_path, tofwerk_file):
    assert tofwerk_analysis_time(tofwerk_file) == "2022-12-13T15:42:14-05:00"
    assert tofwerk_analysis_time(write_file(tmp_path / "c.h5", log=False)) == "2022-12-13T15:42:14-05:00"


def test_files_without_instrument_groups_still_load(tmp_path):
    path = write_file(tmp_path / "bare.h5", tps2=None, icap=None, log=False, single_ion=False)
    tuning = read_tuning(path)
    assert tuning["readings"] == {} and tuning["notches"] == []
    assert read_tuning(tmp_path / "missing.h5") is None
    assert read_tuning(None) is None


def test_loading_keeps_the_analysis_time(tofwerk_file):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    reader = SampleReader(str(tofwerk_file), {"56Fe": 55.934}, "sample")
    _data, run_info, _time, date = reader.process_tofwerk_data()
    assert date == run_info["AnalysisDateTime"] == "2022-12-13T15:42:14-05:00"


def test_the_periodic_table_marks_the_notch_filter(tofwerk_file):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from widget.periodic_table_widget import PeriodicTableWidget
    table = PeriodicTableWidget()
    masses = [m for _n, m in PEAKS]
    table.update_available_masses(masses)
    table.set_sample_context("run", masses, notch_blanking(read_tuning(tofwerk_file)))

    assert table.buttons["Si"].blank_mark == table.buttons["P"].blank_mark == "notched"
    potassium = table.buttons["K"]
    assert potassium.isEnabled() and potassium.blank_mark == "part_notched"
    assert "39K" in potassium.toolTip() and "41K" not in potassium.toolTip()
    assert list(potassium.isotope_display.mass_notes.values()) == ["notch filter"]
    assert table.buttons["Fe"].blank_mark is None and table.buttons["Al"].blank_mark is None
    shown = {kind for kind, icon, _label in table._legend_rows if not icon.isHidden()}
    assert shown == {"notched", "part_notched", "off", "elsewhere"}

    table.set_sample_context("nu", masses, {"fixed": [(27.5, 33.0)], "auto": [], "total_acquisitions": 10})
    assert table.buttons["Si"].blank_mark == "blanked"
    shown = {kind for kind, icon, _label in table._legend_rows if not icon.isHidden()}
    assert shown == {"blanked", "auto", "off", "elsewhere"}
    table.close()


def _window_text(run_info, tuning, masses):
    from PySide6.QtWidgets import QApplication, QLabel
    QApplication.instance() or QApplication([])
    from tools.info_file import FileInfoDialog
    dialog = FileInfoDialog("run", run_info, None, np.arange(200) * 0.002, masses,
                            tuning_info=tuning, blanking=notch_blanking(tuning))
    texts = [label.text() for label in dialog.findChildren(QLabel)]
    dialog._rebuild()
    dialog.close()
    return texts


def test_method_information_opens_for_tofwerk(tofwerk_file):
    masses = [m for _n, m in PEAKS]
    run_info = {"DataFormat": "TOFWERK", "DwellTime": 0.002}
    texts = _window_text(run_info, read_tuning(tofwerk_file), masses)
    assert not any("Error" in t for t in texts)
    assert "1550 / 1549" in texts and "1950 / 1947.2" in texts
    assert "29, 31, 34.05, 39" in texts and "Si, P" in texts and "K (39)" in texts
    assert "5.2 × 10⁻⁷" in texts and "1.080 – 1.100" in texts
    assert "2022-12-13  15:42:14" in texts


def test_method_information_without_the_original_file():
    texts = _window_text({"DataFormat": "TOFWERK", "DwellTime": 0.002}, None, [55.934])
    assert not any("Error" in t for t in texts)
    assert any("not found" in t for t in texts)


def test_nu_flags_are_unchanged():
    flags = nu_blanking.mass_flags([30.0, 50.0], {"fixed": [(27.0, 33.0)], "auto": [], "total_acquisitions": 5})
    assert flags[30.0]["blanked"] and not flags[50.0]["blanked"]
    assert not flags[30.0]["notched"]


@pytest.fixture
def stored_in_chunks(tmp_path):
    """A file whose signals are compressed in chunks, as TofPilot writes them."""
    path = write_file(tmp_path / "chunks.h5")
    signals = np.random.default_rng(1).poisson(1.0, (101, 1, 5, len(PEAKS))).astype("f4")
    with h5py.File(path, "a") as h5:
        del h5["PeakData"]["PeakData"]
        h5["PeakData"].create_dataset("PeakData", data=signals, chunks=(4, 1, 5, len(PEAKS)),
                                      compression="gzip")
    return path, signals


def test_masses_are_read_without_the_signals(tofwerk_file):
    """The list of masses comes from the small peak table, also without a mass column."""
    with h5py.File(tofwerk_file, "a") as h5:
        del h5["PeakData"]["PeakData"]
    assert SampleReader.get_masses_only(str(tofwerk_file)).tolist() == [m for _, m in PEAKS]
    with h5py.File(tofwerk_file, "a") as h5:
        del h5["PeakData"]["PeakTable"]
        h5["PeakData"]["PeakTable"] = np.array([(b"27.5",), (b"55.9",)], dtype=[("label", "S32")])
    assert read_tofwerk_masses(tofwerk_file).tolist() == [27.5, 55.9]


@pytest.mark.parametrize("block", [1, 1000, 10 ** 9])
def test_signals_read_in_blocks_are_the_same(stored_in_chunks, monkeypatch, block):
    """Any block size and any choice of peaks gives the same numbers."""
    path, signals = stored_in_chunks
    monkeypatch.setattr(tofwerk_loading, "READ_BLOCK_BYTES", block)
    steps = []
    data, info, _dwell = tofwerk_loading.read_tofwerk_file(path, progress_callback=steps.append)
    expected = signals.reshape(-1, len(PEAKS)) * 66
    assert np.array_equal(np.stack([data[n] for n in data.dtype.names], axis=1), expected)
    assert len(info) == len(PEAKS) and steps == sorted(steps) and steps[-1] == 1.0
    some, info, _dwell = tofwerk_loading.read_tofwerk_file(path, idx=np.array([1, 7]))
    assert some.dtype.names == ("[28Si]+", "[56Fe]+") and len(info) == 2
    assert np.array_equal(some["[56Fe]+"], expected[:, 7])


def test_only_the_chosen_isotopes_are_kept(stored_in_chunks):
    """Two isotopes next to the same peak get the same signal, a missing one gets none."""
    path, signals = stored_in_chunks
    masses = {"56Fe": 55.934, "28Si": 27.977, "N2": 28.1, "200Hg": 200.0}
    data, _info, times, _date = SampleReader(str(path), masses, "s").read()
    expected = signals.reshape(-1, len(PEAKS)) * 66
    assert list(data) == ["56Fe", "28Si", "N2"] and times.size == 505
    assert np.array_equal(data["56Fe"], expected[:, 7])
    assert np.array_equal(data["28Si"], expected[:, 1]) and np.array_equal(data["N2"], expected[:, 1])
    with pytest.raises(ValueError, match="No matching masses"):
        SampleReader(str(path), {"200Hg": 200.0}, "s").read()


def test_integrated_signals_of_some_peaks(tofwerk_file):
    """A file without peak data is integrated for the chosen peaks only, with the same result."""
    with h5py.File(tofwerk_file, "a") as h5:
        del h5["PeakData"]["PeakData"]
        full = h5["FullSpectra"]
        full.attrs["MassCalibMode"] = np.array([0])
        full.attrs["MassCalibration p1"] = np.array([1000.0])
        full.attrs["MassCalibration p2"] = np.array([0.0])
        full["TofData"] = np.random.default_rng(2).random((6, 1, 2, 8000)).astype("f4")
    data, _info, _dwell = tofwerk_loading.read_tofwerk_file(tofwerk_file)
    some, _info, _dwell = tofwerk_loading.read_tofwerk_file(tofwerk_file, idx=np.array([0, 5]))
    assert np.array_equal(some["[27Al]+"], data["[27Al]+"])
    assert np.array_equal(some["[39K]+"], data["[39K]+"])


def test_switching_samples_reads_no_signals(tmp_path, monkeypatch):
    """After the import, a click on a sample does not go back to its file."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
    files = [str(write_file(tmp_path / f"{n}.h5")) for n in "ab"]
    window = MainWindow()
    window.import_samples(files)
    window.handle_isotopes_selected({"Fe": [55.934]})
    assert window.sample_tuning_info["b"]["notches"] == [29.0, 31.0, 34.05, 39.0]
    window.on_sample_selected(window.sample_table.item(1, 0))
    window.on_sample_selected(window.sample_table.item(0, 0))

    def no_reading(*_args, **_kwargs):
        pytest.fail("the file was opened again")

    monkeypatch.setattr(h5py, "File", no_reading)
    window.on_sample_selected(window.sample_table.item(1, 0))
    assert window.current_sample == "b" and "56Fe" in window.data
    window.periodic_table_widget.close()
    window.unsaved_changes = False
    window.close()
