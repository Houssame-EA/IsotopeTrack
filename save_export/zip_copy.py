"""Copy entries between zip archives without decompressing them.

A project save writes a new archive next to the old one. Entries whose
content has not changed since the last save are carried over byte for byte,
still compressed, instead of being decompressed and compressed again, which
is what made saving large projects slow.
"""
from __future__ import annotations

import logging
import struct
import zipfile

_itk_log = logging.getLogger("IsotopeTrack.save_export.zip_copy")

_LOCAL_HEADER_SIGNATURE = b"PK\x03\x04"
_DATA_DESCRIPTOR_FLAG = 0x08
_ENCRYPTED_FLAG = 0x01


def read_raw_entry(src_zf, info):
    """Return the stored (still compressed) bytes of one entry.

    Args:
        src_zf (zipfile.ZipFile): Archive opened for reading.
        info (zipfile.ZipInfo): Entry of *src_zf*.

    Returns:
        bytes: The entry data exactly as stored in the archive.

    Raises:
        zipfile.BadZipFile: When the local header is not where the central
            directory says it is.
    """
    with src_zf._lock:
        fp = src_zf.fp
        fp.seek(info.header_offset)
        header = fp.read(zipfile.sizeFileHeader)
        if len(header) != zipfile.sizeFileHeader or header[:4] != _LOCAL_HEADER_SIGNATURE:
            raise zipfile.BadZipFile(f"Bad local header for {info.filename}")
        fields = struct.unpack(zipfile.structFileHeader, header)
        name_len = fields[zipfile._FH_FILENAME_LENGTH]
        extra_len = fields[zipfile._FH_EXTRA_FIELD_LENGTH]
        fp.seek(name_len + extra_len, 1)
        data = fp.read(info.compress_size)
    if len(data) != info.compress_size:
        raise zipfile.BadZipFile(f"Truncated data for {info.filename}")
    return data


def copy_raw_entry(src_zf, dst_zf, name, arcname=None):
    """Copy one entry from *src_zf* into *dst_zf* without recompressing it.

    The compressed bytes, CRC and sizes are carried over as they are. When the
    entry cannot be copied that way (encrypted, or the archive is not laid
    out as expected), it is read normally and written again with the same
    compression, so the result is always a valid entry.

    Args:
        src_zf (zipfile.ZipFile): Archive opened for reading.
        dst_zf (zipfile.ZipFile): Archive opened for writing, not in append mode
            on the same file as *src_zf*.
        name (str): Entry name in *src_zf*.
        arcname (str | None): Entry name in *dst_zf*; *name* when None.

    Returns:
        bool: True when the bytes were copied as-is, False when the entry had
        to be decompressed and written again.
    """
    info = src_zf.getinfo(name)
    arcname = arcname or name
    if not (info.flag_bits & _ENCRYPTED_FLAG):
        try:
            data = read_raw_entry(src_zf, info)
            _write_raw(dst_zf, info, arcname, data)
            return True
        except (zipfile.BadZipFile, OSError, struct.error):
            _itk_log.exception("Raw copy of %s failed, writing it again instead", name)
    dst_zf.writestr(_fresh_info(info, arcname), src_zf.read(name))
    return False


def _fresh_info(info, arcname):
    """A ZipInfo for *arcname* with the same date, attributes and compression as *info*."""
    new = zipfile.ZipInfo(arcname, date_time=info.date_time)
    new.compress_type = info.compress_type
    new.external_attr = info.external_attr
    new.create_system = info.create_system
    new.comment = info.comment
    return new


def _write_raw(dst_zf, info, arcname, data):
    """Append already-compressed *data* to *dst_zf* as entry *arcname*."""
    new = _fresh_info(info, arcname)
    new.flag_bits = info.flag_bits & ~_DATA_DESCRIPTOR_FLAG
    new.CRC = info.CRC
    new.compress_size = info.compress_size
    new.file_size = info.file_size
    zip64 = (new.file_size > zipfile.ZIP64_LIMIT
             or new.compress_size > zipfile.ZIP64_LIMIT)
    with dst_zf._lock:
        if getattr(dst_zf, "_writing", False):
            raise ValueError("Cannot copy an entry while another is being written")
        dst_zf._writecheck(new)
        dst_zf._didModify = True
        new.header_offset = dst_zf.fp.tell()
        dst_zf.fp.write(new.FileHeader(zip64))
        dst_zf.fp.write(data)
        dst_zf.filelist.append(new)
        dst_zf.NameToInfo[new.filename] = new
        dst_zf.start_dir = dst_zf.fp.tell()
