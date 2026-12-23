from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mainwindow import MainWindow

import hashlib
import io
import json
import os
import pickle
import gzip
import zipfile
import time
import logging
import numbers
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from calibration_methods import calibration_registry
from save_export.isotope_reserve import ReserveSource, write_sample_reserve, SOURCE_NONE
from save_export.calibration_store import snapshot_state, te_snapshot_state, write_ionic_data
from save_export.te_store import write_te_data
from utils.garbage import no_garbage_collection
_itk_log = logging.getLogger("IsotopeTrack.save_export.fast_project_io")

logger = logging.getLogger("IsotopeTrack.save_export.fast_project_io")


MAX_LOAD_WORKERS = 8
"""Samples decompressed at the same time while a project loads."""

FORMAT_V2_MAGIC = b"ITPROJ_V2\n"
FORMAT_V1_GZIP_MAGIC = b"\x1f\x8b"


_ELEMENT_DICT_KEYS = [
    'elements', 'element_mass_fg', 'element_moles_fmol',
    'particle_mass_fg', 'particle_moles_fmol',
    'element_diameter_nm', 'particle_diameter_nm',
    'mass_fractions_used', 'densities_used', 'molar_masses',
    'mass_fg', 'mass_percentages', 'mole_percentages',
]

_SCALAR_KEYS = [
    'start_time', 'end_time', 'left_idx', 'right_idx',
    'max_height', 'total_counts', 'SNR', 'threshold',
    'background', 'element_count',
]


def _particles_to_columnar(particles):
    """
    Convert a list of particle dicts to a columnar dict of numpy arrays.
    
    This is 10-100x smaller and faster to serialize than a list of dicts
    because repeated key strings are eliminated and numpy arrays compress
    much better than pickled Python objects.
    
    Args:
        particles (list): List of particle dictionaries from sample_particle_data
        
    Returns:
        dict: Columnar representation with:
            - 'n': int, number of particles
            - 'element_labels': list of str, ordered element display labels
            - 'scalars': dict of key -> numpy array (float64) for scalar fields
            - 'element_arrays': dict of dict_key -> 2D numpy array (n_particles x n_elements)
            - 'totals': dict of key -> numpy array
            - 'extra_keys': pickled dict for any non-standard keys
    """
    if not particles:
        return {'n': 0, 'element_labels': [], 'scalars': {}, 'element_arrays': {}}

    n = len(particles)

    all_element_labels = set()
    for p in particles:
        if 'elements' in p:
            all_element_labels.update(p['elements'].keys())
    element_labels = sorted(all_element_labels)
    label_to_idx = {lbl: i for i, lbl in enumerate(element_labels)}
    n_elements = len(element_labels)

    scalars = {}
    for key in _SCALAR_KEYS:
        arr = np.zeros(n, dtype=np.float64)
        for i, p in enumerate(particles):
            arr[i] = p.get(key, 0.0)
        if np.any(arr != 0):
            scalars[key] = arr

    nested_element_keys = set()
    for dict_key in _ELEMENT_DICT_KEYS:
        for p in particles:
            d = p.get(dict_key)
            if isinstance(d, dict) and any(
                not isinstance(v, numbers.Number) or isinstance(v, bool)
                for v in d.values()
            ):
                nested_element_keys.add(dict_key)
                break

    element_arrays = {}
    for dict_key in _ELEMENT_DICT_KEYS:
        if dict_key in nested_element_keys:
            continue
        mat = np.zeros((n, n_elements), dtype=np.float64)
        has_data = False
        for i, p in enumerate(particles):
            d = p.get(dict_key, {})
            if isinstance(d, dict):
                for lbl, val in d.items():
                    if (lbl in label_to_idx
                            and isinstance(val, numbers.Number)
                            and not isinstance(val, bool)):
                        mat[i, label_to_idx[lbl]] = float(val)
                        has_data = True
        if has_data:
            element_arrays[dict_key] = mat

    totals = {}
    totals_keys = set()
    for p in particles:
        t = p.get('totals', {})
        if isinstance(t, dict):
            totals_keys.update(t.keys())
    for key in totals_keys:
        arr = np.zeros(n, dtype=np.float64)
        for i, p in enumerate(particles):
            t = p.get('totals', {})
            arr[i] = t.get(key, 0.0)
        totals[key] = arr

    extra_particles = []
    complex_keys = set()
    for p in particles:
        extra = {}
        for k, v in p.items():
            if k in _SCALAR_KEYS or k == 'totals':
                continue
            if k in _ELEMENT_DICT_KEYS and k not in nested_element_keys:
                continue
            if k.startswith('_'):
                continue
            extra[k] = v
            complex_keys.add(k)
        extra_particles.append(extra)

    has_extras = any(bool(e) for e in extra_particles)

    result = {
        'n': n,
        'element_labels': element_labels,
        'scalars': scalars,
        'element_arrays': element_arrays,
        'totals': totals,
    }
    if has_extras:
        result['extras'] = extra_particles

    return result


def _columnar_to_particles(col_data):
    """
    Reconstruct list of particle dicts from columnar representation.
    
    Args:
        col_data (dict): Columnar data from _particles_to_columnar
        
    Returns:
        list: List of particle dictionaries matching the original format
    """
    n = col_data.get('n', 0)
    if n == 0:
        return []

    element_labels = col_data.get('element_labels', [])

    particles = [{} for _ in range(n)]
    for key, arr in col_data.get('scalars', {}).items():
        whole = key in ('left_idx', 'right_idx', 'element_count')
        values = np.asarray(arr, dtype=float).tolist()
        for p, value in zip(particles, values):
            p[key] = int(value) if whole else value

    for dict_key, mat in col_data.get('element_arrays', {}).items():
        mat = np.asarray(mat, dtype=float)
        rows, cols = np.nonzero(mat)
        labels = [element_labels[j] for j in cols.tolist()]
        values = mat[rows, cols].tolist()
        ends = np.cumsum(np.bincount(rows, minlength=n)).tolist()
        start = 0
        for p, end in zip(particles, ends):
            p[dict_key] = dict(zip(labels[start:end], values[start:end]))
            start = end

    for p in particles:
        p.setdefault('elements', {})

    totals = {key: np.asarray(arr, dtype=float).tolist()
              for key, arr in col_data.get('totals', {}).items()}
    if totals:
        for p, values in zip(particles, zip(*totals.values())):
            p['totals'] = dict(zip(totals, values))

    for p, extra in zip(particles, col_data.get('extras', [])):
        if extra:
            p.update(extra)

    return particles


# ---------------------------------------------------------------------------
#  V2 SAVE
# ---------------------------------------------------------------------------

def build_metadata(mw: MainWindow):
    """Build the light (non-array) project metadata dict for the v2 format.

    Contains every persisted attribute except the per-sample raw signal arrays
    and the columnar particle data, which are stored separately. Shared by the
    full project save and the lightweight autosave so the two never drift apart.
    """
    metadata = {
        'format_version': 2,
        'selected_isotopes': mw.selected_isotopes,
        'sample_parameters': mw.sample_parameters,
        'sample_detected_peaks': mw.sample_detected_peaks,
        'sample_dwell_times': mw.sample_dwell_times,
        'sample_results_data': mw.sample_results_data,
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
        '_global_sigma': mw._global_sigma,
        '_sigma_mode': getattr(mw, '_sigma_mode', 'global'),
        '_exclusion_regions_by_sample': getattr(mw, '_exclusion_regions_by_sample', {}),
        'sample_run_info': getattr(mw, 'sample_run_info', {}),
        'sample_method_info': getattr(mw, 'sample_method_info', {}),
        'sample_tuning_info': getattr(mw, 'sample_tuning_info', {}),

        'element_mass_fractions': mw.mass_fraction_service.element_mass_fractions,
        'element_densities': mw.mass_fraction_service.element_densities,
        'element_molecular_weights': mw.mass_fraction_service.element_molecular_weights,
        'sample_mass_fractions': mw.mass_fraction_service.sample_mass_fractions,
        'sample_densities': mw.mass_fraction_service.sample_densities,
        'sample_molecular_weights': mw.mass_fraction_service.sample_molecular_weights,

        'sample_dilutions': getattr(mw, 'sample_dilutions', {}),
        'sample_status': getattr(mw, 'sample_status', {}),
        'detection_states': getattr(mw, 'detection_states', {}),
        'transport_rate_methods': getattr(mw, 'transport_rate_methods', calibration_registry.default_transport_labels()),
        'all_masses': getattr(mw, 'all_masses', None),
        'folder_paths': getattr(mw, 'folder_paths', []),
        '_display_label_to_element': getattr(mw, '_display_label_to_element', {}),
        'element_parameter_hashes': getattr(mw, 'element_parameter_hashes', {}),
        'multi_element_particles': getattr(mw, 'multi_element_particles', []),
        'needs_initial_detection': list(getattr(mw, 'needs_initial_detection', set())),
        'sidebar_width': getattr(mw, 'sidebar_width', 200),
        'sidebar_visible': getattr(mw, 'sidebar_visible', True),
        'csv_config': getattr(mw, 'csv_config', None),
        'pending_csv_processing': getattr(mw, 'pending_csv_processing', False),
        'saturation_filter_enabled': getattr(mw, 'saturation_filter_enabled', False),
        'saturation_remove': getattr(mw, 'saturation_remove', True),
        'saturation_limit_overrides': getattr(mw, 'saturation_limit_overrides', {}),
        'saturation_filtered_peaks': getattr(mw, 'saturation_filtered_peaks', {}),
        'saturation_filtered_multi': getattr(mw, 'saturation_filtered_multi', {}),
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

    return metadata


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


def fingerprint_sample_arrays(sample_names, data_by_sample, time_array_by_sample):
    """Checksum of everything each sample stores in ``arrays/<sample>.npz``.

    Two saves of a sample with the same checksum write the same arrays, so
    the second one can copy the stored entry instead of compressing again.
    The arrays of all samples are hashed in parallel threads.

    Args:
        sample_names (list[str]): Samples to fingerprint.
        data_by_sample (dict): ``{sample: {mass: signal}}``.
        time_array_by_sample (dict): ``{sample: time array}``.

    Returns:
        dict[str, str]: ``{sample: checksum}`` for samples whose arrays can
        all be fingerprinted.
    """
    jobs = []
    for name in sample_names:
        time_arr = time_array_by_sample.get(name)
        if time_arr is not None:
            jobs.append((name, '__time__', time_arr))
        for mass_key, arr in (data_by_sample.get(name) or {}).items():
            jobs.append((name, f"mass_{mass_key:.6f}", arr))
    if not jobs:
        return {}
    workers = max(1, min(len(jobs), os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        digests = list(pool.map(lambda job: _array_digest(job[2]), jobs))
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


def _write_sample_arrays(zf, entry, sample_data, time_arr):
    """Compress one sample's time array and signals into ``arrays/<sample>.npz``.

    Args:
        zf (zipfile.ZipFile): Destination archive opened for writing.
        entry (str): Entry path inside the zip.
        sample_data (dict): ``{mass: signal}`` of the sample.
        time_arr (np.ndarray | None): Time array of the sample.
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
    arrays_dict['__mass_keys__'] = np.array([mk for _, mk in mass_keys], dtype=np.float64)
    arrays_dict['__mass_safe_keys__'] = np.array([sk for sk, _ in mass_keys], dtype='U50')
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays_dict)
    zf.writestr(entry, buf.getvalue())


def _read_sample_arrays(stored):
    """Decompress one sample's entry written by :func:`_write_sample_arrays`.

    Args:
        stored (bytes): The entry as it is in the project file.

    Returns:
        tuple: ``(time array or None, {mass: signal})``.
    """
    with np.load(io.BytesIO(stored), allow_pickle=False) as npz:
        time_arr = npz['__time__'] if '__time__' in npz else None
        data = {}
        if '__mass_keys__' in npz and '__mass_safe_keys__' in npz:
            for mass, key in zip(npz['__mass_keys__'], npz['__mass_safe_keys__']):
                data[float(mass)] = npz[str(key)]
    return time_arr, data


def _read_all_arrays(zf, entries):
    """Read the raw signals of many samples, several at a time.

    Decompressing takes most of the time and can use all processor cores. Only
    a few samples are read ahead, so the compressed data does not pile up in
    memory.

    Args:
        zf (zipfile.ZipFile): Project archive opened for reading.
        entries (list[tuple[str, str]]): ``(sample, entry path)`` pairs.

    Yields:
        tuple: ``(sample, time array or None, {mass: signal})``, in order.
    """
    workers = max(1, min(len(entries), os.cpu_count() or 4, MAX_LOAD_WORKERS))
    pool = ThreadPoolExecutor(max_workers=workers)
    waiting = deque()
    try:
        for name, path in entries:
            waiting.append((name, pool.submit(_read_sample_arrays, zf.read(path))))
            if len(waiting) > workers:
                done, job = waiting.popleft()
                yield done, *job.result()
        while waiting:
            done, job = waiting.popleft()
            yield done, *job.result()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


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
    pickle for metadata, and columnar particle storage. Unless disabled, the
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
        meta_pkl = pickle.dumps(metadata, protocol=pickle.HIGHEST_PROTOCOL)
        meta_compressed = lz4f.compress(meta_pkl)
        compression_lib = 'lz4'
    except ImportError:
        logger.warning("lz4 not installed, falling back to gzip for metadata. Possiblity to experience lag during autosave")
        meta_pkl = pickle.dumps(metadata, protocol=pickle.HIGHEST_PROTOCOL)
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=1) as gz:
            gz.write(meta_pkl)
        meta_compressed = buf.getvalue()
        compression_lib = 'gzip'

    timer.mark("compress metadata")
    sample_names = list(mw.data_by_sample.keys())
    total_samples = len(sample_names)

    tmp_path = filepath.with_suffix('.itproj.tmp')

    try:
        with zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_STORED) as zf:
            zf.writestr('__format__', 'ITPROJ_V2')

            zf.writestr('metadata.dat', meta_compressed)
            timer.mark("write metadata")

            _progress(13, "Checking which samples changed...")
            array_fingerprints = fingerprint_sample_arrays(
                sample_names, mw.data_by_sample, mw.time_array_by_sample)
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
                    _write_sample_arrays(zf, entry, mw.data_by_sample.get(sample_name, {}),
                                         mw.time_array_by_sample.get(sample_name))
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
                    col_data = _particles_to_columnar(particles)
                    
                    buf = io.BytesIO()
                    pickle.dump(col_data, buf, protocol=pickle.HIGHEST_PROTOCOL)
                    
                    safe_name = sample_name.replace('/', '_').replace('\\', '_')
                    zf.writestr(f'particles/{safe_name}.pkl', buf.getvalue())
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
                        selected = list(mw.data_by_sample.get(sample_name, {}).keys())
                        try:
                            written, origin = write_sample_reserve(
                                zf, sample_name, selected, folder_path, source,
                                kept=(getattr(mw, 'session_reserve', None) or {}).get(sample_name)
                            )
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

def load_project_v2(filepath, mw: MainWindow, progress_callback=None):
    """
    Load project from v2 format.
    
    Args:
        filepath (str or Path): Input file path (.itproj)
        mw: MainWindow instance to populate
        progress_callback (callable, optional): func(percent, message) for progress updates
        
    Returns:
        bool: True on success
    """
    filepath = Path(filepath)
    t0 = time.time()

    def _progress(pct, msg=""):
        if progress_callback:
            progress_callback(pct, msg)

    _progress(0, "Opening project file...")

    with zipfile.ZipFile(filepath, 'r') as zf:
        manifest = json.loads(zf.read('manifest.json'))
        compression_lib = manifest.get('compression', 'lz4')
        sample_names = manifest.get('sample_names', [])
        mw.sample_reserve_masses = {
            name: [float(m) for m in masses]
            for name, masses in (manifest.get('reserve') or {}).items()
        }
        mw.session_reserve = {}
        mw._ionic_saved_entries = dict(manifest.get('ionic_entries') or {})
        mw._te_saved_index = dict(manifest.get('te_entries') or {})

        _progress(5, "Loading metadata...")

        meta_compressed = zf.read('metadata.dat')
        
        if compression_lib == 'lz4':
            try:
                import lz4.frame as lz4f
            except ImportError:
                raise RuntimeError(
                    "This project was saved with lz4 compression, but the lz4 "
                    "package is not available in this installation, so it cannot "
                    "be opened. Install it with 'pip install lz4' (or reinstall "
                    "IsotopeTrack) and try again."
                ) from None
            meta_pkl = lz4f.decompress(meta_compressed)
        else:
            buf = io.BytesIO(meta_compressed)
            with gzip.GzipFile(fileobj=buf, mode='rb') as gz:
                meta_pkl = gz.read()
        
        with no_garbage_collection():
            metadata = pickle.loads(meta_pkl)

        _progress(10, "Restoring settings...")

        _restore_metadata(mw, metadata)

        total_samples = len(sample_names)
        stored = set(zf.namelist())
        entries = []
        for sample_name in sample_names:
            safe_name = sample_name.replace('/', '_').replace('\\', '_')
            arrays_path = f'arrays/{safe_name}.npz'
            if arrays_path in stored:
                entries.append((sample_name, arrays_path))
        for idx, (sample_name, time_arr, sample_data) in enumerate(_read_all_arrays(zf, entries)):
            _progress(15 + int(40 * idx / max(total_samples, 1)), f"Loading arrays: {sample_name}")
            if time_arr is not None:
                mw.time_array_by_sample[sample_name] = time_arr
            mw.data_by_sample[sample_name] = sample_data

        for idx, sample_name in enumerate(sample_names):
            pct = 55 + int(40 * idx / max(total_samples, 1))
            _progress(pct, f"Loading particles: {sample_name}")

            safe_name = sample_name.replace('/', '_').replace('\\', '_')
            particles_path = f'particles/{safe_name}.pkl'
            
            if particles_path in stored:
                with no_garbage_collection():
                    col_data = pickle.loads(zf.read(particles_path))
                    mw.sample_particle_data[sample_name] = _columnar_to_particles(col_data)
            else:
                mw.sample_particle_data[sample_name] = []

        mw.sample_raw_spectrum = {}
        mw._raw_spectrum_missing = set()
        mw._interference_by_sample = {}
        names = set(zf.namelist())
        for sample_name, n_snapshots in (manifest.get('raw_spectra') or {}).items():
            safe_name = sample_name.replace('/', '_').replace('\\', '_')
            entry_name = f'spectra/{safe_name}.npy'
            if entry_name not in names:
                continue
            try:
                spectrum = np.load(io.BytesIO(zf.read(entry_name)), allow_pickle=False)
                entry = {'spectrum': spectrum, 'n_snapshots': int(n_snapshots)}
                meta = (manifest.get('spectrum_meta') or {}).get(sample_name)
                masses_name = f'spectra/{safe_name}.masses.npy'
                if meta and masses_name in names:
                    entry['masses'] = np.load(io.BytesIO(zf.read(masses_name)), allow_pickle=False)
                    entry['windows'] = [tuple(w) for w in meta.get('windows') or []]
                    entry['single_ion_area'] = meta.get('single_ion_area')
                    entry['source'] = meta.get('source')
                mw.sample_raw_spectrum[sample_name] = entry
            except (ValueError, OSError):
                logger.exception(f"Could not read the resolved spectrum of {sample_name}")

    elapsed = time.time() - t0
    _progress(100, f"Loaded in {elapsed:.1f}s")
    logger.info(f"Project loaded (v2) in {elapsed:.1f}s: {filepath}")
    _report_sample_memory(mw, "project loaded")
    return True


def _restore_metadata(mw: MainWindow, metadata):
    """
    Restore metadata dict to MainWindow attributes.
    
    Args:
        mw: MainWindow instance
        metadata (dict): Metadata dictionary from save
    """
    simple_attrs = [
        'selected_isotopes', 'sample_parameters', 'sample_detected_peaks',
        'sample_dwell_times', 'sample_results_data', 'isotope_method_preferences',
        'sample_analysis_dates', 'element_thresholds', 'element_limits',
        'calibration_results', 'average_transport_rate',
        'selected_transport_rate_methods', 'current_sample',
        'overlap_threshold_percentage', '_global_sigma', '_sigma_mode',
        '_exclusion_regions_by_sample',
        'sample_run_info', 'sample_method_info', 'sample_tuning_info',
        'sample_dilutions',
        'sample_status', 'detection_states',
        'transport_rate_methods',
        'all_masses',
        'folder_paths',
        '_display_label_to_element',
        'element_parameter_hashes',
        'multi_element_particles',
        'sidebar_width', 'sidebar_visible',
        'csv_config', 'pending_csv_processing',
        'saturation_filter_enabled', 'saturation_filtered_peaks',
        'saturation_filtered_multi', 'saturation_windows',
        'saturation_excluded_time_s',
        'saturation_remove', 'saturation_limit_overrides',
        'sample_flow_rate_ul_s', 'sample_flow_rate_unit',
    ]
    
    for attr in simple_attrs:
        if attr in metadata:
            setattr(mw, attr, metadata[attr])

    mw._ionic_saved_state = metadata.get('ionic_session')
    mw._te_saved_state = metadata.get('te_session')

    mass_fraction_service_attrs = [
        'element_mass_fractions', 'element_densities', 'element_molecular_weights',
        'sample_mass_fractions', 'sample_densities', 'sample_molecular_weights',
    ]

    for attr in mass_fraction_service_attrs:
        if attr in metadata:
            setattr(mw.mass_fraction_service, attr, metadata[attr])


    if hasattr(mw, '_sync_saturation_filter_ui'):
        mw._sync_saturation_filter_ui()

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

    mw._formatted_label_cache = {}
    mw._element_data_cache = {}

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

    with gzip.open(str(filepath), 'rb') as f:
        project_data = pickle.load(f)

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