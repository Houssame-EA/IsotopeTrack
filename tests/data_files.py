"""Writes small data files for the tests, and sets them up as the import window does."""
from pathlib import Path

import numpy as np
import pandas as pd

from core.model import Isotope
from loading.csv import FileStructureDialog

COLUMNS = ("56Fe", "107Ag", "197Au")
TIME = "Time (ms)"


def table(points=2000, seed=0):
    """A time column in milliseconds and the counts of three isotopes.

    Args:
        points (int): Number of rows.
        seed (int): Start of the random numbers.

    Returns:
        pd.DataFrame: With a particle of 150 counts every 100 rows.
    """
    rng = np.random.default_rng(seed)
    counts = rng.poisson(2.0, (points, len(COLUMNS))).astype(float)
    counts[50::100] += 150
    return pd.DataFrame({TIME: np.arange(points) * 0.1,
                         **{name: counts[:, k] for k, name in enumerate(COLUMNS)}})


def write_data_file(path, data=None, above=()):
    """Write a table in the format that the name of the file asks for.

    Args:
        path (Path): Such as ``folder / "A.csv"``.
        data (pd.DataFrame | None): What to write; :func:`table` when None.
        above (Iterable[str]): Lines above the header.

    Returns:
        str: The path.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = table() if data is None else data
    if path.suffix == ".xlsx":
        with pd.ExcelWriter(path) as writer:
            data.to_excel(writer, index=False, startrow=len(above))
            for row, line in enumerate(above, 1):
                writer.sheets["Sheet1"].cell(row, 1, line)
    else:
        separator = "\t" if path.suffix == ".txt" else ","
        path.write_text("".join(f"{line}\n" for line in above) + data.to_csv(index=False, sep=separator))
    return str(path)


def set_up(paths, columns=COLUMNS, **settings):
    """What the import window gives when the user maps some columns.

    Args:
        paths (list[str]): The files.
        columns (Iterable[str]): Names of the columns, which are those of their
            isotopes.
        **settings: What else is set for every file, such as ``time_column``.

    Returns:
        dict: The configuration.
    """
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    window = FileStructureDialog(paths, None)
    config = window._build_import_config()
    window.close()
    for number, file in enumerate(config["files"]):
        file.update(settings)
        file["mappings"] = {f"{number}_{name}": {
            "column_name": name, "file_index": number,
            "isotope": {"symbol": Isotope.named(name).element, "mass": Isotope.named(name).mass,
                        "label": name}} for name in columns}
    return config
