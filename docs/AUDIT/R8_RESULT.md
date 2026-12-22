# R8 / rig gate 11 result (2026-12-22): the classic gain held at a second placement; the ML pattern repeated but stays unproven

Design: docs/AUDIT/R8_PREREG.md (Amendments 1-2, both committed before the data they govern). Frozen gate-10 arms (A shipped, S retuned classic, L MLP), gate-10 paths and seeds verbatim, Chu moved the screen once (unmeasured). Analysis: results/AUDIT/rig_g11_analysis.txt. 84 trials = 4 blocks x 3 arms x 7 paths, 0 LIMP, no guard give-ups in the run, peak |pan| < 20 deg in every trial (watcher every 9 min; block-1 check passed).

## Placement estimate (from the rig, never fed to the controller)
Two still-dot runs at assumed 250 mm, 6 bearings each: D = 339 mm (SE 21) and 343 mm (SE 22), z = 0.12 (consistent); pooled D = 341 mm (SE 14, 4.2 %), i.e. about 9 cm farther than gate 10's 250 mm. Intercepts -1.13 and -0.03 deg (per-boot IMU zero + any sideways offset, not separable). Base tilt from the IMU at rest 2.69 and 2.67 deg vs the M10 baseline 2.43 deg (stable, +0.25 deg). Carrying the distance uncertainty into target angles: the screen angle of a given offset scales 1/D, so +-4.2 % in D is +-4.2 % in every target angle (15 deg amplitude -> +-0.6 deg); this does not affect the arm-vs-arm comparison, where all arms see the same paths. Tilt is one sensor read, not a full tilt-vs-pan check.
Dot: same physical size (30 mm) and level 0.5 as gate 10, so it was smaller to the camera; detection sweep at the new spot 100 % valid at -10/0/+6/+10 deg.

## Registered results
| Test | n | result | verdict |
|---|---|---|---|
| PRIMARY H0': S < A, 6 moving paths (tri20 dropped) | 24 pairs | median -0.189, mean -0.186 [-0.265, -0.104], p = 0.0001 | HELD (p < 0.05, CI < 0, mean <= -0.08) |
| H3 still4, S - A | 4 | median -0.084, CI [-0.710, +0.076] | passes (upper <= +0.10); gate 10 had failed this |
| H3 still4, L - A | 4 | median -0.219, CI [-0.855, +0.182] | FAILS by letter (upper +0.182 > +0.10; n = 4, wide) |
| Secondary L - S, random paths (rand3, rand4) | 8 | mean -0.122 [-0.215, -0.012], p(L<S) = 0.055 | L better, as predicted; just misses 0.05 (descriptive) |
| Secondary L - S, sine30 | 4 | mean +0.214 [+0.111, +0.302], all 4 pairs positive | L worse, as predicted |
| Secondary L - S, OOF (sine07, hm1, hm2) | 12 | mean -0.036 [-0.093, +0.027] | about a tie (gate 10: L worse by +0.157) |
| L vs S command activity / jerk, all moving | 24 | -31.5 % [-31.8, -23.7] / -6.4 % [-9.3, +0.7] | calmer command; jerk no worse |

Median RMS A / S / L by path (gate-10 rig median in brackets): still4 0.46/0.40/0.26 [0.59/0.51/0.30]; sine30 1.29/1.00/1.23 [1.32/1.21/1.65]; rand3 1.31/1.23/1.20 [1.43/1.29/1.03]; rand4 1.57/1.40/1.21 [1.54/1.35/1.14]; sine07 1.12/0.82/0.94 [1.48/0.76/1.33]; hm1 1.27/0.86/0.81 [1.18/0.86/0.86]; hm2 0.74/0.84/0.72 [0.92/0.69/0.72]. Shipped A stayed within the gate-10 bands on the in-family paths (no placement penalty visible).

## Claims
* The retuned classic filter (S, calibration 1.26) beats the shipped PRED at a second placement, replicating gate 10's result a third time (gate 9, gate 10, gate 11), now with the still-dot veto also passing. Strongest supported claim of the whole line of work. One new placement: "held at a second placement", not "generalizes across placements".
* ML: the gate-10 pattern repeated (L better than S on the random paths by about 0.12-0.14 deg, worse on sine30 by about 0.2 deg; command activity about 30 % calmer), with L about tied on the OOF paths here. The ML claim stays NOT supported: the random-path advantage does not reach p < 0.05 at n = 8, L fails the still-dot veto by letter, and the sine30 loss repeated.

## Deviations and limitations (all disclosed)
* tri20 dropped for all arms by the pre-registered fallback (pre-flight: shipped arm p95 peak pan 20.2 at worst-case scale; passed at 1.10 in an earlier pre-flight and failed at 1.092 on a 40-draw rerun, i.e. marginal), so 6 moving paths / 24 pairs, not 7 / 28; not comparable to gate 10 on that path.
* The first geometry replicate failed (dot lost, 11 % / 20 % valid at -12 deg); a covered dot window is the likely cause (Chu was on the Mac), the rerun with the screen clear passed 100 %; unproven. The failed attempt's two invalid files were deleted by the rerun (the run script clears the directory) but remain in git history (commit before 4f0dd6a).
* Two displays; distance estimate relies on pan = bearing after settling (deadband/backlash ~0.4 deg); sideways offset not separable from the IMU zero; tilt one read.
* n = 4 blocks; per-path comparisons n = 4 are descriptive only (min one-sided exact p = 0.0625).
* Run unattended (Chu away) with the Mac held awake (caffeinate), brightness untouched.
Rig parked servo-off (build_m9_off).
