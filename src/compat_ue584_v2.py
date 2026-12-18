"""Runtime compatibility and ESP fixes for MECCHA CHAMELEON UE 5.8.4."""

import ctypes
import math
import os
import struct

GUOBJECTS_RVA = 0xB0058C0
FUOBJECT_ITEM_SIZE = 24
FUOBJECT_ITEM_OBJECT_OFFSET = 8
PAWN_PLAYER_STATE_OFFSET = 0x2C8
ACTOR_FLAGS_OFFSET = 0x5A
CAN_BE_DAMAGED_MASK = 0x04
CHARACTER_DEAD_OFFSET = 0x5AA
CHARACTER_HEALTH_OFFSET = 0x638
CHARACTER_MAX_HEALTH_OFFSET = 0x640
DEFAULT_PLAYER_ESP_MAX_DISTANCE_CM = 7500.0
SURVIVOR_GUARD_VK = 0x77  # F8

_SPECTATOR_TOKENS = ("spectate", "spectator", "observer", "freecam", "defaultpawn")


def _u8(pm, address):
    return pm.read_bytes(address, 1)[0]


def _u32(pm, address):
    return struct.unpack("<I", pm.read_bytes(address, 4))[0]


def _u64(pm, address):
    return struct.unpack("<Q", pm.read_bytes(address, 8))[0]


def _f64(pm, address):
    return struct.unpack("<d", pm.read_bytes(address, 8))[0]


def _write_u8(pm, address, value):
    pm.write_bytes(address, bytes((value & 0xFF,)), 1)


def _write_f64(pm, address, value):
    pm.write_bytes(address, struct.pack("<d", float(value)), 8)


def _base_module(core, pm):
    return core.pymem.process.base_module(pm.process_handle)


def _distance(a, b):
    return math.sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))


def apply(core, ui=None):
    """Apply object-layout, player filtering, focus and survivor-guard fixes."""

    if getattr(core, "_ue584_compat_v2_applied", False):
        if ui is not None:
            apply_ui(core, ui)
        return core

    def scan_guobject_array(self):
        module = _base_module(core, self.pm)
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
        return (
            1 <= num <= maximum <= 50_000_000
            and 1 <= chunk_count <= 1024
            and self.objects.find_class("Class") != 0
        )

    original_resolve = core.OffsetResolver.resolve

    def resolve(self, class_name, prop_name):
        if class_name == "Player":
            class_name = "LocalPlayer"
        return original_resolve(self, class_name, prop_name)

    original_iter_players = core.MecchaESP.iter_players

    def pawn_class_name(self, pawn):
        if not pawn:
            return ""
        try:
            return self.objects.class_name(pawn) or ""
        except Exception:
            return ""

    def is_live_combat_pawn(self, pawn, player_state=0):
        class_name = pawn_class_name(self, pawn)
        lowered = class_name.lower()
        if not pawn or any(token in lowered for token in _SPECTATOR_TOKENS):
            return False
        if "firstpersoncharacter" not in lowered:
            return False
        try:
            back_ps = _u64(self.pm, pawn + PAWN_PLAYER_STATE_OFFSET)
            if player_state and back_ps and back_ps != player_state:
                return False
            if _u8(self.pm, pawn + CHARACTER_DEAD_OFFSET) != 0:
                return False
            health = _f64(self.pm, pawn + CHARACTER_HEALTH_OFFSET)
            maximum = _f64(self.pm, pawn + CHARACTER_MAX_HEALTH_OFFSET)
            if math.isfinite(maximum) and maximum > 0:
                if not math.isfinite(health) or health <= 0:
                    return False
        except Exception:
            return False
        return True

    def iter_players(self, include_local=True, team_filter=False, enemy_only=False):
        for pdata in original_iter_players(
            self,
            include_local=include_local,
            team_filter=team_filter,
            enemy_only=enemy_only,
        ):
            pawn = int(pdata.get("actor") or 0)
            player_state = int(pdata.get("player_state") or 0)
            if not is_live_combat_pawn(self, pawn, player_state):
                continue
            class_name = pawn_class_name(self, pawn).lower()
            if "survivor" in class_name:
                pdata.update(role="Survivor", is_hunter=False, is_survivor=True)
            elif "hunter" in class_name:
                pdata.update(role="Hunter", is_hunter=True, is_survivor=False)
            yield pdata

    def local_survivor(self):
        try:
            world = self._get_world()
            pc = self._get_local_controller(world) if world else 0
            pawn = core.rp(
                self.pm, pc + self.offsets["APlayerController::AcknowledgedPawn"]
            ) if pc else 0
            ps = core.rp(
                self.pm, pc + self.offsets["AController::PlayerState"]
            ) if pc else 0
            if "survivor" not in pawn_class_name(self, pawn).lower():
                return 0, 0
            return (pawn, ps) if is_live_combat_pawn(self, pawn, ps) else (0, 0)
        except Exception:
            return 0, 0

    def survivor_guard_tick(self):
        """Keep the local survivor damage-disabled without moving the pawn."""
        pawn, _ = local_survivor(self)
        if not pawn:
            return False
        try:
            restore = getattr(self, "_compat_guard_restore", None)
            if restore is None:
                restore = {}
                self._compat_guard_restore = restore
            flags = _u8(self.pm, pawn + ACTOR_FLAGS_OFFSET)
            restore.setdefault(pawn, flags)
            _write_u8(self.pm, pawn + ACTOR_FLAGS_OFFSET, flags & ~CAN_BE_DAMAGED_MASK)
            maximum = _f64(self.pm, pawn + CHARACTER_MAX_HEALTH_OFFSET)
            if math.isfinite(maximum) and 0.0 < maximum <= 1_000_000.0:
                _write_f64(self.pm, pawn + CHARACTER_HEALTH_OFFSET, maximum)
            _write_u8(self.pm, pawn + CHARACTER_DEAD_OFFSET, 0)
            return True
        except Exception:
            return False

    def survivor_guard_restore(self):
        restore = getattr(self, "_compat_guard_restore", {})
        for pawn, original_flags in list(restore.items()):
            try:
                if pawn_class_name(self, pawn):
                    _write_u8(self.pm, pawn + ACTOR_FLAGS_OFFSET, original_flags)
            except Exception:
                pass
        restore.clear()

    core.MecchaESP._scan_guobject_array = scan_guobject_array
    core.MecchaESP._verify_globals = verify_globals
    core.MecchaESP._compat_pawn_class_name = pawn_class_name
    core.MecchaESP._compat_is_live_combat_pawn = is_live_combat_pawn
    core.MecchaESP._compat_local_survivor = local_survivor
    core.MecchaESP.survivor_guard_tick = survivor_guard_tick
    core.MecchaESP.survivor_guard_restore = survivor_guard_restore
    core.MecchaESP.iter_players = iter_players
    core.UObjectArray.iter_objects = iter_objects
    core.OffsetResolver.resolve = resolve
    core._ue584_compat_v2_applied = True
    if ui is not None:
        apply_ui(core, ui)
    return core


def apply_ui(core, ui):
    """Patch overlay culling, foreground visibility and the F8 guard hotkey."""

    if getattr(ui.Overlay, "_ue584_compat_v2_applied", False):
        return
    max_distance = float(
        os.environ.get(
            "MECCHA_PLAYER_ESP_MAX_DISTANCE_CM",
            DEFAULT_PLAYER_ESP_MAX_DISTANCE_CM,
        )
    )
    original_init = ui.Overlay.__init__
    original_build_snapshot = ui.Overlay._build_snapshot
    original_adapt_rate = ui.Overlay._adapt_rate
    original_poll_keys = ui.Overlay._poll_keys

    def overlay_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self._survivor_guard_enabled = False
        self._survivor_guard_key_down = False
        app = ui.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.esp.survivor_guard_restore)

    def build_snapshot(self):
        snap = original_build_snapshot(self)
        if not snap or not snap.get("ok"):
            return snap
        cam_loc = (snap.get("cam") or {}).get("loc")
        players = []
        for pdata in snap.get("players") or []:
            pawn = int(pdata.get("actor") or 0)
            ps = int(pdata.get("player_state") or 0)
            if not self.esp._compat_is_live_combat_pawn(pawn, ps):
                if ps:
                    self._tracked.pop(ps, None)
                continue
            pos = pdata.get("pos")
            if (
                not pdata.get("is_local")
                and cam_loc and pos
                and _distance(pos, cam_loc) > max_distance
            ):
                continue
            players.append(pdata)
        snap["players"] = players
        return snap

    def adapt_rate(self):
        original_adapt_rate(self)
        should_show = bool(
            getattr(self, "_game_focused", False)
            and getattr(self.config, "enabled", True)
        )
        if self.isVisible() != should_show:
            self.setVisible(should_show)

    def notify(self, message):
        self._camo_notification = message
        self._camo_notification_tick = ctypes.windll.kernel32.GetTickCount()
        ctypes.windll.user32.MessageBeep(0xFFFFFFFF)

    def poll_keys(self):
        original_poll_keys(self)
        down = bool(
            ctypes.windll.user32.GetAsyncKeyState(SURVIVOR_GUARD_VK) & 0x8000
        )
        previous = getattr(self, "_survivor_guard_key_down", False)
        if down and not previous:
            self._survivor_guard_enabled = not getattr(
                self, "_survivor_guard_enabled", False
            )
            if self._survivor_guard_enabled:
                applied = self.esp.survivor_guard_tick()
                notify(
                    self,
                    "Survivor Guard: ON" if applied
                    else "Survivor Guard: ON (waiting for survivor)",
                )
            else:
                self.esp.survivor_guard_restore()
                notify(self, "Survivor Guard: OFF")
        self._survivor_guard_key_down = down
        if getattr(self, "_survivor_guard_enabled", False):
            self.esp.survivor_guard_tick()

    ui.Overlay.__init__ = overlay_init
    ui.Overlay._build_snapshot = build_snapshot
    ui.Overlay._adapt_rate = adapt_rate
    ui.Overlay._poll_keys = poll_keys
    ui.Overlay._ue584_compat_v2_applied = True
