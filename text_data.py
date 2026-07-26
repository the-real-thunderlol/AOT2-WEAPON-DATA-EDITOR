"""Live weapon names from LINKDATA_REGION_EU.BIN entry 6 (English text).

The entry is zlib-compressed in the archive; it is decompressed in memory
only — nothing is written to disk. Names are read fresh on every load so
user modifications to the REGION archive show up automatically.

Message-container format:
    u32 section_count, u32 section_offset[n] (absolute);
    section: u32 count, count*(u32 offset rel. to section, u32 len incl NUL), blob
Names: section 2 = blades, 4 = scabbards, 6 = ODM gear, 8 = horses;
24 = guns, 26 = ammo belts, 28 = AP-ODM (EDEN container only).
REGION_EU entry 6 has 20 sections; REGION_EDEN_EU entry 6 has 31 (a superset,
same indices for the shared sections) — prefer EDEN when available.
"""
import struct
import zlib

VALID_SECTION_COUNTS = (20, 31)

_ZLIB_SECOND = {0x01, 0x5E, 0x9C, 0xDA}


def decompress_entry(data):
    """Multi-segment zlib decompression (same scheme as the extractor):
    scan for stream starts, decompress each, concatenate."""
    starts = []
    pos = 0
    while pos < len(data) - 1:
        pos = data.find(b"\x78", pos)
        if pos == -1:
            break
        if data[pos + 1] in _ZLIB_SECOND and (0x78 * 256 + data[pos + 1]) % 31 == 0:
            try:
                zlib.decompressobj().decompress(data[pos:pos + 256])
                starts.append(pos)
                pos += 2
                continue
            except zlib.error:
                pass
        pos += 1
    chunks = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(data)
        try:
            chunks.append(zlib.decompressobj().decompress(data[start:end]))
        except zlib.error:
            pass
    return b"".join(chunks)


def parse_section(blob, section_index):
    (nsec,) = struct.unpack_from("<I", blob, 0)
    if nsec not in VALID_SECTION_COUNTS:
        raise ValueError(f"unexpected text container ({nsec} sections)")
    if section_index >= nsec:
        raise IndexError(f"container has no section {section_index}")
    base = struct.unpack_from(f"<{nsec}I", blob, 4)[section_index]
    (count,) = struct.unpack_from("<I", blob, base)
    out = []
    for i in range(count):
        off, ln = struct.unpack_from("<II", blob, base + 4 + i * 8)
        raw = blob[base + off:base + off + ln].rstrip(b"\x00")
        out.append(raw.decode("utf-8", errors="replace"))
    return out


def load_names(region_archive, entry_index, section_indices):
    """Return {text_section_index: [names]} for the sections the container
    actually has; raises only if the container itself is unreadable."""
    data = region_archive.read_entry(entry_index)
    e = region_archive.entries[entry_index]
    blob = data if e.stored_raw else decompress_entry(data)
    out = {}
    for si in section_indices:
        try:
            out[si] = parse_section(blob, si)
        except IndexError:
            pass  # base container lacks DLC sections
    return out
