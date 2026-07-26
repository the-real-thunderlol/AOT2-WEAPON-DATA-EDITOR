"""Equipment table — patched equipment container, PATCH_000 entry 10.

Container: 4-byte header (302), then 112-byte records back-to-back.
Bytes 4-15 are record 0's price block (cost/sell/3-quarter), not header.
Records start at byte 4; Cost is the first field (@0) of each record.

    Blades     @4       128 x 112  u16 @0 Cost, @18 Sharpness, @22 Blade Length, @24 Durability
    Scabbards  @14340   128 x 112  u16 @0 Cost, @18 Gas Capacity, @20 Gas Capacity 2, @22 Max Blades
    ODM Gear   @28676   128 x 112  u16 @0 Cost, @18 Reel Speed, @20 Anchor Range, @22 Anchor Strength
    Horses     @43012    33 x  36  u16 @0 Cost, @12 Speed, @14 Stamina
    Guns       @157596  128 x 112  u16 @0 Cost, @18 Power, @22 Successive Fire, @24 Projectile Speed
    Ammo Belts @171932  128 x 112  u16 @0 Cost, @18 Gas Capacity, @20 Gas Pressure, @22 Precision
    AP-ODM     @186268  128 x 112  u16 @0 Cost, @18 Reel Speed, @20 Anchor Range, @22 Anchor Strength

Gun rate values map to in-game labels:
    Successive Fire: Slow=70 Sluggish=85 Normal=100 Nimble=130 Fast=160
    Projectile Spd:  Slow=80 Sluggish=100 Normal=120 Nimble=140 Fast=160

name_section = section index inside the text container (entry 6):
sections 2/4/6/8 exist in both REGION_EU (20 sections) and REGION_EDEN_EU (31,
a superset); 24/26/28 (guns/ammo/AP-ODM) exist only in REGION_EDEN_EU.
"""
import struct
from collections import namedtuple

U16_MAX = 65535

Section = namedtuple("Section", "key label base stride slots fields name_section")

SECTIONS = (
    Section("blades", "BLADES", 4, 112, 128,
            (("Sharpness", 18), ("Blade Length", 22), ("Durability", 24), ("Cost", 0)), 2),
    Section("scabbards", "SCABBARDS", 14340, 112, 128,
            (("Gas Capacity", 18), ("Gas Capacity 2", 20), ("Max Blades", 22), ("Cost", 0)), 4),
    Section("odm", "ODM GEAR", 28676, 112, 128,
            (("Reel Speed", 18), ("Anchor Range", 20), ("Anchor Strength", 22), ("Cost", 0)), 6),
    Section("horses", "HORSES", 43012, 36, 33,
            (("Speed", 12), ("Stamina", 14), ("Cost", 0)), 8),
    Section("guns", "GUNS", 157596, 112, 128,
            (("Power", 18), ("Successive Fire", 22), ("Projectile Speed", 24), ("Cost", 0)), 24),
    Section("ammo", "AMMO BELTS", 171932, 112, 128,
            (("Gas Capacity", 18), ("Gas Pressure", 20), ("Precision", 22), ("Cost", 0)), 26),
    Section("apodm", "AP-ODM", 186268, 112, 128,
            (("Reel Speed", 18), ("Anchor Range", 20), ("Anchor Strength", 22), ("Cost", 0)), 28),
)


def clamp(value):
    """0..65535; out-of-range input is clamped, not rejected."""
    return max(0, min(int(value), U16_MAX))


class EquipTable:
    """Operates on the raw entry blob (bytearray); same-size in-place edits."""

    def __init__(self, blob):
        self.blob = bytearray(blob)

    def _off(self, section, row, field_off):
        return section.base + row * section.stride + field_off

    def get(self, section, row, field_off):
        return struct.unpack_from("<H", self.blob,
                                  self._off(section, row, field_off))[0]

    def set(self, section, row, field_off, value):
        struct.pack_into("<H", self.blob,
                         self._off(section, row, field_off), clamp(value))

    def stats(self, section, row):
        return {name: self.get(section, row, off)
                for name, off in section.fields}

    def bytes(self):
        return bytes(self.blob)
