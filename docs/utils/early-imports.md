# `early_imports.py`

Load the large scientific packages before PySide6.

Once PySide6 is loaded, it reads the source file of every module imported after
it, looking for the word "PySide6". For packages that have nothing to do with Qt
that means more than a thousand files read for nothing, which takes many seconds
when they are not in the computer's memory any more, such as after a restart.

``Run.py`` imports this module first. Only packages that the main window loads
anyway belong here, and none that import Qt themselves.

---

## Constants

| Name | Value |
|------|-------|
| `PACKAGES` | `('numpy', 'pandas', 'scipy.cluster.hierarchy', 'scipy.opt…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `load` | `()` | Import every package of :data:`PACKAGES`; one that is missing is skipped. |
