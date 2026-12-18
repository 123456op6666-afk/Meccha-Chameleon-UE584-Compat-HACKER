"""Runtime compatibility patch for the MECCHA CHAMELEON UE 5.8.4 build."""

import struct

GUOBJECTS_RVA = 0xB0058C0
FUOBJECT_ITEM_SIZE = 24
FUOBJECT_ITEM_OBJECT_OFFSET = 8


def _u32(pm, address):
    return struct.unpack("<I", pm.read_bytes(address, 4))[0]


def _u64(pm, address):
    return struct.unpack("<Q", pm.read_bytes(address, 8))[0]


def apply(core):
    """Apply the verified UE 5.8.4 global and object-item layout."""

    def scan_guobject_array(self):
        module = core.pymem.process.base_module(self.pm.process_handle)
        address = int(module.lpBaseOfDll) + GUOBJECTS_RVA
        try:
            chunks = _u64(self.pm, address)
            num = _u32(self.pm, address + 8)
            maximum = _u32(self.pm, address + 12)
            chunk_count = _u32(self.pm, address + 16)
        except Exception:
            return 0
        if not chunks or not (1 <= num <= maximum <= 50_000_000):
            return 0
        if not (1 <= chunk_count <= 1024):
            return 0
        return address

    def iter_objects(self):
        try:
            chunks = _u64(self.pm, self.guobject_array)
            num = _u32(self.pm, self.guobject_array + 8)
            chunk_count = _u32(self.pm, self.guobject_array + 16)
        except Exception:
            return
        if not chunks or not (1 <= num <= 50_000_000):
            return
        if not (1 <= chunk_count <= 1024):
            return
        for index in range(num):
            chunk_index = index >> 16
            if chunk_index >= chunk_count:
                break
            chunk = _u64(self.pm, chunks + chunk_index * 8)
            if not chunk:
                continue
            item = chunk + (index & 0xFFFF) * FUOBJECT_ITEM_SIZE
            obj = _u64(self.pm, item + FUOBJECT_ITEM_OBJECT_OFFSET)
            if obj:
                yield obj

    def verify_globals(self):
        try:
            num = _u32(self.pm, self.guobject_array + 8)
            maximum = _u32(self.pm, self.guobject_array + 12)
            chunk_count = _u32(self.pm, self.guobject_array + 16)
        except Exception:
            return False
        if not (1 <= num <= maximum <= 50_000_000):
            return False
        if not (1 <= chunk_count <= 1024):
            return False
        return self.objects.find_class("Class") != 0

    original_resolve = core.OffsetResolver.resolve

    def resolve(self, class_name, prop_name):
        if class_name == "Player":
            class_name = "LocalPlayer"
        return original_resolve(self, class_name, prop_name)

    core.MecchaESP._scan_guobject_array = scan_guobject_array
    core.MecchaESP._verify_globals = verify_globals
    core.UObjectArray.iter_objects = iter_objects
    core.OffsetResolver.resolve = resolve
    return core
