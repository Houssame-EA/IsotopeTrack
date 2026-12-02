# `zip_copy.py`

Copy entries between zip archives without decompressing them.

A project save writes a new archive next to the old one. Entries whose
content has not changed since the last save are carried over byte for byte,
still compressed, instead of being decompressed and compressed again, which
is what made saving large projects slow.

---

## Constants

| Name | Value |
|------|-------|
| `_LOCAL_HEADER_SIGNATURE` | `b'PK\x03\x04'` |
| `_DATA_DESCRIPTOR_FLAG` | `8` |
| `_ENCRYPTED_FLAG` | `1` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `read_raw_entry` | `(src_zf, info)` | Return the stored (still compressed) bytes of one entry. |
| `copy_raw_entry` | `(src_zf, dst_zf, name, arcname=None)` | Copy one entry from *src_zf* into *dst_zf* without recompressing it. |
| `_fresh_info` | `(info, arcname)` | A ZipInfo for *arcname* with the same date, attributes and compression as *info*. |
| `_write_raw` | `(dst_zf, info, arcname, data)` | Append already-compressed *data* to *dst_zf* as entry *arcname*. |
