# Technical notes

## Verified globals

| Item | Value |
|---|---:|
| Engine build | Unreal Engine 5.8.4 |
| `GUObjectArray` RVA | `0xB0058C0` |
| `FNamePool` RVA in tested build | `0xAF63B80` |
| `FUObjectItem` size | `0x18` |
| `FUObjectItem::Object` | `+0x8` |
| Chunk capacity | `65536` |

The object-array global was recovered from RIP-relative references in
`UObjectBaseInit` and the object-allocation path. Runtime validation observed
69,972 elements, two chunks, valid module vtables, and real class names.

## Tested runtime chain

The compatibility layer successfully resolves `Class`, `Engine`, `GameEngine`,
`World`, `LocalPlayer`, and `PlayerController`, followed by all offsets required
by the original runtime. `UWorld`, camera data, and actor enumeration were read
from the live Steam-launched process.

## Version boundary

`GUOBJECTS_RVA` is tied to the tested game executable. A future game update can
move the global or change the item layout; in that case the compatibility layer
will fail validation rather than accepting an unverified pointer.
