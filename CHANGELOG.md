# Changelog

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
