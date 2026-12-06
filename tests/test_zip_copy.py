"""Tests for copying zip entries without recompressing them."""
import io
import os
import zipfile

import pytest

from save_export.zip_copy import copy_raw_entry


def _make_source(path, entries):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data, ctype in entries:
            zf.writestr(name, data, compress_type=ctype,
                        compresslevel=6 if ctype == zipfile.ZIP_DEFLATED else None)


@pytest.fixture
def source(tmp_path):
    entries = [
        ("reserve/S1/m_63.929.npy", os.urandom(1000) + b"\0" * 200_000, zipfile.ZIP_DEFLATED),
        ("arrays/S1.npz", os.urandom(50_000), zipfile.ZIP_STORED),
        ("reserve/Échantillon é/m_1.npy", b"abc" * 10_000, zipfile.ZIP_DEFLATED),
        ("empty.npy", b"", zipfile.ZIP_DEFLATED),
    ]
    path = tmp_path / "old.itproj"
    _make_source(path, entries)
    return path, entries


def test_copied_entries_read_back_identical(tmp_path, source):
    path, entries = source
    out = tmp_path / "new.itproj"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        dst.writestr("metadata.dat", b"fresh")
        for name, _, _ in entries:
            assert copy_raw_entry(src, dst, name)
        dst.writestr("manifest.json", b"{}")
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None
        assert zf.read("metadata.dat") == b"fresh"
        assert zf.read("manifest.json") == b"{}"
        for name, data, ctype in entries:
            assert zf.read(name) == data
            assert zf.getinfo(name).compress_type == ctype


def test_compressed_bytes_are_not_recompressed(tmp_path, source):
    path, entries = source
    out = tmp_path / "new.itproj"
    name = entries[0][0]
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        copy_raw_entry(src, dst, name)
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out) as b:
        ia, ib = a.getinfo(name), b.getinfo(name)
        assert (ia.CRC, ia.compress_size, ia.file_size) == (ib.CRC, ib.compress_size, ib.file_size)


def test_rename_on_copy(tmp_path, source):
    path, entries = source
    out = tmp_path / "new.itproj"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        copy_raw_entry(src, dst, entries[1][0], arcname="arrays/S1_renamed.npz")
    with zipfile.ZipFile(out) as zf:
        assert zf.read("arrays/S1_renamed.npz") == entries[1][1]


def test_copy_from_a_copy(tmp_path, source):
    path, entries = source
    mid, out = tmp_path / "mid.itproj", tmp_path / "out.itproj"
    for a, b in ((path, mid), (mid, out)):
        with zipfile.ZipFile(a) as src, zipfile.ZipFile(b, "w") as dst:
            for name, _, _ in entries:
                copy_raw_entry(src, dst, name)
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None
        for name, data, _ in entries:
            assert zf.read(name) == data


def test_source_written_with_data_descriptor(tmp_path):
    path = tmp_path / "stream.zip"
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        with zf.open("x.npy", "w") as f:
            f.write(b"hello" * 1000)
    path.write_bytes(raw.getvalue())
    out = tmp_path / "out.zip"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        copy_raw_entry(src, dst, "x.npy")
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None
        assert zf.read("x.npy") == b"hello" * 1000


def test_falls_back_when_raw_read_fails(tmp_path, source, monkeypatch):
    import save_export.zip_copy as zc

    def boom(*_):
        raise zipfile.BadZipFile("bad")

    monkeypatch.setattr(zc, "read_raw_entry", boom)
    path, entries = source
    out = tmp_path / "new.itproj"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        assert copy_raw_entry(src, dst, entries[0][0]) is False
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None
        assert zf.read(entries[0][0]) == entries[0][1]
        assert zf.getinfo(entries[0][0]).compress_type == zipfile.ZIP_DEFLATED
