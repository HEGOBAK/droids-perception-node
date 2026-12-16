# Printed rig

[Path](../README.md) · Built in [M6 Part A](../Learning/M6.md)

The rig exists for one reason: the same geometry every session, so your RL data means something. Five PLA parts, no supports, about 3.5 h and 112 g in total. The base ends just in front of the pan axis, so your laptop's keyboard deck slides under the turntable and the screen can be close (D about 240 mm).

![rig](previews/01_hero_iso.png)

## Files

STL layout: one folder or file per print round, numbered in print order. `v1`–`v5` are what was actually printed and are never rebuilt. `v6_next_print/` is the current design, not yet printed. `_unprinted/` keeps superseded designs that were never printed.

| Path | What |
|---|---|
| `stl/v1_fit_test.stl` | fit test 1: servo pocket, horn recess, ESP32 holder, IMU pocket |
| `stl/v2_fit_test.stl` | fit test 2 |
| `stl/v3_fit3/` | fit test 3: servo, horn, ESP32 holder, IMU pocket, all four |
| `stl/v4_fit4/` | fit test 4: horn + IMU + ESP32 on one plate |
| `stl/v5_a2/` | A2 plates: `A2_plate1_base_bracket`, `A2_plate2_turntable_mast`, plus the single parts (base, turntable, cable mast, SR04 bracket) |
| `stl/v6_next_print/v6_fit_hub_imu_clamps.stl` | **print this first**: hub-hole coupon (24 mm round underside pocket for the servo's idler boss), IMU pocket block with both screw pilots, 2 clamps |
| `stl/v6_next_print/v6_plate_turntable_imu_clamp.stl` | full print: turntable + 2 IMU clamps on one plate |
| `stl/v6_next_print/v6_turntable.stl` | the turntable alone |
| `stl/_unprinted/` | `a3/`, `a4/` (superseded IMU clamp designs) and `root_pre_a2/` (old single files) |
| `droids_rig.scad` | the source (OpenSCAD). Parameters at the top, `fit` = 0.3 mm |
| `droids_rig_v1.scad`, `droids_rig_v5_a2.scad` | the source as it was before fit test 2 and before the A3 edits |
| `make.sh` | rebuilds the v6 set from the .scad (`./make.sh all` adds base, cable mast, SR04 bracket); never touches v1–v5 |
| `checks/rig_check.py` | 3D collision check, −60° to +60° (python3 + trimesh + manifold3d + openscad) |
| `checks/stl_check.py` | printability: watertight, flat on the bed, no overhangs, no bridges |
| `previews/` | pictures of the assembly and each part (made before v6) |

Base, cable mast and SR04 bracket for the current rig are the ones in `stl/v5_a2/`.

## Print settings (Bambu Studio)

Preset `0.20mm Standard @BBL A1M`, Generic PLA, **support off**, no brim. Every file is already in print orientation: don't rotate it.

| File | Walls | Infill | Time* | PLA* |
|---|---|---|---|---|
| v1/v2 fit test | 2 | 15 % | 35 min | 15 g |
| v5 base | 2 | 15 % | 1 h 23 | 51 g |
| v6 turntable (+ clamps) | 3 | 20 % | 42 min | 21 g |
| v5 cable mast | 3 | 20 % | 27 min | 19 g |
| v5 sr04 bracket | 2 | 15 % | 23 min | 6 g |

\*Estimated with PrusaSlicer and A1 mini-like settings for the first design round; v6 plate not re-estimated. Bambu Studio's own number wins.

## Key numbers

| | |
|---|---|
| Camera centre above the desk | 50.2 mm |
| Lens vs pan axis | centred, lens front ~1 mm ahead of the axis |
| Turntable | 80 mm, underside at 28.1 mm, top at 35.2 mm |
| Cable drop point | 85 mm above the ESP32's top, on the axis |
| Laptop | a keyboard deck up to 15 mm tall slides under the turntable; the base front edge is 12 mm in front of the axis |
| Minimum D (axis to screen) | about 240 mm for a 13" MacBook, about 245 mm for a 14" |
| Bearing a 30 mm dot reaches | ±28° (13.3" screen), ±29° (14"). The screen width limits it |
| ESP32 clearance in its holder | 0.6 mm per side (0.5 tighter, 0.63 looser) |
| IMU | chip-down, pins up: pan = gyro z, sign flips vs M5 |

## Checked before you print

- v6 hub: sweep of the turning turntable against the fixed servo (with its idler boss modelled), −60° to +60° in 15° steps: the old 16 mm hole overlaps the boss by 28.9 mm³ at every angle, the 24 mm round pocket by 0 mm³. Boss measured on the real servo: 5 mm wide, far edge about 9 mm from the shaft, about 4.2 mm tall; the pocket reaches 12 mm out and 3.9 mm up. Run it with `PART="chk_sweep" ANGLE=<deg>` (delete the output file before each render).
- The older checks below were run on the v5 design (before the v6 hub pocket and clamps): one watertight body per STL, flat on the bed, no steep overhangs, no bridges; `checks/rig_check.py` sweep with stand-ins for everything, smallest gap 1.7 mm. `checks/rig_check.py` was not re-run for v6.

## Not checked

- The horn sits in a cross-shaped recess in the turntable's top face. It must be a snug press fit with no rocking; if it is loose, reprint with a smaller `hfit` (horn recess clearance per side, default 0.4 mm). Nothing is glued: the horn screw holds it on the shaft.
- A few ESP32 sizes come from your photo, not a ruler: first pin ~6 mm above the bottom edge, the USB-C positions, how far the camera sticks out. The fit test catches these.
- If something on the back of the board hits the spine, file the spine down or rebuild with more clearance: `FIT=0.4 ./make.sh`.
- One rubber band may not hold the board firmly once the cable twists. If it lifts or rocks, add a second rubber band over the board and the same posts.
- The screw heads clamp the servo tabs only if the tabs are the full 12 mm wide. If not, hold the servo with two kit screws through the tabs on a diagonal.
- The IMU is held by the two v6 clamps, each on a kit screw into its pilot hole. Nothing is glued or taped.
- The base is held to the desk by C-clamps or a weight on the ears.
- The scale and pointer are at the rear: look from behind, straight down (the scale is 32 mm below the pointer). When the camera turns L (+), the pointer moves to the right. It's only a sanity check; the IMU is the real measurement.
