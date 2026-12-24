from PySide6.QtCore import QThread, Signal
from pathlib import Path
import json
import numpy as np
import loading.vitesse_loading
import loading.tofwerk_loading
import logging
_itk_log = logging.getLogger("IsotopeTrack.loading.data_thread")

class DataProcessThread(QThread):
    """
    Thread for processing data from Nu Instruments or TOFWERK formats.
    Handles loading, mass selection, and data extraction in background.
    """
    
    progress = Signal(int)
    finished = Signal(object, object, object, str, str)
    error = Signal(str)

    def __init__(self, folder_path, selected_masses, sample_name):
        """Initialize the data processing thread.

        Args:
            folder_path (str): Path to data folder or file
            selected_masses (list): List of masses to extract
            sample_name (str): Name of the sample
        """
        QThread.__init__(self)  
        self.folder_path = folder_path
        self.selected_masses = selected_masses
        self.sample_name = sample_name  
        self.max_mass_diff = 0.5

    def cleanup(self):
        """
        Disconnect all signals so this thread object can be garbage-collected.

        Call this after the thread has finished (e.g. in the handler connected
        to ``finished`` or ``error``) and before dropping the last reference::

            thread.finished.connect(lambda *_: thread.cleanup())

        Without this, the bound-method slots keep the thread (and its data
        arrays) alive indefinitely.
        """
        for sig in (self.finished, self.error, self.progress):
            try:
                sig.disconnect()
            except RuntimeError:
                _itk_log.exception("Handled exception in cleanup")

    @staticmethod
    def detect_data_format(folder_path):
        """
        Detect whether data is Nu Instruments or TOFWERK format.
        
        Args:
            folder_path (str): Path to data folder or file
            
        Returns:
            str: Data format ('nu', 'tofwerk', or 'unknown')
        """
        path = Path(folder_path)
        
        if path.is_dir() and (path / "run.info").exists():
            return "nu"
        
        if path.is_file() and loading.tofwerk_loading.is_tofwerk_file(path):
            return "tofwerk"
        
        if path.is_dir():
            h5_files = list(path.glob("*.h5"))
            if h5_files and any(loading.tofwerk_loading.is_tofwerk_file(f) for f in h5_files):
                return "tofwerk"
        
        return "unknown"

    @staticmethod
    def get_masses_only(folder_path):
        """
        Extract only masses from the data directory without loading full signals.
        
        Args:
            folder_path (str): Path to data folder or file
            
        Returns:
            np.ndarray | None: Array of masses or None if error
        """
        try:
            path = Path(folder_path)
            data_format = DataProcessThread.detect_data_format(folder_path)
            
            _itk_log.debug("\n=== DEBUG: get_masses_only ===")
            _itk_log.debug(f"Path: {path}")
            _itk_log.debug(f"Data format detected: {data_format}")
            
            if data_format == "nu":
                masses, _, _ = loading.vitesse_loading.read_nu_directory(
                    path=folder_path,
                    max_integ_files=1,
                    autoblank=False,
                    raw=False
                )
                _itk_log.debug(f"NU masses found: {len(masses)} masses")
                return masses
            
            elif data_format == "tofwerk":
                _itk_log.debug("Processing TOFWERK file...")
                
                if path.is_file():
                    h5_file = path
                    _itk_log.debug(f"Using file: {h5_file}")
                else:
                    h5_files = [f for f in path.glob("*.h5") if loading.tofwerk_loading.is_tofwerk_file(f)]
                    if not h5_files:
                        _itk_log.debug("No .h5 files found in directory")
                        return None
                    h5_file = h5_files[0]
                    _itk_log.debug(f"Using first .h5 file in directory: {h5_file}")
                
                _itk_log.debug("Reading TOFWERK file...")
                data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(h5_file)
                
                _itk_log.debug("\n--- TOFWERK FILE STRUCTURE ---")
                _itk_log.debug(f"Data shape: {data.shape}")
                _itk_log.debug(f"Data dtype: {data.dtype}")
                if hasattr(data.dtype, 'names') and data.dtype.names:
                    _itk_log.debug(f"Data field names: {data.dtype.names}")
                    _itk_log.debug(f"Number of fields: {len(data.dtype.names)}")
                
                _itk_log.debug(f"\nInfo shape: {info.shape}")
                _itk_log.debug(f"Info dtype: {info.dtype}")
                _itk_log.debug(f"Info field names: {info.dtype.names}")
                
                _itk_log.debug(f"\nDwell time: {dwell_time}")
                
                _itk_log.debug("\nFirst 5 entries of info:")
                for i in range(min(5, len(info))):
                    _itk_log.debug(f"  Entry {i}: {info[i]}")
                
                if 'mass' in info.dtype.names:
                    masses = info['mass']
                    _itk_log.debug("\nFound 'mass' field in info")
                    _itk_log.debug(f"Mass values (first 10): {masses[:10]}")
                    _itk_log.debug(f"Mass range: {np.min(masses):.4f} to {np.max(masses):.4f}")
                else:
                    _itk_log.debug("\nNo 'mass' field found, trying to extract from labels...")
                    _itk_log.debug(f"Label field sample: {info['label'][:5]}")
                    try:
                        masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                         for label in info['label']])
                        _itk_log.debug("Successfully extracted masses from labels")
                        _itk_log.debug(f"Mass values (first 10): {masses[:10]}")
                        _itk_log.debug(f"Mass range: {np.min(masses):.4f} to {np.max(masses):.4f}")
                    except (ValueError, KeyError, TypeError, AttributeError) as e:
                        _itk_log.exception("Handled exception in get_masses_only")
                        _itk_log.error(f"Failed to extract masses from labels: {e}")
                        return None
                
                _itk_log.debug(f"Total masses found: {len(masses)}")
                _itk_log.debug("=== END DEBUG ===\n")
                return masses
                
        except Exception as e:
            _itk_log.exception("Handled exception in get_masses_only")
            _itk_log.error(f"Error getting masses: {e!s}")
            import traceback
            traceback.print_exc()
            return None

    def find_closest_masses(self, available_masses, target_masses, max_diff=0.5):
        """
        Find the closest available masses to the target masses within tolerance.
        
        Args:
            available_masses (np.ndarray): Array of available masses
            target_masses (list): List of target masses
            max_diff (float): Maximum allowed difference
            
        Returns:
            dict: Mapping of target masses to actual masses
        """
        mass_mapping = {}
        for target in target_masses:
            differences = np.abs(available_masses - target)
            min_diff_idx = np.argmin(differences)
            min_diff = differences[min_diff_idx]
            
            if min_diff <= max_diff:
                mass_mapping[target] = available_masses[min_diff_idx]
            
        return mass_mapping

    def process_nu_data(self):
        """
        Process Nu Instruments data.
        
        Args:
            None
            
        Returns:
            tuple: (selected_data_dict, run_info, time_array, analysis_datetime)
        """
        run_info_path = Path(self.folder_path) / "run.info"
        if not run_info_path.exists():
            raise FileNotFoundError(f"run.info not found in {self.folder_path}")

        with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
            run_info = json.load(fp)
        analysis_datetime = run_info.get("AnalysisDateTime", "Unknown")
        self.progress.emit(10)
        
        seg = run_info["SegmentInfo"][0]
        acqtime = seg["AcquisitionPeriodNs"] * 1e-9
        accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
        dwell_time = acqtime * accumulations

        self.progress.emit(20)

        def _read_progress(frac):
            self.progress.emit(int(20 + frac * 40))

        masses, signals, run_info = loading.vitesse_loading.read_nu_directory(
            path=self.folder_path,
            max_integ_files=None,
            autoblank=True,
            cycle=None,
            segment=None,
            raw=False,
            progress_callback=_read_progress,
        )
        
        self.progress.emit(60)

        mass_mapping = self.find_closest_masses(masses, self.selected_masses)
        
        if not mass_mapping:
            _itk_log.info(
                "%s has none of the selected isotopes (measured m/z %.1f–%.1f); nothing loaded for it",
                self.sample_name, float(np.min(masses)), float(np.max(masses)))
            return {}, run_info, np.arange(len(signals)) * dwell_time, analysis_datetime

        selected_masses_dict = {
            f"{int(target_mass)}": actual_mass 
            for target_mass, actual_mass in mass_mapping.items()
        }
        
        self.progress.emit(75)

        selected_data = loading.vitesse_loading.select_nu_signals(
            masses=masses,
            signals=signals,
            selected_masses=selected_masses_dict,
            max_mass_diff=self.max_mass_diff
        )
        
        self.progress.emit(90)

        selected_data_dict = {}
        for target_mass in self.selected_masses:
            if target_mass in mass_mapping:
                actual_mass = mass_mapping[target_mass]
                label = f"{int(target_mass)}"
                if label in selected_data.dtype.names:
                    selected_data_dict[target_mass] = selected_data[label].copy()

        del selected_data  

        time_array = np.arange(len(signals)) * dwell_time
        
        return selected_data_dict, run_info, time_array, analysis_datetime

    def process_tofwerk_data(self):
        """
        Process TOFWERK data.
        
        Args:
            None
            
        Returns:
            tuple: (selected_data_dict, run_info, time_array, analysis_datetime)
        """
        path = Path(self.folder_path)
        
        _itk_log.debug("\n=== DEBUG: process_tofwerk_data ===")
        _itk_log.debug(f"Processing path: {path}")
        _itk_log.debug(f"Selected masses: {self.selected_masses}")
        
        if path.is_file():
            h5_file = path
            _itk_log.debug(f"Using single file: {h5_file}")
        else:
            h5_files = [f for f in path.glob("*.h5") if loading.tofwerk_loading.is_tofwerk_file(f)]
            if not h5_files:
                raise FileNotFoundError("No valid TOFWERK .h5 files found")
            h5_file = h5_files[0]
            _itk_log.debug(f"Using first .h5 file in directory: {h5_file}")
        
        self.progress.emit(20)

        def _read_progress(frac):
            self.progress.emit(int(20 + frac * 40))

        _itk_log.debug("Reading TOFWERK data...")
        data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(
            h5_file, progress_callback=_read_progress
        )
        
        _itk_log.debug("\n--- TOFWERK DATA PROCESSING ---")
        _itk_log.debug(f"Data shape: {data.shape}")
        _itk_log.debug(f"Data dtype: {data.dtype}")
        if hasattr(data.dtype, 'names') and data.dtype.names:
            _itk_log.debug(f"Data field names: {list(data.dtype.names)}")
            _itk_log.debug(f"First few field names: {list(data.dtype.names)[:10]}")
        
        _itk_log.debug(f"Info shape: {info.shape}")
        _itk_log.debug(f"Dwell time: {dwell_time}")
        
        self.progress.emit(60)
        
        if 'mass' in info.dtype.names:
            masses = info['mass']
            _itk_log.debug("Using 'mass' field from info")
        else:
            _itk_log.debug("No 'mass' field, extracting from labels...")
            try:
                masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                 for label in info['label']])
                _itk_log.debug("Successfully extracted masses from labels")
            except Exception as e:
                _itk_log.error(f"Failed to extract masses from labels: {e}")
                raise ValueError("Could not extract masses from TOFWERK data")
        
        _itk_log.debug(f"Available masses: {masses[:10]}... (showing first 10)")
        _itk_log.debug(f"Mass range: {np.min(masses):.4f} to {np.max(masses):.4f}")
        
        mass_mapping = self.find_closest_masses(masses, self.selected_masses)
        _itk_log.debug(f"Mass mapping found: {mass_mapping}")
        
        if not mass_mapping:
            raise ValueError("No matching masses found within tolerance. Available masses: " + 
                        ", ".join(f"{m:.4f}" for m in masses[:20]))
        
        self.progress.emit(75)
        
        selected_data_dict = {}
        _itk_log.debug("\nExtracting data for selected masses...")
        
        for target_mass in self.selected_masses:
            if target_mass in mass_mapping:
                actual_mass = mass_mapping[target_mass]
                _itk_log.debug(f"Processing target mass {target_mass} -> actual mass {actual_mass}")
                
                mass_idx = np.argmin(np.abs(masses - actual_mass))
                _itk_log.debug(f"Mass index: {mass_idx}")
                
                if hasattr(data.dtype, 'names') and data.dtype.names and len(data.dtype.names) > mass_idx:
                    field_name = data.dtype.names[mass_idx]
                    _itk_log.debug(f"Using field name: {field_name}")
                    selected_data_dict[target_mass] = data[field_name].copy()
                    _itk_log.debug(f"Data shape for this mass: {selected_data_dict[target_mass].shape}")
                    _itk_log.debug(f"Data sample (first 5 values): {selected_data_dict[target_mass][:5]}")
                else:
                    _itk_log.warning("Fallback: using array indexing")
                    if len(data.shape) > 1 and data.shape[1] > mass_idx:
                        selected_data_dict[target_mass] = data[:, mass_idx].copy()
                        _itk_log.debug(f"Data shape for this mass: {selected_data_dict[target_mass].shape}")
                    else:
                        selected_data_dict[target_mass] = data.copy()
                        _itk_log.debug("Using entire data array (single mass?)")
        
        _itk_log.debug(f"Successfully extracted data for {len(selected_data_dict)} masses")
        n_timepoints = len(data)
        del data 

        self.progress.emit(90)
        
        time_array = np.arange(n_timepoints) * dwell_time
        _itk_log.debug(f"Time array length: {len(time_array)}, range: {time_array[0]:.6f} to {time_array[-1]:.6f}")
        
        analysis_datetime = loading.tofwerk_loading.tofwerk_analysis_time(h5_file) or "Unknown"

        run_info = {
            "DataFormat": "TOFWERK",
            "DwellTime": dwell_time,
            "NumberOfMasses": len(masses),
            "OriginalFile": str(h5_file),
            "AnalysisDateTime": analysis_datetime
        }
        
        _itk_log.debug("=== END DEBUG ===\n")
        return selected_data_dict, run_info, time_array, analysis_datetime

    def run(self):
        """Execute the data processing thread.

        Args:
            None
        """
        try:
            self.progress.emit(0)
            
            data_format = self.detect_data_format(self.folder_path)
            _itk_log.debug(f"\nProcessing {data_format} format for sample: {self.sample_name}")
            
            if data_format == "nu":
                selected_data_dict, run_info, time_array, analysis_datetime = self.process_nu_data()
            elif data_format == "tofwerk":
                selected_data_dict, run_info, time_array, analysis_datetime = self.process_tofwerk_data()
            else:
                raise ValueError(f"Unknown data format in {self.folder_path}")
            
            self.progress.emit(100)
            _itk_log.debug(f"Successfully processed {self.sample_name} - {len(selected_data_dict)} masses extracted")
            self.finished.emit(selected_data_dict, run_info, time_array, self.sample_name, analysis_datetime)

        except Exception as e:
            _itk_log.exception("Handled exception in run")
            _itk_log.error(f"Error processing {self.sample_name}: {e!s}")
            import traceback
            traceback.print_exc()
            self.error.emit(f"Processing error: {e!s}")
        finally:
            self.cleanup()