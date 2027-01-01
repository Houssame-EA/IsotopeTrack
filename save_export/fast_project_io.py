from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ui.main_window import MainWindow

import hashlib
import io
import json
import os
import pickle
import gzip
import zipfile
import time
import logging
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import QCoreApplication
from app import coincidence, isotopes
from app.samples import take_waiting_files
from calibration_methods import calibration_registry
from core.io import isotopes as isotope_names
from core.io import sample_info
from core.io.particles import pickled, to_project
from core.model import MassRules, ParticleTable, Signals, kept, part_of
from core.model.signals import PackedSignal
from loading.sample_reader import source_kind
from save_export.isotope_reserve import ReserveSource, write_sample_reserve, SOURCE_NONE
from save_export.calibration_store import snapshot_state, te_snapshot_state, write_ionic_data
from save_export.te_store import write_te_data
from save_export.project_reader import MEASURED, read_project
from ui.progress import each_in_background, run_in_background
from utils.garbage import give_back_memory
_itk_log = logging.getLogger("IsotopeTrack.save_export.fast_project_io")

logger = logging.getLogger("IsotopeTrack.save_export.fast_project_io")


FORMAT_V2_MAGIC = b"ITPROJ_V2\n"
FORMAT_V1_GZIP_MAGIC = b"\x1f\x8b"


# ---------------------------------------------------------------------------
#  V2 SAVE
# ---------------------------------------------------------------------------

def build_metadata(mw: MainWindow):
    """Build the light (non-array) project metadata dict for the v2 format.

    Contains every persisted attribute except the per-sample raw signal arrays
    and the columnar particle data, which are stored separately. Shared by the
    full project save and the lightweight autosave so the two never drift apart.

    ``folder_paths`` is for version 1.15 and older, which read isotopes from
    the runs only when it names some.
    """
    metadata = {
        'format_version': 2,
        'selected_isotopes': mw.selected_isotopes,
        'sample_parameters': mw.sample_parameters,
        'sample_detected_peaks': mw.sample_detected_peaks,
        'sample_dwell_times': mw.sample_dwell_times,
        'isotope_method_preferences': mw.isotope_method_preferences,
        'sample_analysis_dates': mw.sample_analysis_dates,
        'element_thresholds': mw.element_thresholds,
        'element_limits': getattr(mw, 'element_limits', {}),
        'calibration_results': mw.calibration_results,
        'average_transport_rate': mw.average_transport_rate,
        'selected_transport_rate_methods': mw.selected_transport_rate_methods,
        'current_sample': mw.current_sample,
        'sample_to_folder_map': {k: str(v) for k, v in mw.sample_to_folder_map.items()},
        'overlap_threshold_percentage': mw.overlap_threshold_percentage,
        'coincidence_method': mw.coincidence_method,
        'coincidence_rules': mw.coincidence_rules,
        'mass_rules': mw.mass_rules.to_project(),
        '_global_sigma': mw._global_sigma,
        '_sigma_mode': getattr(mw, '_sigma_mode', 'global'),
        '_exclusion_regions_by_sample': getattr(mw, '_exclusion_regions_by_sample', {}),
        'sample_run_info': getattr(mw, 'sample_run_info', {}),
        'sample_method_info': getattr(mw, 'sample_method_info', {}),
        'sample_tuning_info': getattr(mw, 'sample_tuning_info', {}),
        'sample_details': sample_info.to_project(mw.samples),

        'element_mass_fractions': mw.mass_fraction_service.element_mass_fractions,
        'element_densities': mw.mass_fraction_service.element_densities,
        'element_molecular_weights': mw.mass_fraction_service.element_molecular_weights,
        'sample_mass_fractions': mw.mass_fraction_service.sample_mass_fractions,
        'sample_densities': mw.mass_fraction_service.sample_densities,
        'sample_molecular_weights': mw.mass_fraction_service.sample_molecular_weights,
        'element_formulas': mw.mass_fraction_service.element_formulas,
        'sample_formulas': mw.mass_fraction_service.sample_formulas,

        'sample_dilutions': getattr(mw, 'sample_dilutions', {}),
        'sample_status': getattr(mw, 'sample_status', {}),
        'detection_states': getattr(mw, 'detection_states', {}),
        'transport_rate_methods': getattr(mw, 'transport_rate_methods', calibration_registry.default_transport_labels()),
        'all_masses': getattr(mw, 'all_masses', None),
        'folder_paths': [str(path) for path in mw.sample_to_folder_map.values()
                         if path and source_kind(path) != "data"],
        'element_parameter_hashes': getattr(mw, 'element_parameter_hashes', {}),
        'multi_element_particles': getattr(mw, 'multi_element_particles', []),
        'needs_initial_detection': list(getattr(mw, 'needs_initial_detection', set())),
        'sidebar_width': getattr(mw, 'sidebar_width', 200),
        'sidebar_visible': getattr(mw, 'sidebar_visible', True),
        'saturation_filter_enabled': getattr(mw, 'saturation_filter_enabled', False),
        'saturation_remove': getattr(mw, 'saturation_remove', True),
        'saturation_on_curve': getattr(mw, 'saturation_on_curve', False),
        'saturation_shapes': getattr(mw, 'saturation_shapes', {}),
        'saturation_limit_overrides': getattr(mw, 'saturation_limit_overrides', {}),
        'saturation_sample_limits': getattr(mw, 'saturation_sample_limits', {}),
        'saturation_filtered_peaks': getattr(mw, 'saturation_filtered_peaks', {}),
        'saturation_windows': getattr(mw, 'saturation_windows', {}),
        'saturation_excluded_time_s': getattr(mw, 'saturation_excluded_time_s', {}),
        'sample_flow_rate_ul_s': getattr(mw, 'sample_flow_rate_ul_s', None),
        'sample_flow_rate_unit': getattr(mw, 'sample_flow_rate_unit', 'µL/min'),
        'ionic_session': snapshot_state(mw),
        'te_session': te_snapshot_state(mw),
    }

    sia_manager = getattr(mw, 'sia_manager', None)
    if sia_manager is not None and hasattr(sia_manager, 'export_state'):
        sia_state = sia_manager.export_state()
        if sia_state is not None:
            metadata['sia_state'] = sia_state

    if hasattr(mw, 'canvas_results_dialog') and mw.canvas_results_dialog is not None:
        try:
            canvas = mw.canvas_results_dialog
            if hasattr(canvas, 'canvas') and hasattr(canvas.canvas, 'scene'):
                scene = canvas.canvas.scene
                if hasattr(scene, 'serialize_workflow'):
                    metadata['canvas_workflow'] = scene.serialize_workflow()
                else:
                    from save_export.project_manager import ProjectManager
                    pm = ProjectManager(mw)
                    metadata['canvas_workflow'] = pm._serialize_canvas_state()
        except Exception as e:
            logger.warning(f"Could not serialize canvas workflow: {e}")

    return isotope_names.to_project(metadata, mw.selected_isotopes)


def _read_spectrum(folder_path):
    """Read a sample's resolved spectrum from its run folder, or None when out of reach.

    Args:
        folder_path (str | Path | None): The sample's raw data folder.

    Returns:
        dict | None: ``{'spectrum', 'n_snapshots'}`` as the main window keeps it.
    """
    if not folder_path:
        return None
    try:
        from loading.spectrum import read_sample_spectrum
        return read_sample_spectrum(folder_path)
    except Exception:
        logger.exception(f"Could not read the resolved spectrum from {folder_path}")
        return None


ARRAY_FINGERPRINT_VERSION = 1


def _array_digest(arr):
    """Checksum of one array's dtype, shape and bytes.

    Args:
        arr (array-like): Signal or time array.

    Returns:
        str | None: Hex digest, or None for arrays whose bytes cannot be read
        directly (object arrays), which are then always written again.
    """
    a = np.ascontiguousarray(np.asarray(arr))
    if a.dtype.hasobject:
        return None
    h = hashlib.blake2b(digest_size=16)
    h.update(f"{a.dtype.str}|{a.shape}|".encode())
    h.update(memoryview(a.reshape(-1)).cast('B'))
    return h.hexdigest()


def _signal_digest(signals, name):
    """Checksum of a signal, see :func:`_array_digest`; it is worked out once and then known.

    Args:
        signals (Mapping): The signals of a sample.
        name (str | float): The isotope, or the mass.
    """
    signal = kept(signals, name)
    if not isinstance(signal, PackedSignal):
        return _array_digest(signal)
    if signal.digest is None:
        signal.digest = _array_digest(signal.array())
    return signal.digest


def fingerprint_sample_arrays(sample_names, data_by_sample, time_array_by_sample, measured=None):
    """Checksum of everything each sample stores in ``arrays/<sample>.npz``.

    Two saves of a sample with the same checksum write the same arrays, so
    the second one can copy the stored entry instead of compressing again.
    The arrays of all samples are hashed in parallel threads.

    Args:
        sample_names (list[str]): Samples to fingerprint.
        data_by_sample (dict): ``{sample: {mass: signal}}``.
        time_array_by_sample (dict): ``{sample: time array}``.
        measured (dict | None): ``{sample: {isotope: signal}}`` before an
            isobaric correction.

    Returns:
        dict[str, str]: ``{sample: checksum}`` for samples whose arrays can
        all be fingerprinted.
    """
    jobs = []
    for name in sample_names:
        time_arr = time_array_by_sample.get(name)
        if time_arr is not None:
            jobs.append((name, '__time__', partial(_array_digest, time_arr)))
        signals, before = data_by_sample.get(name) or {}, (measured or {}).get(name) or {}
        jobs += [(name, f"mass_{mass:.6f}", partial(_signal_digest, signals, mass)) for mass in signals]
        jobs += [(name, f"{MEASURED}{isotope}", partial(_signal_digest, before, isotope)) for isotope in before]
    if not jobs:
        return {}
    workers = max(1, min(len(jobs), os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        digests = list(pool.map(lambda job: job[2](), jobs))
    parts = {}
    for (name, key, _), digest in zip(jobs, digests):
        parts.setdefault(name, []).append((key, digest))
    out = {}
    for name, items in parts.items():
        if any(d is None for _, d in items):
            continue
        h = hashlib.blake2b(digest_size=16)
        h.update(f"v{ARRAY_FINGERPRINT_VERSION}".encode())
        for key, digest in items:
            h.update(f"\n{key}:{digest}".encode())
        out[name] = h.hexdigest()
    return out


def _write_sample_arrays(zf, entry, sample_data, time_arr, measured=None):
    """Compress one sample's time array and signals into ``arrays/<sample>.npz``.

    Args:
        zf (zipfile.ZipFile): Destination archive opened for writing.
        entry (str): Entry path inside the zip.
        sample_data (dict): ``{mass: signal}`` of the sample.
        time_arr (np.ndarray | None): Time array of the sample.
        measured (dict | None): Signal of each isotope that has an isobaric
            correction as it was measured. Version 1.15 and older leave these
            out.
    """
    if not sample_data and time_arr is None:
        return
    arrays_dict = {}
    if time_arr is not None:
        arrays_dict['__time__'] = np.asarray(time_arr)
    mass_keys = []
    for mass_key, arr in sample_data.items():
        safe_key = f"mass_{mass_key:.6f}"
        arrays_dict[safe_key] = np.asarray(arr)
        mass_keys.append((safe_key, float(mass_key)))
    for isotope, arr in (measured or {}).items():
        arrays_dict[f"{MEASURED}{isotope}"] = np.asarray(arr)
    arrays_dict['__mass_keys__'] = np.array([mk for _, mk in mass_keys], dtype=np.float64)
    arrays_dict['__mass_safe_keys__'] = np.array([sk for sk, _ in mass_keys], dtype='U50')
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays_dict)
    zf.writestr(entry, buf.getvalue())


def _archive_part_sizes(zf):
    """Stored size and entry count of each top-level part of an archive.

    Args:
        zf (zipfile.ZipFile): Archive being written.

    Returns:
        dict[str, tuple[int, int]]: ``{part: (bytes, entries)}``, where the part
        is the first folder of the entry path, or the entry name itself.
    """
    parts = {}
    for info in zf.infolist():
        part = info.filename.split('/', 1)[0]
        size, count = parts.get(part, (0, 0))
        parts[part] = (size + info.compress_size, count + 1)
    return parts


def _report_sample_memory(mw, reason):
    """Log the samples' memory; never lets a measuring error reach the save or load."""
    try:
        from tools.memory_probe import report_samples
        report_samples(mw, reason)
    except Exception:
        logger.exception("Could not measure the samples' memory")


class _SaveTimer:
    """Time spent in each stage of a project save, written to the log.

    Each call to :meth:`mark` closes the stage running since the previous
    mark. Stages with the same name add up.
    """

    def __init__(self):
        self._last = time.perf_counter()
        self.stages = {}

    def mark(self, name):
        """Close the running stage under *name*.

        Args:
            name (str): Stage name.
        """
        now = time.perf_counter()
        self.stages[name] = self.stages.get(name, 0.0) + (now - self._last)
        self._last = now

    def report(self, filepath, include_reserve):
        """One log line with each stage's time, its share, and the file size.

        Args:
            filepath (Path): Saved project.
            include_reserve (bool): Whether this was a full save or an autosave.

        Returns:
            str: The line written to the log.
        """
        total = sum(self.stages.values()) or 1e-9
        parts = ", ".join(f"{k} {v:.2f}s ({100 * v / total:.0f}%)"
                          for k, v in sorted(self.stages.items(), key=lambda kv: -kv[1]))
        try:
            size = f"{Path(filepath).stat().st_size / 1e6:.1f} MB"
        except OSError:
            size = "unknown size"
        kind = "full save" if include_reserve else "autosave"
        line = f"Save timing ({kind}, {total:.2f}s, {size}): {parts}"
        logger.info(line)
        return line


def save_project_v2(filepath, mw: MainWindow, progress_callback=None, include_reserve=True):
    """
    Save project in optimized v2 format.

    Uses ZIP archive with separate numpy files per sample, lz4-compressed
    pickle for metadata, and compressed columnar particles. Unless disabled, the
    mass channels that are not selected are also kept, compressed, in the
    ``reserve/`` folder of the archive (see ``isotope_reserve``), and every
    sample's resolved spectrum is stored, read from its run folder when it
    was not opened during the session.

    Args:
        filepath (str or Path): Output file path (.itproj)
        mw: MainWindow instance with all data attributes
        progress_callback (callable, optional): func(percent, message) for progress updates
        include_reserve (bool): Write the reserve of unselected isotopes and read
            the spectra not yet in memory. Autosave passes False to keep its
            snapshots small and fast; it still stores the spectra in memory.

    Returns:
        bool: True on success
    """
    filepath = Path(filepath)
    t0 = time.time()

    def _progress(pct, msg=""):
        if progress_callback:
            progress_callback(pct, msg)

    timer = _SaveTimer()
    _progress(0, "Preparing metadata...")

    metadata = build_metadata(mw)
    timer.mark("build metadata")

    _progress(10, "Compressing metadata...")

    try:
        import lz4.frame as lz4f
        meta_pkl = pickled(metadata)
        meta_compressed = lz4f.compress(meta_pkl)
        compression_lib = 'lz4'
    except ImportError:
        logger.warning("lz4 not installed, falling back to gzip for metadata. Possiblity to experience lag during autosave")
        meta_pkl = pickled(metadata)
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=1) as gz:
            gz.write(meta_pkl)
        meta_compressed = buf.getvalue()
        compression_lib = 'gzip'

    del metadata, meta_pkl
    timer.mark("compress metadata")
    signals = {name: isotope_names.signals_to_project(channels, mw.selected_isotopes)
               for name, channels in mw.data_by_sample.items()}
    measured = {name: part_of(before, [isotope for isotope in before if isotope in mw.data_by_sample.get(name, ())])
                for name, before in mw._isobaric_raw_backup.items()}
    sample_names = list(signals)
    total_samples = len(sample_names)

    tmp_path = filepath.with_suffix('.itproj.tmp')

    try:
        with zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_STORED) as zf:
            zf.writestr('__format__', 'ITPROJ_V2')

            zf.writestr('metadata.dat', meta_compressed)
            del meta_compressed
            timer.mark("write metadata")

            _progress(13, "Checking which samples changed...")
            array_fingerprints = fingerprint_sample_arrays(
                sample_names, signals, mw.time_array_by_sample, measured)
            timer.mark("raw signals checksum")
            array_source = ReserveSource(getattr(mw, '_project_filepath', None))
            saved_fingerprints = array_source.manifest.get('array_fingerprints') or {}
            copied_arrays = []
            try:
                for idx, sample_name in enumerate(sample_names):
                    pct = 15 + int(25 * idx / max(total_samples, 1))
                    safe_name = sample_name.replace('/', '_').replace('\\', '_')
                    entry = f'arrays/{safe_name}.npz'
                    fingerprint = array_fingerprints.get(sample_name)
                    if (fingerprint and saved_fingerprints.get(sample_name) == fingerprint
                            and array_source.has_entry(entry)):
                        _progress(pct, f"Keeping unchanged arrays: {sample_name}")
                        array_source.copy_entry(zf, entry)
                        copied_arrays.append(sample_name)
                        continue
                    _progress(pct, f"Saving arrays: {sample_name}")
                    _write_sample_arrays(zf, entry, signals[sample_name],
                                         mw.time_array_by_sample.get(sample_name),
                                         measured.get(sample_name))
            finally:
                array_source.close()
            logger.info(f"Raw signals: {len(copied_arrays)} unchanged sample(s) kept as stored, "
                        f"{total_samples - len(copied_arrays)} compressed")
            timer.mark("raw signals")

            for idx, sample_name in enumerate(sample_names):
                pct = 40 + int(15 * idx / max(total_samples, 1))
                _progress(pct, f"Saving particles: {sample_name}")

                particles = mw.sample_particle_data.get(sample_name, [])
                if particles:
                    safe_name = sample_name.replace('/', '_').replace('\\', '_')
                    zf.writestr(f'particles/{safe_name}.pkl', pickled(to_project(particles)),
                                compress_type=zipfile.ZIP_DEFLATED, compresslevel=1)
            timer.mark("particles")

            raw_spectra = {}
            spectrum_meta = {}
            for sample_name in sample_names:
                entry = (getattr(mw, 'sample_raw_spectrum', None) or {}).get(sample_name)
                waiting = sample_name in (getattr(mw, '_raw_spectrum_on_request', None) or ())
                if (not entry or entry.get('spectrum') is None) and include_reserve and not waiting:
                    _progress(54, f"Saving resolved spectrum: {sample_name}")
                    entry = _read_spectrum(mw.sample_to_folder_map.get(sample_name))
                if not entry or entry.get('spectrum') is None:
                    continue
                buf = io.BytesIO()
                np.save(buf, np.asarray(entry['spectrum'], dtype=np.float32), allow_pickle=False)
                safe_name = sample_name.replace('/', '_').replace('\\', '_')
                zf.writestr(f'spectra/{safe_name}.npy', buf.getvalue(),
                            compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
                raw_spectra[sample_name] = int(entry.get('n_snapshots') or 0)
                if entry.get('masses') is not None:
                    buf = io.BytesIO()
                    np.save(buf, np.asarray(entry['masses'], dtype=np.float32), allow_pickle=False)
                    zf.writestr(f'spectra/{safe_name}.masses.npy', buf.getvalue(),
                                compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
                    spectrum_meta[sample_name] = {
                        'source': entry.get('source'),
                        'windows': [list(map(float, w)) for w in entry.get('windows') or []],
                        'single_ion_area': entry.get('single_ion_area'),
                    }
            timer.mark("spectra")

            reserve_index = {}
            reserve_sources = {}
            reserve_report = {}
            ionic_entries = {}
            te_entries = {}
            if include_reserve:
                source = ReserveSource(getattr(mw, '_project_filepath', None))
                try:
                    _progress(55, "Saving sensitivity calibration...")
                    try:
                        ionic_entries = write_ionic_data(zf, mw, source)
                    except Exception:
                        logger.exception("Could not save the sensitivity calibration standards")
                    timer.mark("sensitivity calibration")
                    _progress(56, "Saving transport efficiency calibration...")
                    try:
                        te_entries = write_te_data(zf, mw, source)
                    except Exception:
                        logger.exception("Could not save the transport efficiency samples")
                    timer.mark("TE calibration")
                    for idx, sample_name in enumerate(sample_names):
                        pct = 55 + int(38 * idx / max(total_samples, 1))
                        _progress(pct, f"Saving unselected isotopes: {sample_name}")
                        folder_path = mw.sample_to_folder_map.get(sample_name)
                        before = mw._isobaric_raw_backup.get(sample_name, {})
                        taken_out = Signals(mw.session_reserve.get(sample_name, {}))
                        taken_out.update(part_of(before, before.keys() & taken_out.keys()))
                        try:
                            used, within = isotopes.used_masses(mw, sample_name)
                            taken_out = isotope_names.signals_to_project(taken_out, mw.selected_isotopes)
                            taken_out.update(mw.samples[sample_name].signals.other_masses or {})
                            written, origin = write_sample_reserve(
                                zf, sample_name, used, folder_path, source, kept=taken_out, max_diff=within)
                        except Exception:
                            logger.exception(f"Could not save unselected isotopes for {sample_name}")
                            written, origin = [], SOURCE_NONE
                        reserve_report[sample_name] = origin
                        if written:
                            reserve_index[sample_name] = written
                            reserve_sources[sample_name] = str(folder_path or '')
                finally:
                    source.close()
                timer.mark("unselected isotopes")
            mw._last_save_reserve_report = reserve_report

            manifest = {
                'format_version': 2,
                'compression': compression_lib,
                'sample_names': sample_names,
                'created': time.strftime('%Y-%m-%dT%H:%M:%S'),
                'reserve_version': 1,
                'reserve': reserve_index,
                'reserve_sources': reserve_sources,
                'ionic_entries': ionic_entries,
                'te_entries': te_entries,
                'raw_spectra': raw_spectra,
                'spectrum_meta': spectrum_meta,
                'array_fingerprints': array_fingerprints,
            }
            zf.writestr('manifest.json', json.dumps(manifest, indent=2))
            timer.mark("manifest")
            part_sizes = _archive_part_sizes(zf)
        timer.mark("close archive")

        _progress(95, "Finalizing...")

        if filepath.exists():
            filepath.unlink()
        tmp_path.rename(filepath)
        timer.mark("replace file")
        if include_reserve:
            mw.sample_reserve_masses = reserve_index
            mw._ionic_saved_entries = ionic_entries
            mw._te_saved_index = te_entries
            mw._ionic_saved_fingerprint = (getattr(mw, '_calibration_snapshot', None) or {}).get('fingerprint')

        elapsed = time.time() - t0
        _progress(100, f"Saved in {elapsed:.1f}s")
        logger.info(f"Project saved (v2) in {elapsed:.1f}s: {filepath}")
        timer.report(filepath, include_reserve)
        give_back_memory()
        _report_sample_memory(mw, "project saved")
        logger.info("Save sizes: " + ", ".join(
            f"{part} {size / 1e6:.1f} MB ({count})"
            for part, (size, count) in sorted(part_sizes.items(), key=lambda kv: -kv[1][0])))
        return True

    except Exception as e:
        logger.error(f"Error saving project v2: {e}")
        if tmp_path.exists():
            tmp_path.unlink()
        raise


# ---------------------------------------------------------------------------
#  V2 LOAD
# ---------------------------------------------------------------------------

def _apply_manifest(mw: MainWindow, manifest):
    """Give the main window what the table of contents of a project says."""
    mw.sample_reserve_masses = {
        name: [float(m) for m in masses]
        for name, masses in (manifest.get('reserve') or {}).items()
    }
    mw.session_reserve = {}
    mw._ionic_saved_entries = dict(manifest.get('ionic_entries') or {})
    mw._te_saved_index = dict(manifest.get('te_entries') or {})
    mw.sample_raw_spectrum = {}
    mw._raw_spectrum_missing = set()
    mw._interference_by_sample = {}


def load_project_v2(filepath, mw: MainWindow, progress_callback=None):
    """
    Load project from v2 format.

    The file is read in a worker thread; the window gets each part in its own
    thread and keeps answering meanwhile.
    
    Args:
        filepath (str or Path): Input file path (.itproj)
        mw: MainWindow instance to populate
        progress_callback (callable, optional): func(percent, message) for progress updates
        
    Returns:
        bool: True on success
    """
    filepath = Path(filepath)
    t0 = time.time()

    def _progress(step):
        if progress_callback:
            progress_callback(*step)

    def _take(part):
        kind, *content = part
        if kind == "manifest":
            _apply_manifest(mw, *content)
        elif kind == "metadata":
            _restore_metadata(mw, *content)
        elif kind == "arrays":
            name, (time_arr, signals, measured) = content
            if time_arr is not None:
                mw.time_array_by_sample[name] = time_arr
            take_signals(mw, name, signals)
            if measured:
                mw._isobaric_raw_backup[name] = measured
        elif kind == "particles":
            name, particles = content
            mw.sample_particle_data[name] = particles
        else:
            name, spectrum = content
            mw.sample_raw_spectrum[name] = spectrum

    _progress((0, "Opening project file..."))
    if not each_in_background(lambda report: read_project(filepath, report), _take, _progress):
        return False

    elapsed = time.time() - t0
    _progress((100, f"Loaded in {elapsed:.1f}s"))
    logger.info(f"Project loaded (v2) in {elapsed:.1f}s: {filepath}")
    _report_sample_memory(mw, "project loaded")
    return True


def take_signals(mw: MainWindow, name, signals):
    """Give a sample the signals that a project has of it.

    Args:
        mw: MainWindow instance that already has the selected isotopes.
        name (str): Name of the sample.
        signals (dict[float, np.ndarray]): The signals by mass.
    """
    mw.data_by_sample[name], others = isotope_names.signals_from_project(
        signals, mw.selected_isotopes)
    if others:
        mw.session_reserve[name] = others


def particles_as_tables(mw: MainWindow):
    """Turn the particles of a project written before the tables into tables.

    Args:
        mw: MainWindow instance that was just given its data.
    """
    for name, particles in list(mw.sample_particle_data.items()):
        mw.sample_particle_data[name] = ParticleTable.of(particles)


def _restore_metadata(mw: MainWindow, metadata):
    """
    Restore metadata dict to MainWindow attributes.
    
    Args:
        mw: MainWindow instance
        metadata (dict): Metadata dictionary from save
    """
    metadata = isotope_names.from_project(metadata)
    simple_attrs = [
        'selected_isotopes', 'sample_parameters', 'sample_detected_peaks',
        'sample_dwell_times', 'isotope_method_preferences',
        'sample_analysis_dates', 'element_thresholds', 'element_limits',
        'calibration_results', 'average_transport_rate',
        'selected_transport_rate_methods', 'current_sample',
        '_global_sigma', '_sigma_mode',
        '_exclusion_regions_by_sample',
        'sample_run_info', 'sample_method_info', 'sample_tuning_info',
        'sample_dilutions',
        'sample_status', 'detection_states',
        'transport_rate_methods',
        'all_masses',
        'element_parameter_hashes',
        'saturation_filter_enabled', 'saturation_filtered_peaks',
        'saturation_windows', 'saturation_excluded_time_s',
        'saturation_limit_overrides', 'saturation_sample_limits',
        'sample_flow_rate_ul_s', 'sample_flow_rate_unit',
    ]
    
    for attr in simple_attrs:
        if attr in metadata:
            setattr(mw, attr, metadata[attr])
    mw.saturation_remove = metadata.get('saturation_remove', True)
    mw.saturation_on_curve = metadata.get('saturation_on_curve', False)
    mw.saturation_shapes = metadata.get('saturation_shapes', {})
    coincidence.from_project(mw, metadata)
    mw.mass_rules = MassRules.from_project(metadata.get('mass_rules'))
    particles_as_tables(mw)

    mw._ionic_saved_state = metadata.get('ionic_session')
    mw._te_saved_state = metadata.get('te_session')

    mass_fraction_service_attrs = [
        'element_mass_fractions', 'element_densities', 'element_molecular_weights',
        'sample_mass_fractions', 'sample_densities', 'sample_molecular_weights',
        'element_formulas', 'sample_formulas',
    ]

    for attr in mass_fraction_service_attrs:
        if attr in metadata:
            setattr(mw.mass_fraction_service, attr, metadata[attr])

    if not hasattr(mw, '_sigma_mode') or mw._sigma_mode is None:
        mw._sigma_mode = 'global'
    if not hasattr(mw, '_global_sigma') or mw._global_sigma is None:
        mw._global_sigma = 0.55
    if not hasattr(mw, '_exclusion_regions_by_sample'):
        mw._exclusion_regions_by_sample = {}
    if not hasattr(mw, 'sample_status'):
        mw.sample_status = {}

    nid = metadata.get('needs_initial_detection', [])
    if isinstance(nid, list):
        mw.needs_initial_detection = set(nid)
    elif isinstance(nid, set):
        mw.needs_initial_detection = nid

    folder_map = metadata.get('sample_to_folder_map', {})
    mw.sample_to_folder_map = {k: Path(v) if v else v for k, v in folder_map.items()}
    sample_info.from_project(mw.samples, metadata.get('sample_details'))
    take_waiting_files(mw, metadata)

    if metadata.get('canvas_workflow'):
        mw._pending_canvas_workflow = metadata['canvas_workflow']

    sia_manager = getattr(mw, 'sia_manager', None)
    if metadata.get('sia_state') and sia_manager is not None and hasattr(sia_manager, 'import_state'):
        sia_manager.import_state(metadata['sia_state'])


# ---------------------------------------------------------------------------
#  V1 LOAD (backward compatibility - the old gzip+pickle format)
# ---------------------------------------------------------------------------

def load_project_v1(filepath, mw: MainWindow, progress_callback=None):
    """
    Load project from old v1 gzip+pickle format.
    
    This is the original format - just loads the old way.
    
    Args:
        filepath (str or Path): Input file path (.itproj)
        mw: MainWindow instance to populate
        progress_callback (callable, optional): func(percent, message)
        
    Returns:
        dict: The loaded project_data dictionary (for the existing
              ProjectManager._restore_project_data to process)
    """
    if progress_callback:
        progress_callback(10, "Loading legacy format (gzip)...")

    def read():
        with gzip.open(str(filepath), 'rb') as f:
            return pickle.load(f)

    project_data = run_in_background(read) if QCoreApplication.instance() else read()

    if progress_callback:
        progress_callback(100, "Legacy project loaded")

    return project_data


# ---------------------------------------------------------------------------
#  AUTO-DETECT loader
# ---------------------------------------------------------------------------

def detect_format(filepath):
    """
    Detect project file format version.
    
    Args:
        filepath (str or Path): File path to check
        
    Returns:
        int: Format version (1 for old gzip+pickle, 2 for new ZIP)
    """
    filepath = Path(filepath)
    
    with open(filepath, 'rb') as f:
        magic = f.read(4)
    
    if magic[:4] == b'PK\x03\x04':
        try:
            with zipfile.ZipFile(filepath, 'r') as zf:
                if '__format__' in zf.namelist():
                    return 2
        except zipfile.BadZipFile:
            _itk_log.exception("Handled exception in detect_format")
    
    if magic[:2] == FORMAT_V1_GZIP_MAGIC:
        return 1
    
    try:
        with gzip.open(str(filepath), 'rb') as f:
            f.read(1)
        return 1
    except Exception:
        _itk_log.exception("Handled exception in detect_format")
    
    raise ValueError(f"Unrecognized project file format: {filepath}")


def load_project_auto(filepath, mw, progress_callback=None):
    """
    Auto-detect format and load project.
    
    Supports both v1 (legacy gzip+pickle) and v2 (optimized ZIP) formats.
    
    Args:
        filepath (str or Path): Input file path
        mw: MainWindow instance
        progress_callback (callable, optional): func(percent, message)
        
    Returns:
        For v2: True (data already restored to mw)
        For v1: dict (project_data for existing _restore_project_data to handle)
    """
    version = detect_format(filepath)
    
    if version == 2:
        return load_project_v2(filepath, mw, progress_callback)
    else:
        return load_project_v1(filepath, mw, progress_callback)


# ---------------------------------------------------------------------------
#  Integration helpers
# ---------------------------------------------------------------------------

def estimate_project_size(mw):
    """
    Estimate uncompressed project size for progress bar calibration.
    
    Args:
        mw: MainWindow instance
        
    Returns:
        dict: Size estimates with keys 'arrays_mb', 'particles_mb', 'metadata_mb', 'total_mb'
    """
    
    arrays_bytes = 0
    for sample_name, sample_data in mw.data_by_sample.items():
        for mass, arr in sample_data.items():
            arrays_bytes += arr.nbytes if hasattr(arr, 'nbytes') else 0
        time_arr = mw.time_array_by_sample.get(sample_name)
        if time_arr is not None:
            arrays_bytes += time_arr.nbytes if hasattr(time_arr, 'nbytes') else 0
    
    particles_count = sum(
        len(p) for p in mw.sample_particle_data.values()
    )
    particles_bytes = particles_count * 500
    
    metadata_bytes = 1_000_000 
    
    return {
        'arrays_mb': arrays_bytes / 1e6,
        'particles_mb': particles_bytes / 1e6,
        'metadata_mb': metadata_bytes / 1e6,
        'total_mb': (arrays_bytes + particles_bytes + metadata_bytes) / 1e6,
        'particle_count': particles_count,
    }