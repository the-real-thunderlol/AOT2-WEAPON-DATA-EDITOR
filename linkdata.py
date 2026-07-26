"""LINKDATA archive access — TOC parsing and single-entry read/write.

No full extraction: entries are read/written in place via TOC offsets.
Archive layout (little-endian):
    header: u32 magic=491001, u32 entry_count, u32 offset_multiplier, u32 pad
    entry:  u32 start_offset (x multiplier), u32 pad,
            u32 compressed_size, u32 decompressed_size (0 = stored raw)
"""
import os
import struct

MAGIC = 491001

# Fixed entry indices (game data is frozen; last official patch 2024).
WEAPON_ENTRY = 10        # LINKDATA_PATCH_000.BIN — weapon/equipment table
NAMES_ENTRY  = 6          # LINKDATA_REGION_EU.BIN — English equipment text

PATCH_REL = os.path.join("LINKDATA", "PATCH", "LINKDATA_PATCH_000.BIN")
REGION_REL = os.path.join("LINKDATA", "REGION", "LINKDATA_REGION_EU.BIN")
REGION_EDEN_REL = os.path.join("LINKDATA", "REGION", "LINKDATA_REGION_EDEN_EU.BIN")

# Weapon container signature (safety net before any write).
WEAPON_HEADER = (302, 500, 50, 380)


class TocEntry:
    __slots__ = ("index", "offset", "comp_size", "decomp_size")

    def __init__(self, index, offset, comp_size, decomp_size):
        self.index = index
        self.offset = offset          # absolute byte offset in archive
        self.comp_size = comp_size
        self.decomp_size = decomp_size

    @property
    def stored_raw(self):
        return self.decomp_size == 0


class LinkData:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            magic, count, mult, _ = struct.unpack("<4I", f.read(16))
            if magic != MAGIC:
                raise ValueError(f"{os.path.basename(path)}: not a LINKDATA file")
            self.entries = []
            for i in range(count):
                off, _, comp, decomp = struct.unpack("<4I", f.read(16))
                self.entries.append(TocEntry(i, off * mult, comp, decomp))

    def read_entry(self, index):
        e = self.entries[index]
        with open(self.path, "rb") as f:
            f.seek(e.offset)
            return f.read(e.comp_size)

    def write_entry_raw(self, index, data):
        """In-place overwrite of a stored (uncompressed) entry. Same size only."""
        e = self.entries[index]
        if not e.stored_raw:
            raise ValueError(f"entry {index} is compressed; in-place write unsupported")
        if len(data) != e.comp_size:
            raise ValueError(f"entry {index}: size mismatch "
                             f"({len(data)} != {e.comp_size})")
        with open(self.path, "r+b") as f:
            f.seek(e.offset)
            f.write(data)


def paths_from_exe(exe_path):
    """Derive archive paths from the located game executable.
    Returns (patch, region_eden, region_base) — the region files may be
    missing; callers fall back for names."""
    game_dir = os.path.dirname(os.path.abspath(exe_path))
    patch = os.path.join(game_dir, PATCH_REL)
    if not os.path.isfile(patch):
        raise FileNotFoundError(f"Patch archive not found: {patch}")
    return (patch,
            os.path.join(game_dir, REGION_EDEN_REL),
            os.path.join(game_dir, REGION_REL))


def check_weapon_container(blob):
    """Sanity check before any write: entry 10 must be the weapon table."""
    if len(blob) < 16:
        return False
    return struct.unpack_from("<4I", blob, 0) == WEAPON_HEADER
