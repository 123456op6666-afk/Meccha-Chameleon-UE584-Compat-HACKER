"""Runtime compatibility and ESP fixes for MECCHA CHAMELEON UE 5.8.4."""

import ctypes
import math
import os
import struct
import time

GUOBJECTS_RVA = 0xB0058C0
FUOBJECT_ITEM_SIZE = 24
FUOBJECT_ITEM_OBJECT_OFFSET = 8
PAWN_PLAYER_STATE_OFFSET = 0x2C8
SPECTATE_MAIN_BODY_OFFSET = 0x3A0
ACTOR_FLAGS_OFFSET = 0x5A
CAN_BE_DAMAGED_MASK = 0x04
CHARACTER_DEAD_OFFSET = 0x5AA
CHARACTER_HEALTH_OFFSET = 0x638
CHARACTER_MAX_HEALTH_OFFSET = 0x640
CHARACTER_IS_HUNTER_OFFSET = 0xC3A
CHARACTER_WHISTLE_AUDIO_OFFSET = 0xB40
WHISTLE_AUDIO_ACTIVE_OFFSET = 0x9A
WHISTLE_AUDIO_ACTIVE_MASK = 0x10
WHISTLE_EVENT_TTL_S = 8.0
# PlayerArray already contains a small, authoritative player set.  Do not
# distance-cull it: spectator/mid-join cameras can spawn 200m+ from the match.
# A positive MECCHA_PLAYER_ESP_MAX_DISTANCE_CM can still opt into a limit.
DEFAULT_PLAYER_ESP_MAX_DISTANCE_CM = 0.0
SURVIVOR_GUARD_VK = 0x77  # F8
NOCLIP_VK = 0x76  # F7
ACTOR_ENABLE_COLLISION_OFFSET = 0x5D
ACTOR_ENABLE_COLLISION_MASK = 0x01
MOVER_COMPONENT_OFFSET = 0x358
MOVER_GRAVITY_OVERRIDE_OFFSET = 0x630
MOVER_EXTERNAL_FLAGS_OFFSET = 0x681
MOVER_ACCEPT_EXTERNAL_MOVEMENT_MASK = 0x02
MOVER_HAS_GRAVITY_OVERRIDE_OFFSET = 0x6A0
PAWN_CONTROL_INPUT_VECTOR_OFFSET = 0x2F0
PAWN_BLOCK_MOVEMENT_MODE_CHANGE_OFFSET = 0x898
PAWN_CURRENT_MOVEMENT_VELOCITY_OFFSET = 0x9E0
ACTOR_REPLICATE_MOVEMENT_FLAGS_OFFSET = 0x58
ACTOR_REPLICATE_MOVEMENT_MASK = 0x08
SCENE_COMPONENT_WORLD_TRANSLATION_OFFSET = 0x210
NOCLIP_SPEED_CM_S = 700.0
NOCLIP_CHARGE_SPEED_CM_S = 1600.0
SURVIVOR_GUARD_TRIGGER_CM = 1000.0
SURVIVOR_GUARD_JUMP_INTERVAL_S = 0.55
SURVIVOR_GUARD_JUMP_HOLD_S = 0.08

_SPECTATOR_TOKENS = ("spectate", "spectator", "observer", "freecam", "defaultpawn")


def _u8(pm, address):
    return pm.read_bytes(address, 1)[0]


def _u32(pm, address):
    return struct.unpack("<I", pm.read_bytes(address, 4))[0]


def _u64(pm, address):
    return struct.unpack("<Q", pm.read_bytes(address, 8))[0]


def _f64(pm, address):
    return struct.unpack("<d", pm.read_bytes(address, 8))[0]


def _f32(pm, address):
    return struct.unpack("<f", pm.read_bytes(address, 4))[0]


def _write_u8(pm, address, value):
    pm.write_bytes(address, bytes((value & 0xFF,)), 1)


def _write_f64(pm, address, value):
    pm.write_bytes(address, struct.pack("<d", float(value)), 8)


def _write_f32(pm, address, value):
    pm.write_bytes(address, struct.pack("<f", float(value)), 4)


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

    def resolve_combat_pawn(self, pawn):
        """Resolve spectator/transition pawns back to their replicated live body."""
        if not pawn:
            return 0
        class_name = pawn_class_name(self, pawn).lower()
        if any(token in class_name for token in _SPECTATOR_TOKENS):
            try:
                body = _u64(self.pm, pawn + SPECTATE_MAIN_BODY_OFFSET)
                body_class = pawn_class_name(self, body).lower()
                if body and "firstpersoncharacter" in body_class:
                    return body
            except Exception:
                return 0
        return pawn

    def iter_players(self, include_local=True, team_filter=False, enemy_only=False):
        body_cache = getattr(self, "_compat_player_body_cache", None)
        if body_cache is None:
            body_cache = {}
            self._compat_player_body_cache = body_cache
        for pdata in original_iter_players(
            self,
            include_local=include_local,
            team_filter=team_filter,
            enemy_only=enemy_only,
        ):
            raw_pawn = int(pdata.get("actor") or 0)
            player_state = int(pdata.get("player_state") or 0)
            pawn = resolve_combat_pawn(self, raw_pawn)
            if is_live_combat_pawn(self, pawn, player_state):
                if player_state:
                    body_cache[player_state] = pawn
            else:
                cached = int(body_cache.get(player_state, 0)) if player_state else 0
                if is_live_combat_pawn(self, cached, player_state):
                    pawn = cached
                elif player_state:
                    body_cache.pop(player_state, None)
            if not is_live_combat_pawn(self, pawn, player_state):
                continue
            pdata["actor"] = pawn
            try:
                pdata["pos"] = self.get_actor_root_pos(pawn)
            except Exception:
                pass
            # Pawn class names are not authoritative in this game: during
            # disguise, infection and mid-round conversion the live pawn may
            # be the neutral base class or retain an earlier class name.  The
            # replicated Blueprint IsHunter flag is the actual current role.
            try:
                is_hunter = bool(_u8(self.pm, pawn + CHARACTER_IS_HUNTER_OFFSET))
                pdata.update(
                    role="Hunter" if is_hunter else "Survivor",
                    is_hunter=is_hunter,
                    is_survivor=not is_hunter,
                )
            except Exception:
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

    def local_controlled_pawn(self):
        try:
            world = self._get_world()
            pc = self._get_local_controller(world) if world else 0
            pawn = core.rp(
                self.pm, pc + self.offsets["APlayerController::AcknowledgedPawn"]
            ) if pc else 0
            class_name = pawn_class_name(self, pawn).lower()
            if not pawn or "firstpersoncharacter" not in class_name:
                return 0
            return pawn
        except Exception:
            return 0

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

    def restore_noclip_state(self, pawn, state):
        try:
            if not pawn_class_name(self, pawn):
                return
            _write_u8(self.pm, pawn + ACTOR_ENABLE_COLLISION_OFFSET, int(state["collision"]))
            _write_u8(self.pm, pawn + ACTOR_REPLICATE_MOVEMENT_FLAGS_OFFSET, int(state["actor_net_flags"]))
            _write_u8(self.pm, pawn + PAWN_BLOCK_MOVEMENT_MODE_CHANGE_OFFSET, int(state["block_mode_change"]))
            mover = int(state.get("mover") or 0)
            if mover:
                self.pm.write_bytes(mover + MOVER_GRAVITY_OVERRIDE_OFFSET, state["gravity_override"], 24)
                _write_u8(self.pm, mover + MOVER_EXTERNAL_FLAGS_OFFSET, int(state["external_flags"]))
                _write_u8(self.pm, mover + MOVER_HAS_GRAVITY_OVERRIDE_OFFSET, int(state["has_gravity_override"]))
        except Exception:
            pass

    def noclip_tick(self):
        pawn = local_controlled_pawn(self)
        if not pawn:
            return False
        try:
            restore = getattr(self, "_compat_noclip_restore", None)
            if restore is None:
                restore = {}
                self._compat_noclip_restore = restore
            for old_pawn in tuple(restore):
                if old_pawn != pawn:
                    restore_noclip_state(self, old_pawn, restore.pop(old_pawn))

            root = _u64(self.pm, pawn + self.offsets["AActor::RootComponent"])
            if not root:
                return False
            location_address = root + self.offsets["USceneComponent::RelativeLocation"]
            current = [_f64(self.pm, location_address + i * 8) for i in range(3)]
            if not all(math.isfinite(v) for v in current):
                return False
            mover = _u64(self.pm, pawn + MOVER_COMPONENT_OFFSET)
            state = restore.get(pawn)
            if state is None:
                state = {
                    "collision": _u8(self.pm, pawn + ACTOR_ENABLE_COLLISION_OFFSET),
                    "actor_net_flags": _u8(self.pm, pawn + ACTOR_REPLICATE_MOVEMENT_FLAGS_OFFSET),
                    "block_mode_change": _u8(self.pm, pawn + PAWN_BLOCK_MOVEMENT_MODE_CHANGE_OFFSET),
                    "mover": mover,
                    "gravity_override": self.pm.read_bytes(mover + MOVER_GRAVITY_OVERRIDE_OFFSET, 24) if mover else bytes(24),
                    "external_flags": _u8(self.pm, mover + MOVER_EXTERNAL_FLAGS_OFFSET) if mover else 0,
                    "has_gravity_override": _u8(self.pm, mover + MOVER_HAS_GRAVITY_OVERRIDE_OFFSET) if mover else 0,
                    "desired": current,
                    "last_tick": time.monotonic(),
                }
                restore[pawn] = state
            elif mover and not int(state.get("mover") or 0):
                state.update(
                    mover=mover,
                    gravity_override=self.pm.read_bytes(mover + MOVER_GRAVITY_OVERRIDE_OFFSET, 24),
                    external_flags=_u8(self.pm, mover + MOVER_EXTERNAL_FLAGS_OFFSET),
                    has_gravity_override=_u8(self.pm, mover + MOVER_HAS_GRAVITY_OVERRIDE_OFFSET),
                )

            mover = int(state.get("mover") or mover or 0)
            if mover:
                self.pm.write_bytes(mover + MOVER_GRAVITY_OVERRIDE_OFFSET, bytes(24), 24)
                _write_u8(self.pm, mover + MOVER_HAS_GRAVITY_OVERRIDE_OFFSET, 1)
                _write_u8(
                    self.pm,
                    mover + MOVER_EXTERNAL_FLAGS_OFFSET,
                    _u8(self.pm, mover + MOVER_EXTERNAL_FLAGS_OFFSET) | MOVER_ACCEPT_EXTERNAL_MOVEMENT_MASK,
                )
            _write_u8(self.pm, pawn + PAWN_BLOCK_MOVEMENT_MODE_CHANGE_OFFSET, 1)
            _write_u8(
                self.pm,
                pawn + ACTOR_REPLICATE_MOVEMENT_FLAGS_OFFSET,
                _u8(self.pm, pawn + ACTOR_REPLICATE_MOVEMENT_FLAGS_OFFSET) & ~ACTOR_REPLICATE_MOVEMENT_MASK,
            )
            _write_u8(
                self.pm,
                pawn + ACTOR_ENABLE_COLLISION_OFFSET,
                _u8(self.pm, pawn + ACTOR_ENABLE_COLLISION_OFFSET) & ~ACTOR_ENABLE_COLLISION_MASK,
            )

            now = time.monotonic()
            dt = min(max(now - float(state.get("last_tick", now)), 0.0), 0.05)
            state["last_tick"] = now
            desired = state["desired"]
            forward_key = int(bool(ctypes.windll.user32.GetAsyncKeyState(0x57) & 0x8000)) - int(bool(ctypes.windll.user32.GetAsyncKeyState(0x53) & 0x8000))
            right_key = int(bool(ctypes.windll.user32.GetAsyncKeyState(0x44) & 0x8000)) - int(bool(ctypes.windll.user32.GetAsyncKeyState(0x41) & 0x8000))
            charge_down = bool(
                ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000
                or ctypes.windll.user32.GetAsyncKeyState(0x02) & 0x8000
            )
            control_x = control_y = velocity_x = velocity_y = 0.0
            try:
                control_x = _f64(self.pm, pawn + PAWN_CONTROL_INPUT_VECTOR_OFFSET)
                control_y = _f64(self.pm, pawn + PAWN_CONTROL_INPUT_VECTOR_OFFSET + 8)
                velocity_x = _f64(self.pm, pawn + PAWN_CURRENT_MOVEMENT_VELOCITY_OFFSET)
                velocity_y = _f64(self.pm, pawn + PAWN_CURRENT_MOVEMENT_VELOCITY_OFFSET + 8)
            except Exception:
                pass

            camera = self.get_camera() or {}
            rotation = camera.get("rot") or (0.0, 0.0, 0.0)
            yaw = math.radians(float(rotation[1]))
            direction_x = direction_y = 0.0
            if forward_key or right_key:
                length = math.sqrt(float(forward_key * forward_key + right_key * right_key))
                forward = forward_key / length
                right = right_key / length
                direction_x = math.cos(yaw) * forward - math.sin(yaw) * right
                direction_y = math.sin(yaw) * forward + math.cos(yaw) * right
            elif math.isfinite(control_x) and math.isfinite(control_y) and math.hypot(control_x, control_y) > 0.05:
                length = math.hypot(control_x, control_y)
                direction_x, direction_y = control_x / length, control_y / length
            elif charge_down:
                # Hunter charged dash can suppress ordinary WASD/control input.
                # Keep advancing along the aiming direction while either attack
                # button is held so walls and map bounds cannot stop the dash.
                direction_x, direction_y = math.cos(yaw), math.sin(yaw)
            elif math.isfinite(velocity_x) and math.isfinite(velocity_y) and math.hypot(velocity_x, velocity_y) > 100.0:
                length = math.hypot(velocity_x, velocity_y)
                direction_x, direction_y = velocity_x / length, velocity_y / length

            speed = NOCLIP_CHARGE_SPEED_CM_S if charge_down else NOCLIP_SPEED_CM_S
            out_velocity_x = direction_x * speed
            out_velocity_y = direction_y * speed
            if direction_x or direction_y:
                desired[0] += out_velocity_x * dt
                desired[1] += out_velocity_y * dt
            self.pm.write_bytes(
                pawn + PAWN_CURRENT_MOVEMENT_VELOCITY_OFFSET,
                struct.pack("<ddd", out_velocity_x, out_velocity_y, 0.0),
                24,
            )
            packed_location = struct.pack("<ddd", *desired)
            self.pm.write_bytes(location_address, packed_location, 24)
            # ComponentToWorld is what the renderer/collision query consumes;
            # mirroring translation here hides the one-frame server correction.
            self.pm.write_bytes(root + SCENE_COMPONENT_WORLD_TRANSLATION_OFFSET, packed_location, 24)
            return True
        except Exception:
            return False

    def noclip_restore(self):
        restore = getattr(self, "_compat_noclip_restore", {})
        for pawn, state in list(restore.items()):
            restore_noclip_state(self, pawn, state)
        restore.clear()

    core.MecchaESP._scan_guobject_array = scan_guobject_array
    core.MecchaESP._verify_globals = verify_globals
    core.MecchaESP._compat_pawn_class_name = pawn_class_name
    core.MecchaESP._compat_is_live_combat_pawn = is_live_combat_pawn
    core.MecchaESP._compat_resolve_combat_pawn = resolve_combat_pawn
    core.MecchaESP._compat_local_survivor = local_survivor
    core.MecchaESP._compat_local_pawn = local_controlled_pawn
    core.MecchaESP.survivor_guard_tick = survivor_guard_tick
    core.MecchaESP.survivor_guard_restore = survivor_guard_restore
    core.MecchaESP.noclip_tick = noclip_tick
    core.MecchaESP.noclip_restore = noclip_restore
    core.MecchaESP.iter_players = iter_players
    core.UObjectArray.iter_objects = iter_objects
    core.OffsetResolver.resolve = resolve
    core._ue584_compat_v2_applied = True
    if ui is not None:
        apply_ui(core, ui)
    return core


def apply_ui(core, ui):
    """Patch overlay culling, focus handling and visible auto-evade controls."""

    if getattr(ui.Overlay, "_ue584_compat_v2_applied", False):
        return
    max_distance = float(
        os.environ.get(
            "MECCHA_PLAYER_ESP_MAX_DISTANCE_CM",
            DEFAULT_PLAYER_ESP_MAX_DISTANCE_CM,
        )
    )
    original_menu_init = ui.Menu.__init__
    original_init = ui.Overlay.__init__
    original_build_snapshot = ui.Overlay._build_snapshot
    original_adapt_rate = ui.Overlay._adapt_rate
    original_poll_keys = ui.Overlay._poll_keys
    original_w2s = ui.w2s

    class WhistlePosition(tuple):
        pass

    def whistle_w2s(world_pos, camera, screen_w, screen_h):
        projected = original_w2s(world_pos, camera, screen_w, screen_h)
        if projected is not None or not isinstance(world_pos, WhistlePosition):
            return projected
        try:
            cam_loc = camera["loc"]
            forward, right, up = ui.rotation_to_axes(camera["rot"])
            delta = tuple(float(world_pos[i]) - float(cam_loc[i]) for i in range(3))
            view_x = sum(delta[i] * forward[i] for i in range(3))
            view_y = sum(delta[i] * right[i] for i in range(3))
            view_z = sum(delta[i] * up[i] for i in range(3))
            depth = max(abs(view_x), 1.0)
            tan_hfov = math.tan(math.radians(float(camera["fov"])) / 2.0)
            aspect = float(screen_w) / max(float(screen_h), 1.0)
            return (
                (1.0 - view_y / (depth * tan_hfov)) * float(screen_w) / 2.0,
                (1.0 + view_z / (depth * tan_hfov / aspect)) * float(screen_h) / 2.0,
            )
        except Exception:
            return None

    def menu_init(self, *args, **kwargs):
        if len(args) >= 1:
            config = args[0]
        else:
            config = kwargs.get("config")
        if config is not None and not hasattr(config, "survivor_guard_enabled"):
            config.survivor_guard_enabled = False
        if config is not None and not hasattr(config, "noclip_enabled"):
            config.noclip_enabled = False
        if config is not None and not hasattr(config, "whistle_tracker_enabled"):
            config.whistle_tracker_enabled = True
        original_menu_init(self, *args, **kwargs)
        def is_player_mod_checkbox(child):
            text = (child.text() or "").strip().casefold()
            compact = "".join(text.split())
            return (
                compact == "playermodenabled"
                or "playermod" in compact
                or "玩家修改" in text
            )

        player_mod_cb = next(
            (child for child in self.findChildren(ui.QCheckBox) if is_player_mod_checkbox(child)),
            None,
        )
        if player_mod_cb is None or player_mod_cb.parentWidget().layout() is None:
            return
        layout = player_mod_cb.parentWidget().layout()
        guard_cb = ui.QCheckBox("Survivor Guard / 自动闪避（F8）")
        guard_cb.setChecked(bool(getattr(self.config, "survivor_guard_enabled", False)))
        guard_cb.setToolTip("猎人进入 10 米范围时，自动按远离方向移动并周期跳跃；不是锁血或无敌。")
        guard_cb.toggled.connect(
            lambda checked: setattr(self.config, "survivor_guard_enabled", bool(checked))
        )
        guard_note = ui.QLabel("猎人靠近 10 米时自动执行 WASD + 跳跃；不会传送。")
        guard_note.setWordWrap(True)
        guard_note.setStyleSheet("color: #9aa4b8; font-size: 10px;")
        layout.addWidget(guard_cb)
        layout.addWidget(guard_note)
        self.cb_survivor_guard = guard_cb
        noclip_cb = ui.QCheckBox("NoClip / 穿墙·防下坠（F7）")
        noclip_cb.setChecked(bool(getattr(self.config, "noclip_enabled", False)))
        noclip_cb.setToolTip("关闭本地角色碰撞，暂停重力并锁定启用瞬间高度；F7 关闭时先恢复碰撞再恢复重力。")
        noclip_cb.toggled.connect(
            lambda checked: setattr(self.config, "noclip_enabled", bool(checked))
        )
        noclip_note = ui.QLabel("开启后保持当前高度穿过障碍物；退出障碍物后再关闭。")
        noclip_note.setWordWrap(True)
        noclip_note.setStyleSheet("color: #9aa4b8; font-size: 10px;")
        layout.addWidget(noclip_cb)
        layout.addWidget(noclip_note)
        self.cb_noclip = noclip_cb
        whistle_cb = ui.QCheckBox("Whistle Tracker / 口哨定位")
        whistle_cb.setChecked(bool(getattr(self.config, "whistle_tracker_enabled", True)))
        whistle_cb.setToolTip("记录最近 8 秒的吹哨位置，并显示距离和经过时间。")
        whistle_cb.toggled.connect(
            lambda checked: setattr(self.config, "whistle_tracker_enabled", bool(checked))
        )
        whistle_note = ui.QLabel("显示：口哨者位置、与你的距离、几秒前吹哨；屏幕后方显示边缘方向标记。")
        whistle_note.setWordWrap(True)
        whistle_note.setStyleSheet("color: #9aa4b8; font-size: 10px;")
        layout.addWidget(whistle_cb)
        layout.addWidget(whistle_note)
        self.cb_whistle_tracker = whistle_cb
        self._ue584_player_controls_injected = True

    def overlay_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        if not hasattr(self.config, "survivor_guard_enabled"):
            self.config.survivor_guard_enabled = False
        if not hasattr(self.config, "noclip_enabled"):
            self.config.noclip_enabled = False
        self._survivor_guard_enabled = bool(self.config.survivor_guard_enabled)
        self._survivor_guard_key_down = False
        self._noclip_enabled = bool(self.config.noclip_enabled)
        self._noclip_key_down = False
        self._whistle_audio_state = {}
        self._whistle_events = {}
        self._guard_held_keys = set()
        self._guard_next_jump = 0.0
        self._guard_space_release_at = 0.0
        app = ui.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(lambda: release_guard_keys(self))
            app.aboutToQuit.connect(self.esp.survivor_guard_restore)
            app.aboutToQuit.connect(self.esp.noclip_restore)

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
                and max_distance > 0.0
                and cam_loc and pos
                and _distance(pos, cam_loc) > max_distance
            ):
                continue
            players.append(pdata)
        if bool(getattr(self.config, "whistle_tracker_enabled", True)):
            now = time.monotonic()
            for pdata in players:
                pawn = int(pdata.get("actor") or 0)
                ps = int(pdata.get("player_state") or pawn)
                active = False
                try:
                    audio = _u64(self.esp.pm, pawn + CHARACTER_WHISTLE_AUDIO_OFFSET)
                    active = bool(
                        audio
                        and _u8(self.esp.pm, audio + WHISTLE_AUDIO_ACTIVE_OFFSET)
                        & WHISTLE_AUDIO_ACTIVE_MASK
                    )
                except Exception:
                    active = False
                previous = bool(self._whistle_audio_state.get(ps, False))
                if active and not previous and pdata.get("pos"):
                    self._whistle_events[ps] = {
                        "time": now,
                        "pos": tuple(pdata["pos"]),
                        "idx": int(pdata.get("idx", 0)),
                    }
                self._whistle_audio_state[ps] = active
            origin = cam_loc
            for key, event in list(self._whistle_events.items()):
                age = now - float(event["time"])
                if age > WHISTLE_EVENT_TTL_S:
                    self._whistle_events.pop(key, None)
                    continue
                pos = event["pos"]
                meters = _distance(pos, origin) / 100.0 if origin else 0.0
                players.append(
                    {
                        "is_local": False,
                        "name": f"口哨 {meters:.1f}m · {age:.1f}秒前",
                        "pos": WhistlePosition(pos),
                        "actor": 0,
                        "player_state": -int(key or 1),
                        "idx": int(event["idx"]),
                        "role": "Whistle",
                        "is_hunter": False,
                        "is_survivor": False,
                        "is_enemy": True,
                        "invincible": False,
                        "visible": True,
                        "bones": {},
                        "health": None,
                        "shield": None,
                    }
                )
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

    def set_key(self, vk, down):
        held = self._guard_held_keys
        if down and vk not in held:
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            held.add(vk)
        elif not down and vk in held:
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
            held.discard(vk)

    def release_guard_keys(self):
        for vk in tuple(getattr(self, "_guard_held_keys", ())):
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        self._guard_held_keys = set()

    def select_evade_key(local_pos, hunter_pos, camera_yaw):
        away_x = float(local_pos[0]) - float(hunter_pos[0])
        away_y = float(local_pos[1]) - float(hunter_pos[1])
        desired = math.degrees(math.atan2(away_y, away_x))
        relative = (desired - float(camera_yaw) + 180.0) % 360.0 - 180.0
        if -45.0 <= relative < 45.0:
            return 0x57  # W
        if 45.0 <= relative < 135.0:
            return 0x44  # D
        if -135.0 <= relative < -45.0:
            return 0x41  # A
        return 0x53  # S

    def sync_menu_checkbox(self, enabled):
        for widget in ui.QApplication.topLevelWidgets():
            checkbox = getattr(widget, "cb_survivor_guard", None)
            if checkbox is not None and checkbox.isChecked() != enabled:
                checkbox.blockSignals(True)
                checkbox.setChecked(enabled)
                checkbox.blockSignals(False)

    def sync_noclip_checkbox(self, enabled):
        for widget in ui.QApplication.topLevelWidgets():
            checkbox = getattr(widget, "cb_noclip", None)
            if checkbox is not None and checkbox.isChecked() != enabled:
                checkbox.blockSignals(True)
                checkbox.setChecked(enabled)
                checkbox.blockSignals(False)

    def auto_evade_tick(self):
        now = time.monotonic()
        if 0x20 in self._guard_held_keys and now >= self._guard_space_release_at:
            set_key(self, 0x20, False)
        if not self._survivor_guard_enabled or not getattr(self, "_game_focused", False):
            release_guard_keys(self)
            return False
        with self._snapshot_lock:
            snap = self._snapshot
        players = list((snap or {}).get("players") or [])
        local = next((p for p in players if p.get("is_local") and p.get("is_survivor")), None)
        hunters = [p for p in players if p.get("is_hunter") and p.get("pos")]
        if local is None:
            pawn, ps = self.esp._compat_local_survivor()
            pos = self.esp.get_actor_root_pos(pawn) if pawn else None
            if pos:
                local = {"pos": pos, "actor": pawn, "player_state": ps}
        if local is None or not local.get("pos") or not hunters:
            release_guard_keys(self)
            return False
        nearest = min(hunters, key=lambda p: _distance(local["pos"], p["pos"]))
        threat_distance = _distance(local["pos"], nearest["pos"])
        if threat_distance > SURVIVOR_GUARD_TRIGGER_CM:
            release_guard_keys(self)
            return False
        camera = (snap or {}).get("cam") or {}
        rotation = camera.get("rot") or (0.0, 0.0, 0.0)
        move_vk = select_evade_key(local["pos"], nearest["pos"], rotation[1])
        for vk in (0x57, 0x41, 0x53, 0x44):
            set_key(self, vk, vk == move_vk)
        if now >= self._guard_next_jump:
            set_key(self, 0x20, True)
            self._guard_space_release_at = now + SURVIVOR_GUARD_JUMP_HOLD_S
            self._guard_next_jump = now + SURVIVOR_GUARD_JUMP_INTERVAL_S
        if now - getattr(self, "_guard_last_notice", 0.0) >= 1.0:
            notify(self, f"自动闪避：猎人距离 {threat_distance / 100.0:.1f} 米")
            self._guard_last_notice = now
        return True

    def poll_keys(self):
        original_poll_keys(self)
        down = bool(
            ctypes.windll.user32.GetAsyncKeyState(SURVIVOR_GUARD_VK) & 0x8000
        )
        previous = getattr(self, "_survivor_guard_key_down", False)
        if down and not previous:
            self.config.survivor_guard_enabled = not bool(
                getattr(self.config, "survivor_guard_enabled", False)
            )
        self._survivor_guard_key_down = down
        noclip_down = bool(
            ctypes.windll.user32.GetAsyncKeyState(NOCLIP_VK) & 0x8000
        )
        noclip_previous = getattr(self, "_noclip_key_down", False)
        if noclip_down and not noclip_previous:
            self.config.noclip_enabled = not bool(
                getattr(self.config, "noclip_enabled", False)
            )
        self._noclip_key_down = noclip_down
        enabled = bool(getattr(self.config, "survivor_guard_enabled", False))
        if enabled != self._survivor_guard_enabled:
            self._survivor_guard_enabled = enabled
            self.esp.survivor_guard_restore()
            if not enabled:
                release_guard_keys(self)
            sync_menu_checkbox(self, enabled)
            notify(self, "Survivor Guard 自动闪避：开启" if enabled else "Survivor Guard：关闭")
        auto_evade_tick(self)
        noclip_enabled = bool(getattr(self.config, "noclip_enabled", False))
        if noclip_enabled != self._noclip_enabled:
            self._noclip_enabled = noclip_enabled
            if not noclip_enabled:
                self.esp.noclip_restore()
            sync_noclip_checkbox(self, noclip_enabled)
            notify(self, "NoClip 穿墙：开启" if noclip_enabled else "NoClip 穿墙：关闭")
        if self._noclip_enabled:
            self.esp.noclip_tick()

    ui.Menu.__init__ = menu_init
    ui.Overlay.__init__ = overlay_init
    ui.Overlay._build_snapshot = build_snapshot
    ui.Overlay._adapt_rate = adapt_rate
    ui.Overlay._poll_keys = poll_keys
    ui.w2s = whistle_w2s
    ui.Overlay._ue584_compat_v2_applied = True
