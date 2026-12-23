# `optional_packages.py`

Find out whether an optional package is there without loading it.

Loading a large package such as UMAP takes seconds, which is wasted at startup
when the answer is only needed to offer an option in a menu.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_installed` | `(name)` | Tell whether a top-level package can be imported. |
