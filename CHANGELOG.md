# Changelog

## v1.3.2-ue5.8.4 - 2026-12-19

- NoClip now locks the activation height instead of falling through the floor.
- Disabling NoClip always restores collision on the currently controlled Pawn, including after Pawn replacement.
- Player-menu checkbox remains the primary control; F7 is optional.

## v1.3.1-ue5.8.4 - 2026-12-19

- Fixed Player-tab control injection when the built-in UI is translated to Chinese (`玩家修改开启`).
- Restored visible `NoClip / 穿墙隐藏（F7）` and `Survivor Guard / 自动闪避（F8）` controls.

## v1.3.0-ue5.8.4 - 2026-12-19

- Added visible `NoClip / 穿墙隐藏（F7）` control to the Player tab.
- Toggles the verified `Actor.bActorEnableCollision` bit at `+0x5D`.
- Restores the original collision byte when disabled or when the tool exits.

## v1.2.0-ue5.8.4 - 2026-12-19

- Added a visible `Survivor Guard / 自动闪避（F8）` checkbox to the Player tab.
- Replaced ineffective client-only health locking with server-visible movement input.
- Automatically moves away and jumps when a hunter is within 10 metres.
- Removed the Windows notification beep and synchronized F8 with the menu checkbox.

## v1.1.0-ue5.8.4 - 2026-12-19

- Filtered spectator pawns, dead characters, stale Pawn/PlayerState pairs and zero-health actors.
- Added a 75 metre player ESP limit to stop distant late joiners covering the view.
- Hide the Overlay whenever the game is not the foreground application.
- Added an F8 Survivor Guard toggle with no teleportation.
- Added a complete Windows x64 portable release builder.

## v1.0.0-ue5.8.4 - 2026-12-19

- Added Unreal Engine 5.8.4 object-array compatibility.
- Added new `FUObjectItem` object-pointer offset.
- Added `LocalPlayer` property resolution fallback.
- Added portable Windows x64 launcher.
- Disabled the stale built-in update check for the pinned runtime.
- Added reproducible Windows release builder and validation workflow.
