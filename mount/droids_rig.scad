// =====================================================================================================
// Droids rig (2026-12-04): minimal printed pan rig for the M5 setup, nothing to buy.
//
//   base         plate on the table: upright SG90 in a drop-in pocket, breadboard bay, 0-degree arrow +
//                pan scale (+-60, every 15), socket for the cable mast, clamp ears, 4 holes
//   turntable    80 mm disc on the SG90 cross horn (recess OPENS UPWARD, no bridges), ESP32 holder
//                (USB up, camera +y), IMU pocket (GY-521 chip-down), 2 pegs for the phase-2 SR04 bracket
//   cable_mast   L-shaped post + arm, prints flat, plugs into the base; the USB-C cable rides in a
//                V-groove on the arm and drops straight down onto the pan axis
//   sr04_bracket phase 2: holds an HC-SR04P on its side, right of the camera, facing +y
//   fit_test     small sample: servo pocket, horn recess, ESP32 holder, IMU pocket
//
// Units mm. WORLD FRAME: table top z = 0, pan axis = z axis (the SG90 shaft), +y = camera direction
// ("front", toward the laptop screen), +x = to your right when you stand BEHIND the rig looking at the screen.
// Positive pan = counter-clockwise seen from above = toward -x = "L" (same as servo_set_angle_deg).
//
// Every part is modelled in the world frame; the PART switch at the bottom moves it to its print position
// (flat on z = 0). STLs are made by ../make.sh, collision checks by checks/rig_check.py.
// =====================================================================================================

PART  = "assembly";   // see the PART list at the end of the file
ANGLE = 0;            // assembly / chk_*: pan angle in degrees (+ = CCW from above)
PHASE2 = true;        // assembly previews: show the HC-SR04P + bracket
LAPTOP = false;       // assembly previews: show a 13-14" laptop pushed against the front edge
PLUG  = "A";          // which USB-C port the cable is in for the stand-in: "A" (world +x one) or "B"
MARK  = [-999, 0, 0]; // previews only: magenta marker sphere used to place the PNG labels
fit   = 0.3;          // FIT-CRITICAL CLEARANCE per side (servo pocket, horn recess). Variants: 0.2 tighter, 0.4 looser
sfit  = 0.5;          // servo pocket clearance per side (fit test 1: 0.3 was too tight; elephant foot + 0.1-0.2 hole shrink)
hfit  = 0.4;          // horn recess clearance per side
HORN_FAN = false;     // false: plain cross recess (drives by shape, nothing to string). true: old +-10 deg fan, glue-locked
esp_clr = fit + 0.3;  // ESP32 holder clearance per side (0.6 nominal, always >= 0.5)
imu_clr = fit + 0.1;  // IMU pocket clearance per side (y, across the board)
imu_clr_x = 0.2;      // along the 21 mm axis (fit test 3: 0.4 jiggled)
$fn = 48;

// ---------------- measured parts (Chu's photos/ruler; SG90 + horn numbers reused from v5) ----------------
// SG90. Servo frame "s": s = 0 at the tab UNDERSIDE, s grows upward (servo upright).
servo_len = 22.5; servo_wid = 12.0; servo_tab_span = 32.5; servo_below_tab = 15.9; servo_shaft_end = 5.9;
servo_hole_span = 27.5; tab_t = 2.5;
servo_above_tab = 7.0;   // body top (photo: 7.0..7.3)
boss_top = 10.8; boss_d = 12.6;                  // round gear boss around the shaft
idler_d = 6.0; idler_c = [-7.2, -2.0]; idler_h = 4.2;   // small idler-gear boss beside the output boss (fixed to the servo). Chu: ~4.1-4.2 tall; photo: ~7 mm toward the body, far edge ~9.7 mm from the shaft. Conservative here: far edge 10.5.
horn_top = 15.5;                                 // tab underside -> horn top face
horn_long = 36.0; horn_short = 26.0; horn_arm_w = 6.0; horn_arm_t = 1.8; horn_hub_d = 7.0;
// fit test 3: v2 widths (6.0, short 26) fit; only the long arm needed 36 (real horn 36 x 20, hub 7)
// The SG90 body runs along x; the shaft (= pan axis) is 5.9 mm from the +x end.
// The cable leaves one end face, low (Chu's photo: the shaft end). BOTH end walls get a full-height wire slot, so
// the same pocket takes the servo whichever end its cable exits; the shaft always goes at the +x end (on the axis).
sx0 = -(servo_len - servo_shaft_end);            // -16.6 far end of the body
sx1 = servo_shaft_end;                           //   5.9 shaft end (cable end)
body_c = (sx0 + sx1)/2;                          //  -5.35 body centre

// Freenove ESP32-S3 WROOM CAM: 56.5 x 28.2 x 1.6, module 18 x 25.5 x 3.2 flush with the bottom (module) end,
// camera centre 15 mm above that end, header rows 25.4 apart (x = +-12.7), header plastic 2.5 on the back,
// pin tips 8.5 behind the board. First pin ~6 mm above the bottom end (photo says ~7; 6 is the safe side).
esp_len = 56.5; esp_w = 28.2; esp_t = 1.6; mod_w = 18.0; mod_h = 25.5; mod_t = 3.2;
cam_up = 15.0; cam_box = 8.5; cam_proud = 5.5;   // camera block 8.5 x 8.5, lens front 5.5 in front of the module
pin0 = 6.0; pin_n = 20; pitch = 2.54; row_x = 12.7; hdr_t = 2.5; tip_back = 8.5;
jmp_len = 14.0;                                  // female Dupont housing length
usbA_x = 4.3; usbB_x = -3.4;                     // USB-C port centres (world x), from the photo
plug = [12.4, 6.6, 30];                          // USB-C plug incl. strain relief

// GY-521 / HW-123 IMU: 21 x 15.6 x 1.6, 8-pin row along a long edge
imu = [21.0, 15.6, 1.6]; imu_parts_h = 2.0; imu_stub = 2.0;
// HC-SR04P (phase 2): 45 x 20.5 x 1.6, transducers d16 protruding 12, 4 pins (9 mm) at the middle of a long edge
sr = [45.0, 20.5, 1.6]; sr_can_d = 16; sr_can_l = 12; sr_can_dx = 13.25;
bb = [83, 55, 9.5];                              // half breadboard

// ---------------- heights (world z) ----------------
plate_t = 3.0;                                   // base plate
z_tab   = plate_t + servo_below_tab + 0.4;       // 19.3  tab underside = tower top (body hangs 0.4 above the floor)
function sz(s) = z_tab + s;
tt_bot  = sz(servo_above_tab + 1.8);             // 28.1  turntable underside, 1.8 above the servo body top
horn_z  = sz(horn_top);                          // 34.8  horn top face
rec_floor = horn_z - horn_arm_t;                 // 33.0  horn arms rest here (recess floor)
tt_top  = horn_z + 0.4;                          // 35.2  turntable top (recess 2.2 deep)
tt_r    = 40;                                    // turntable radius (80 mm disc)
hub_hole_d = 16;                                 // clears the servo boss (d ~12.6) and the horn hub

// ESP32 placement: board stands on the turntable top, camera faces +y.
// Module front face at y = ym; it must stay behind the horn's x-arm recess (|y| <= 3 + fit).
ym = -4.4; yf = ym - mod_t; yb = yf - esp_t;     // -4.4 / -7.6 / -9.2
esp_lift = 7.0;                                  // PCB bottom edge sits on two shelves this high; the module antenna end (6 mm) hangs below it, clear of the turntable and the horn arm recess
slab = [18.0, 6.0, 1.0];                         // antenna end of the module past the PCB bottom edge: width, overhang, thickness (Chu, fit test 1)
sd   = [15.0, 15.0, 2.0]; sd_z0 = 8.0;           // microSD socket on the back: width, height, thickness; sd_z0 = ASSUMED height of its bottom above the PCB bottom edge
esp_z0 = tt_top + esp_lift;                      // board bottom end
esp_top = esp_z0 + esp_len;                      // 91.7
cam_z = esp_z0 + cam_up;                         // 50.2 above the table
lens_y = ym + cam_proud;                         // +1.1 lens front, in front of the axis
mast_above = 78;                                 // cable leaves the mast this far above the ESP32 top

// IMU pocket centre (behind the board, between the header rows)
imu_c = [0, -28.0];
// mast post position on the base (back-left, outside everything that turns)
mast_p = [-63, 0];   mast_T = 10; mast_w = 12;
// SR04P (phase 2) board position: on its side, right of the camera, facing +y
sr_x0 = 28; sr_yf = -12.0;                       // board x from sr_x0, front face at y = sr_yf
// band posts for the ESP32 rubber band
band_x = 20.5; band_y = -6.5;                    // band line 2.1 mm behind the module face = preload

echo(str("RIG z_tab ", z_tab, " tt_bot ", tt_bot, " tt_top ", tt_top, " horn_z ", horn_z, " cam_z ", cam_z,
         " esp_top ", esp_top, " lens_y ", lens_y, " mast arm top ", esp_top + mast_above));

// ===================================================== helpers =====================================================
module rbox(s, r=2){ hull() for(i=[r, s[0]-r], j=[r, s[1]-r]) translate([i, j, 0]) cylinder(r=r, h=s[2]); }
module txt(s, size=4, h=0.6){ linear_extrude(h) text(s, size=size, halign="center", valign="center", font="Liberation Sans:style=Bold"); }
module box(x0, x1, y0, y1, z0, z1){ translate([x0, y0, z0]) cube([x1 - x0, y1 - y0, z1 - z0]); }

// ===================================================== horn =====================================================
// SG90 cross horn: LONG arm along y (front/back), short arm along x. Grown by c per side, d tall, bottom at z = 0.
horn_slack = 10;   // the recess lets the turntable turn +-10 deg on the horn before the glue goes in
module horn_half_arm(len, d, c){ hull(){ translate([len/2 - horn_arm_w*0.37, 0, 0]) cylinder(d=horn_arm_w*0.75 + 2*c, h=d); cylinder(d=horn_arm_w + 2*c, h=d); } }
module horn_cross(d, c=0){ for(a=[0, 180]) rotate(a) horn_half_arm(horn_short, d, c); for(a=[90, 270]) rotate(a) horn_half_arm(horn_long, d, c); }
// FAN recess: every half-arm swept +-horn_slack. With the nearest spline position (20T: 18 deg steps -> worst
// +-9 deg; 21T/25T: <= +-2 deg) this lets the pointer be set to EXACTLY 0 and then glued, at any servo zero.
// (A fully round recess would put the whole ESP32 holder inside the horn's swept circle; see NOTES.md.)
module horn_fan(d, c=0){
  for(a=[0, 180]) for(k=[-2:1]) hull() for(t=[k, k + 1]) rotate(a + t*horn_slack/2) horn_half_arm(horn_short, d, c);
  for(a=[90, 270]) for(k=[-2:1]) hull() for(t=[k, k + 1]) rotate(a + t*horn_slack/2) horn_half_arm(horn_long, d, c);
}

module horn_recess(d, c){ if(HORN_FAN) horn_fan(d, c); else horn_cross(d, c); }

// ===================================================== BASE =====================================================
tower = [sx0 - 6.6, sx1 + 6.5, -10.0, 10.0];     // x0 x1 y0 y1: covers both tabs (tab tips at -21.6 / +10.9); >= 2 mm wall at every pilot
// Both tab holes sit over the wire slots, so the screws go BESIDE the tabs: 4 pilots (one at each corner), each
// screw head (d~4) clamps a tab edge by ~1 mm. Use 2 diagonal ones (either pair); 4 if you have 4 screws.
pil_xs = [sx0 - 3.5, sx1 + 3.5];                 // -20.1 / 9.4 : between the body end and the tab tip
pils = [for(x=pil_xs) for(y=[-7.0, 7.0]) [x, y]];
pk_floor = plate_t - 1.6;                         // fit test 2: ears sat 1.0 mm high, so the pocket floor goes 1.6 lower
module servo_pocket(){
  box(sx0 - sfit, sx1 + sfit, -servo_wid/2 - sfit, servo_wid/2 + sfit, pk_floor, 60);
  box(sx0 - sfit - 0.3, sx1 + sfit + 0.3, -servo_wid/2 - sfit - 0.3, servo_wid/2 + sfit + 0.3, pk_floor, pk_floor + 0.6);   // first-layer flare relief
  box(sx1 - 1, tower[1] + 1, -2.6, 2.6, pk_floor, 60);                       // wire slot, shaft end, open full height
  box(tower[0] - 1, sx0 + 1, -2.6, 2.6, pk_floor, 60);                       // wire slot, far end, open full height
  translate([0, 0, z_tab - 0.6]) box(sx0 - sfit - 1.0, sx1 + sfit, -servo_wid/2 - sfit - 1.0, servo_wid/2 + sfit + 1.0, 0, 1);  // lead-in
  for(p=pils) translate([p[0], p[1], z_tab - 10]) cylinder(d=1.6, h=11, $fn=16);
}
module servo_tower(){ translate([tower[0], tower[2], 0]) rbox([tower[1] - tower[0], tower[3] - tower[2], z_tab], 2); }

// The plate stops at y = base_front (just in front of the servo tower) so a laptop's keyboard deck (<= 15 mm tall)
// can slide in under the turntable (underside at z = 28.1). Scale, pointer and breadboard are all at the REAR.
base_front = 12;
bay_in = [bb[0] + 1.0, bb[1] + 1.0]; bay_wall = 2; bay_h = 2.5;
bay_c = [0, -61.5 - bay_wall - bay_in[1]/2];      // bay starts behind the scale labels
base_back = bay_c[1] - bay_in[1]/2 - bay_wall - 3;
ear_y = bay_c[1] - 8; ear_w = 26;
module base_outline(){
  intersection(){
    hull(){
      circle(r=60, $fn=120);
      translate([-48, base_back]) square([96, 40]);
      translate(mast_p) circle(r=13);
    }
    translate([-200, -300]) square([400, 300 + base_front]);
  }
  for(s=[-1,1]) translate([s > 0 ? 40 : -68, ear_y - ear_w/2]) square([28, ear_w]);              // rear clamp ears
  translate([40, -14 - ear_w/2 + 6]) square([30, ear_w - 6]);                                       // right clamp ear (mast is on the left)
}
hole_pts = [[66 - 9, ear_y], [-66 + 9, ear_y], [62, -14 + 3]];
mast_ang = atan2(-mast_p[1], -mast_p[0]);        // the arm points from the post to the axis
mast_L = norm(mast_p) - 5.5;                     // post centre -> nose centre (cable centre lands on the axis)
module mast_footprint(c){ translate(mast_p) rotate(mast_ang) translate([-(mast_w/2 + c), -(mast_T/2 + c)]) square([mast_w + 2*c, mast_T + 2*c]); }

// REAR scale: the pointer sits at the back of the turntable (azimuth 270). Pan +a (camera turns L, CCW) moves it
// to azimuth 270 + a, i.e. to the RIGHT as seen from behind; labels read from behind the rig.
module scale_marks(){   // raised 0.6 on the plate: ticks every 5 deg, long ticks + labels every 15, 0 arrow
  for(a=[-60:5:60]) rotate(270 + a) {
    maj = (a % 15 == 0);
    translate([44, -(maj ? 0.6 : 0.4)]) square([maj ? 8 : 4.5, maj ? 1.2 : 0.8]);
  }
  for(a=[-60:15:60]) if (a != 0) translate([56.5*cos(270 + a), 56.5*sin(270 + a)])
    text(str(a > 0 ? "+" : "", a), size=3.6, halign="center", valign="center", font="Liberation Sans:style=Bold");
  translate([0, -52.5]) polygon([[-3.2, -5.5], [3.2, -5.5], [0, 0]]);       // 0 arrow, points at the 0 tick
  translate([51*cos(339), 51*sin(339)]) text("cam L", size=3.2, halign="center", valign="center", font="Liberation Sans:style=Bold");
  translate([51*cos(201), 51*sin(201)]) text("cam R", size=3.2, halign="center", valign="center", font="Liberation Sans:style=Bold");
}

module base(){
  difference(){
    union(){
      linear_extrude(plate_t) base_outline();
      servo_tower();
      translate([bay_c[0] - bay_in[0]/2 - bay_wall, bay_c[1] - bay_in[1]/2 - bay_wall, 0])
        difference(){ cube([bay_in[0] + 2*bay_wall, bay_in[1] + 2*bay_wall, plate_t + bay_h]);
                      translate([bay_wall, bay_wall, plate_t]) cube([bay_in[0], bay_in[1], 10]);
                      translate([bay_wall + bay_in[0]/2 - 15, -1, plate_t]) cube([30, bay_in[1] + 10, 10]); }   // wire gaps front/back
      linear_extrude(plate_t + 20) offset(r=2) offset(delta=1) mast_footprint(fit/2 + 2);           // socket boss
      translate([0, 0, plate_t - 0.01]) linear_extrude(0.61) scale_marks();
      translate([0, base_back + 1.6, plate_t - 0.01]) linear_extrude(0.61)
        text("DROIDS  rear", size=3.2, halign="center", valign="bottom", font="Liberation Sans:style=Bold");
    }
    servo_pocket();
    translate([0, 0, plate_t]) linear_extrude(30) mast_footprint(0.25);                            // mast socket, 20 deep (was fit/2 = 0.15 per side: untested, tighter than the 0.2 that fit the IMU snugly)
    for(p=hole_pts) translate([p[0], p[1], -1]) cylinder(d=4.2, h=plate_t + 2);
  }
}

// ===================================================== TURNTABLE =====================================================
// ESP32 holder features, turntable-top frame (z = 0 at the turntable top), world x/y.
// The board stands on the turntable top; it leans on a split back spine and is located by 2 toes (front of the
// PCB, beside the module, below the first pins) and 2 side stops. A rubber band from post to post presses the
// module face back against the spine (the band crosses the module below the camera).
spine_x = [8.6, 11.0];   // |x| of the split spine: outside the SD socket (half width 7.5 + 1.1), inside the header plastic (starts at 11.4)
spine_gap = 0.4;   // board back face to spine face (fit test 3: the 1.7 mm lean-back design tipped forward onto the toes)
// Front posts: stand in the free strip between the module castellations (|x| <= ~10.1) and the header solder joints
// (|x| >= ~11.9), 12 mm tall, 0.25 mm in front of the PCB face. With the spine behind, the board is held to about +-1 deg.
post_x = [10.4, 11.5]; post_gap = 0.25; post_h = 12; post_d = 3.0;   // strip measured from photo: module pad edge |x|=9.7, header ring inner edge |x|=12.2 -> centre 10.95
module esp_holder(){
  c = esp_clr;
  for(s=[-1,1]) {
    // split spine behind the board
    hull(){
      box(s > 0 ? spine_x[0] : -spine_x[1], s > 0 ? spine_x[1] : -spine_x[0], yb - spine_gap - 4, yb - spine_gap, 0, 24 + esp_lift);
      box(s > 0 ? spine_x[0] : -spine_x[1], s > 0 ? spine_x[1] : -spine_x[0], yb - spine_gap - 4, yb - spine_gap - 2, 0, 26 + esp_lift);
    }
    // L-shaped corner stops: side stop + a lip in front of the PCB corner (below the first solder joint).
    // 5 tall so the rubber band passes over them.
    box(s > 0 ? esp_w/2 + c : -esp_w/2 - c - 2.2, s > 0 ? esp_w/2 + c + 2.2 : -esp_w/2 - c, yb - 1.2, yf + c + 1.6, 0, 5 + esp_lift);
    box(s > 0 ? esp_w/2 - 1.0 : -esp_w/2 - c - 2.2, s > 0 ? esp_w/2 + c + 2.2 : -esp_w/2 + 1.0, yf + c, yf + c + 1.6, 0, 3.5 + esp_lift);
    // front post (rear-top edge chamfered as a lead-in)
    hull(){
      box(s > 0 ? post_x[0] : -post_x[1], s > 0 ? post_x[1] : -post_x[0], yf + post_gap, yf + post_gap + post_d, 0, esp_lift + post_h - 1.2);
      box(s > 0 ? post_x[0] : -post_x[1], s > 0 ? post_x[1] : -post_x[0], yf + post_gap + 1.2, yf + post_gap + post_d, 0, esp_lift + post_h);
    }
    // shelf under the PCB bottom edge, outside the antenna slot
    box(s > 0 ? slab[0]/2 + 0.9 : -esp_w/2, s > 0 ? esp_w/2 : -slab[0]/2 - 0.9, yb - 1.0, yf + c, 0, esp_lift);
    // rubber-band post with a 40-degree cap (prints without support)
    translate([s*band_x, band_y, 0]) { cylinder(d=5, h=7 + esp_lift); translate([0,0,7 + esp_lift]) cylinder(d1=5, d2=8, h=1.8); translate([0,0,8.8 + esp_lift]) cylinder(d=8, h=1); }
  }
}
module imu_pocket_cut(){   // turntable-top frame. Board flush with the top, chip side DOWN, pins UP; pin row at the back (-y)
  c = imu_clr;
  translate([imu_c[0] - imu[0]/2 - imu_clr_x, imu_c[1] - imu[1]/2 - c, -imu[2]]) cube([imu[0] + 2*imu_clr_x, imu[1] + 2*c, 5]);
  // relief for the chip, parts and the header's solder stubs: rims 1.2 on the front and sides, open under the pin row
  // fit test 1: the relief under the pin row spanned the whole back edge, so the board tipped into it.
  // Now: a narrow slot for the solder stubs, a solid support bar (4.6 - 2.8 mm from the back edge), then the chip relief.
  translate([imu_c[0] - 10.0, imu_c[1] - imu[1]/2 - c, -imu[2] - 2.6]) cube([20.0, 2.8 + c, 3]);                      // stub slot under the pin row
  translate([imu_c[0] - imu[0]/2 + 1.2, imu_c[1] - imu[1]/2 + 4.6, -imu[2] - 2.6]) cube([imu[0] - 2.4, imu[1] - 1.2 - 4.6, 3]);   // chip relief
  // fit test 2: a component at the VCC end (+x, photo) held that end up. Open the whole VCC corner region, side rim included.
  translate([imu_c[0] + 3.5, imu_c[1] - imu[1]/2 - c, -imu[2] - 2.6]) cube([imu[0]/2 - 3.5 + c, 11.0 + c, 3]);
}

// ---- IMU clamp: kit screw + printed clamp plate (no tape, no glue) ----
// A4: wider plate (8 x 14 x 1.8) centred on the pilot, overlapping the board end by 2 mm over a 0.25 mm pad
// (board top is flush with the turntable top, so the pad is what makes the screw preload the board).
// Plate spans y = pilot +-7: clears the header strip at the back edge (header top edge is 2.54 mm in from the back).
imu_bar_in  = 2.0;                                  // overlap over the board end
imu_pil_x   = imu[0]/2 + 3.4;                       // pilot distance from the board centre line (13.9)
imu_pil_y   = imu_c[1] + 2.0;                       // pilot y (-26)
imu_bar_t   = 1.8; imu_bar_w = 14.0; imu_bar_hd = 2.4; imu_bar_len = 8.0; imu_pad_t = 0.25;
module imu_pilots(){ for(s=[-1, 1]) translate([s*imu_pil_x, imu_pil_y, -7.0]) cylinder(d=1.6, h=8, $fn=16); }   // turntable-top frame
module imu_clamp_bar(){   // print position: flat on the bed, hole centre at the origin, pad side UP (that face mounts down onto the board)
  x0 = -(imu_pil_x - (imu[0]/2 - imu_bar_in));      // inner end, relative to the hole
  difference(){
    union(){
      translate([x0, -imu_bar_w/2, 0]) cube([imu_bar_len, imu_bar_w, imu_bar_t]);
      translate([x0, -imu_bar_w/2, imu_bar_t - 0.01]) cube([imu_bar_in + 0.2, imu_bar_w, imu_pad_t + 0.01]);   // pad over the board end
    }
    translate([0, 0, -1]) cylinder(d=imu_bar_hd, h=imu_bar_t + 2, $fn=32);
  }
}
sr_pegs = [[sr_x0 + 4, -7.5], [sr_x0 + 4, -16]];
hub_pocket_d = 24;   // A8: round (turntable spins; the idler boss is fixed to the servo, ~9.7 mm from the shaft, so the clearance must be a circle about the shaft)
module hub_hole_2d(){ circle(d=hub_pocket_d, $fn=120); }   // underside clearance for the idler boss
module turntable(){
  difference(){
    union(){
      translate([0, 0, tt_bot]) cylinder(r=tt_r, h=tt_top - tt_bot, $fn=160);
      // pointer tab at the REAR rim: read it against the scale on the base (look straight down)
      translate([0, 0, tt_bot]) rotate(180) linear_extrude(tt_top - tt_bot) polygon([[-3, tt_r - 1], [3, tt_r - 1], [0.4, tt_r + 3.5], [-0.4, tt_r + 3.5]]);
      translate([0, 0, tt_top - 0.01]) {      // 0.01 overlap so the union fuses
        esp_holder();
        for(p=sr_pegs) translate(p) cylinder(d=3, h=3, $fn=24);
        translate([0, 30, -0.01]) linear_extrude(0.61) polygon([[-3, 0], [3, 0], [0, 6]]);            // raised arrow
        translate([-24, 22, -0.01]) linear_extrude(0.61) text("CAM", size=4, halign="center", valign="center", font="Liberation Sans:style=Bold");
        translate([-26, -27, -0.01]) linear_extrude(0.61) text("IMU", size=3.5, halign="center", valign="center", font="Liberation Sans:style=Bold");
      }
    }
    // hub + boss clearance: the original round d16 through hole (horn recess and its arm floors stay whole)
    translate([0, 0, tt_bot - 1]) cylinder(d=hub_hole_d, h=20, $fn=96);
    // A7: pocket from the UNDERSIDE only for the small idler boss beside the output boss (a round pocket about the shaft, so it clears the fixed boss at every angle). Stops 1.0 mm below the recess floor, so the top face and every horn arm stay supported.
    translate([0, 0, tt_bot - 1]) linear_extrude(rec_floor - 1.0 - (tt_bot - 1)) hub_hole_2d();
    translate([0, 0, rec_floor]) horn_recess(10, hfit);                                                  // OPENS UPWARD
    translate([0, 0, tt_top]) imu_pocket_cut();
    translate([0, 0, tt_top]) imu_pilots();
  }
}

// ===================================================== CABLE MAST =====================================================
// Print frame: X along the arm (toward the axis), Y = height above the socket floor, Z = thickness 0..mast_T.
mast_H = esp_top + mast_above - plate_t;          // arm top, print Y
groove_d = 2.5; groove_hw = 3.0;                  // V-groove depth / half width: walls 50 deg from horizontal
module v_profile(){ polygon([[0.01, mast_T/2 - groove_hw], [0.01, mast_T/2 + groove_hw], [-groove_d, mast_T/2]]); }
module cable_mast_flat(){
  difference(){
    union(){
      translate([-mast_w/2, 0, 0]) cube([mast_w, mast_H, mast_T]);                                      // post
      translate([0, mast_H - 12, 0]) cube([mast_L, 12, mast_T]);                                         // arm
      translate([mast_L, mast_H - 6, 0]) cylinder(r=6, h=mast_T, $fn=64);                                // nose
      linear_extrude(mast_T) polygon([[mast_w/2 - 0.1, mast_H - 11.9], [mast_w/2 - 0.1, mast_H - 40], [mast_w/2 + 28, mast_H - 11.9]]);  // gusset
    }
    // V-groove along the arm's top edge and around the nose (the cable drops off the nose onto the axis)
    translate([mast_w/2 + 4, mast_H, 0]) rotate([90, 0, 90]) linear_extrude(mast_L - mast_w/2 - 4 + 0.02) v_profile();
    translate([mast_L, mast_H - 6, 0]) rotate([0, 0, -40]) rotate_extrude(angle=130, $fn=64)
      translate([6, 0]) v_profile();
    // two notches for a rubber band / tape around arm + cable
    for(x=[mast_w/2 + 12, mast_L - 14]) translate([x, mast_H - 12 - 0.01, -1]) linear_extrude(mast_T + 2) polygon([[-2, 0], [2, 0], [0, 2]]);
  }
}
// world placement: post centred on mast_p, arm toward the axis
module cable_mast_world(){
  u = [cos(mast_ang), sin(mast_ang)]; w = [-u[1], u[0]];
  multmatrix([[u[0], 0, w[0], mast_p[0] - w[0]*mast_T/2],
              [u[1], 0, w[1], mast_p[1] - w[1]*mast_T/2],
              [0,    1, 0,    plate_t],
              [0,    0, 0,    1]]) cable_mast_flat();
}

// ===================================================== SR04 BRACKET (phase 2) =====================================================
// World frame (on the turntable, right of the camera). SR04P stands on its long side, transducers stacked
// vertically, pins pointing +x (outward). Slides in from above into two C-rails; top held by tape/band.
sr_rc = fit + 0.2;
sr_z0 = tt_top + 3;                                   // board bottom (rests on the foot)
sr_zm = sr_z0 + sr[0]/2;                              // board mid height (= pin row)
up_y1 = sr_yf - sr[2] - 4.5; up_y0 = up_y1 - 3;       // upright plate (4.5 gap for parts on the board's back)
module sr04_bracket(){
  xl = sr_x0 - sr_rc - 1.6; xr = sr_x0 + sr[1] + sr_rc + 1.6;
  difference(){
    union(){
      box(xl, xr, up_y0, -3.5, tt_top, tt_top + 3);                                    // foot
      box(xl, xr, up_y0, up_y1, tt_top, sr_z0 + sr[0] - 4);                            // upright
      for(s=[0, 1]) {
        zt = (s == 0) ? sr_z0 + sr[0] - 4 : sr_zm - 7.5;                               // right rail stops below the pins
        x_out0 = (s == 0) ? xl : sr_x0 + sr[1] + sr_rc;
        x_out1 = x_out0 + 1.6;
        x_lip0 = (s == 0) ? xl : sr_x0 + sr[1] - 1.3;
        x_lip1 = (s == 0) ? sr_x0 + 1.3 : xr;
        box(x_out0, x_out1, up_y0, sr_yf + sr_rc + 1.2, tt_top, zt);                   // side wall
        box(x_lip0, x_lip1, sr_yf + sr_rc, sr_yf + sr_rc + 1.2, tt_top, zt);           // front lip
        box(x_lip0, x_lip1, sr_yf - sr[2] - sr_rc - 1.2, sr_yf - sr[2] - sr_rc, tt_top, zt);   // back lip
      }
    }
    for(p=sr_pegs) translate([p[0], p[1], tt_top - 1]) cylinder(d=3 + 2*0.2, h=4 + 0.01, $fn=24);
  }
}

// ===================================================== FIT TEST =====================================================
// One connected piece: (1) the base's servo tower, (2) a horn coupon (same recess + hub hole as the turntable),
// (3) the ESP32 holder on a pad, (4) the IMU pocket. Thin bars join them.
module fit_servo(){ difference(){ servo_tower(); servo_pocket(); } }
module fit_horn(){   // coupon: same hub hole, underside boss pocket and recess as the turntable (full 7.1 mm thickness)
  T = tt_top - tt_bot;
  difference(){
    cylinder(r=21, h=T, $fn=120);
    translate([0, 0, -1]) cylinder(d=hub_hole_d, h=T + 2, $fn=96);
    translate([0, 0, -1]) linear_extrude(rec_floor - 1.0 - tt_bot + 1) hub_hole_2d();
    translate([0, 0, rec_floor - tt_bot]) horn_recess(10, hfit);
  }
}
module fit_esp(){   // pad + full ESP32 holder (shelves, toes, stops, full-height spine, band posts)
  translate([-25, -16, 0]) rbox([50, 21, 2], 2);
  translate([0, 0, 2 - 0.01]) esp_holder();
}
module fit_imu(){   // A6: full turntable thickness, wide enough for both clamp pilots
  T = tt_top - tt_bot;
  translate([-imu_c[0], -imu_c[1], 0]) difference(){
    translate([imu_c[0] - 19, imu_c[1] - 11, 0]) rbox([38, 22, T], 2);
    translate([0, 0, T]) imu_pocket_cut();
    translate([0, 0, T]) imu_pilots();
  }
}
module fit_a6(){   // quick test plate: hub-hole coupon + IMU pocket block + 2 clamps (replaces reprinting the whole turntable)
  fit_horn();
  translate([50, 0, 0]) fit_imu();
  for(x=[44, 60]) translate([x, -22, 0]) imu_clamp_bar();
}
module fit_test(){   // all four on one plate, NOT joined (cut nothing: just print what you need)
  translate([0, 0, 0]) fit_servo();
  translate([0, 45, 0]) fit_horn();
  translate([62, 25, 0]) fit_esp();
  translate([62, -12, 0]) fit_imu();
}

// ===================================================== STAND-INS (previews + checks) =====================================================
module sg90(){   // fixed: body, tabs, boss, tab-screw heads beside the tabs
  box(sx0, sx1, -servo_wid/2, servo_wid/2, sz(-servo_below_tab), sz(servo_above_tab));
  box(sx0 - (servo_tab_span - servo_len)/2, sx1 + (servo_tab_span - servo_len)/2, -servo_wid/2, servo_wid/2, sz(0), sz(tab_t));
  translate([0, 0, sz(servo_above_tab) - 0.01]) cylinder(d=boss_d, h=boss_top - servo_above_tab);
  translate([idler_c[0], idler_c[1], sz(servo_above_tab) - 0.01]) cylinder(d=idler_d, h=idler_h, $fn=48);   // idler boss
  for(p=pils) translate([p[0], p[1], sz(tab_t)]) cylinder(d=4, h=1.8);     // 4 screw heads, sitting on the tab edges (worst case)
  translate([sx1, -1.8, sz(-servo_below_tab) + 0.6]) cube([4, 3.6, 1.2]);              // cable stub in a slot (either end)
}
module horn(){   // turns with the shaft: arms, hub, screw head
  translate([0, 0, rec_floor]) horn_cross(horn_arm_t, 0);
  translate([0, 0, sz(boss_top) + 0.3]) cylinder(d=horn_hub_d, h=rec_floor - sz(boss_top) - 0.3 + 0.01);
  translate([0, 0, horn_z - 0.01]) cylinder(d=4.5, h=1.5);
}
module esp32_board(){   // board, module, camera, FPC, front solder joints, header plastic + pins (back)
  color("#1d1d1f") box(-esp_w/2, esp_w/2, yb, yf, esp_z0, esp_top);
  color("#b5b5b5") box(-mod_w/2, mod_w/2, yf, ym, esp_z0, esp_z0 + mod_h);
  color("#2a3a2a") box(-slab[0]/2, slab[0]/2, yf, yf + slab[2], esp_z0 - slab[1], esp_z0);                  // module antenna end below the PCB edge
  color("#999") box(-sd[0]/2, sd[0]/2, yb - sd[2], yb, esp_z0 + sd_z0, esp_z0 + sd_z0 + sd[1]);              // microSD socket on the back                         // module (shield + antenna)
  color("#3a3a3a") box(-cam_box/2, cam_box/2, ym, lens_y - 1, cam_z - cam_box/2, cam_z + cam_box/2);
  color("#111") translate([0, lens_y - 1.01, cam_z]) rotate([-90, 0, 0]) cylinder(d=6, h=1.01);
  color("#7a5cff") translate([0, lens_y - 0.5, cam_z]) rotate([-90, 0, 0]) cylinder(d=2.5, h=0.51);
  color("#d9c9a0") box(-8, 8, yf, yf + 2.2, esp_z0 + 28, esp_z0 + 33);                    // camera FPC connector
  color("#222") for(s=[-1,1]) {
    box(s*row_x - 1.0, s*row_x + 1.0, yf, yf + 1.0, esp_z0 + pin0 - 1.0, esp_z0 + pin0 + (pin_n - 1)*pitch + 1.0);   // solder joints
    box(s*row_x - pitch/2, s*row_x + pitch/2, yb - hdr_t, yb, esp_z0 + pin0 - pitch/2, esp_z0 + pin0 + (pin_n - 1)*pitch + pitch/2);
  }
}
module esp32_jumpers(){  // female Dupont housings on ALL 40 pins (worst case) + 6 mm of wire straight out
  for(s=[-1,1]) {
    box(s*row_x - pitch/2, s*row_x + pitch/2, yb - hdr_t - jmp_len, yb - hdr_t, esp_z0 + pin0 - pitch/2, esp_z0 + pin0 + (pin_n - 1)*pitch + pitch/2);
    box(s*row_x - 0.8, s*row_x + 0.8, yb - hdr_t - jmp_len - 6, yb - hdr_t - jmp_len, esp_z0 + pin0 - 0.8, esp_z0 + pin0 + (pin_n - 1)*pitch + 0.8);
  }
}
module usb_plug(){ px = (PLUG == "A") ? usbA_x : usbB_x; box(px - plug[0]/2, px + plug[0]/2, (yb + yf)/2 - plug[1]/2, (yb + yf)/2 + plug[1]/2, esp_top, esp_top + plug[2]); }
module imu_module(){    // chip DOWN, pins UP, housings on all 8 pins
  translate([0, 0, tt_top]) {
    translate([imu_c[0] - imu[0]/2, imu_c[1] - imu[1]/2, -imu[2]]) cube([imu[0], imu[1], imu[2]]);
    translate([imu_c[0] - 5, imu_c[1] - 3, -imu[2] - imu_parts_h]) cube([10, 7, imu_parts_h]);                  // chip + parts
    py = imu_c[1] - imu[1]/2 + 1.4;                                                                                // pin row
    box(-4*pitch, 4*pitch, py - pitch/2, py + pitch/2, -imu[2] - imu_stub, -imu[2]);                               // solder stubs
    box(-4*pitch, 4*pitch, py - pitch/2, py + pitch/2, 0, hdr_t);                                                   // header plastic
    box(-4*pitch, 4*pitch, py - pitch/2, py + pitch/2, hdr_t, hdr_t + jmp_len);                                     // housings
    box(-4*pitch + 0.5, 4*pitch - 0.5, py - 0.8, py + 0.8, hdr_t + jmp_len, hdr_t + jmp_len + 6);                 // wires
  }
}
module sr04_module(){   // phase 2
  box(sr_x0, sr_x0 + sr[1], sr_yf - sr[2], sr_yf, sr_z0, sr_z0 + sr[0]);
  for(s=[-1,1]) translate([sr_x0 + sr[1]/2, sr_yf - 0.01, sr_zm + s*sr_can_dx]) rotate([-90, 0, 0]) cylinder(d=sr_can_d, h=sr_can_l);
  box(sr_x0 + sr[1] - 2.5, sr_x0 + sr[1], sr_yf - sr[2] - 2.5, sr_yf - sr[2], sr_zm - 5.1, sr_zm + 5.1);          // header plastic (back)
  box(sr_x0 + sr[1], sr_x0 + sr[1] + 2.5 + jmp_len, sr_yf - sr[2]/2 - pitch/2, sr_yf - sr[2]/2 + pitch/2, sr_zm - 5.1, sr_zm + 5.1);  // pins + housings
  box(sr_x0 + sr[1] + 2.5 + jmp_len, sr_x0 + sr[1] + 2.5 + jmp_len + 6, sr_yf - sr[2]/2 - 0.8, sr_yf - sr[2]/2 + 0.8, sr_zm - 4.5, sr_zm + 4.5);
}
// 13-14" MacBook pushed against the base's front edge: keyboard deck (215 x 300 x 15 worst case) + screen at ~110 deg
laptop_deck = [300, 215, 15];
module laptop_deck(){ box(-laptop_deck[0]/2, laptop_deck[0]/2, base_front + 0.5, base_front + 0.5 + laptop_deck[1], 0, laptop_deck[2]); }
module laptop_screen(){ translate([0, base_front + 0.5 + laptop_deck[1] - 4, 8]) rotate([-20, 0, 0]) box(-152, 152, 0, 5, 0, 210); }
module breadboard(){ translate([bay_c[0] - bb[0]/2, bay_c[1] - bb[1]/2, plate_t]) cube(bb); }
module cable(){ hull(){ translate([0, 0, esp_top + plug[2]]) cylinder(d=4, h=0.1); translate([0, 0, esp_top + mast_above]) cylinder(d=4, h=0.1); } }

module turning(){       // everything that turns, at pan 0
  color("#e9e4d8") turntable(); color("white") horn();
  esp32_board(); color("#666") esp32_jumpers(); color("#9aa", 0.9) usb_plug();
  color("#2a5bd7") imu_module();
  color("#d22") translate([0, 0, tt_top + 0.02]) rotate(180) linear_extrude(0.3) polygon([[-2.5, tt_r - 6], [2.5, tt_r - 6], [0.4, tt_r + 3.5], [-0.4, tt_r + 3.5]]);   // previews: pointer
  if (PHASE2) { color("#b9c7d6") sr04_bracket(); color("#2f6db5") sr04_module(); }
}
module fixed(){
  color("#d9d4c7") base();
  color("#2b2b2b") translate([0, 0, plate_t + 0.02]) linear_extrude(0.62) scale_marks();      // previews: dark scale
  color("#3557c4", 0.95) sg90(); color("#f4f4f4") breadboard(); color("#c9c2b0") cable_mast_world();
}

// ===================================================== PART switch =====================================================
// print positions (flat on z = 0)
if      (PART == "base")         base();
else if (PART == "turntable")    translate([0, 0, -tt_bot]) turntable();
else if (PART == "cable_mast")   cable_mast_flat();
else if (PART == "sr04_bracket") translate([0, 0, -tt_top]) sr04_bracket();
else if (PART == "fit_test")     fit_test();
else if (PART == "fit_servo")    fit_servo();
else if (PART == "fit_horn")     fit_horn();
else if (PART == "fit_esp")      fit_esp();
else if (PART == "fit_imu")      fit_imu();
else if (PART == "fit_a6")       fit_a6();
else if (PART == "imu_clamp")    imu_clamp_bar();
else if (PART == "plate_v6")     { translate([0, 0, -tt_bot]) turntable(); for(y=[-10, 10]) translate([50, y, 0]) imu_clamp_bar(); }   // print plate: turntable + 2 IMU clamps
// collision-check pieces (world frame, rotating ones turned by ANGLE)
else if (PART == "chk_base")     base();
else if (PART == "chk_servo")    sg90();
else if (PART == "chk_bread")    breadboard();
else if (PART == "chk_laptop")   laptop_deck();
else if (PART == "chk_mast")     cable_mast_world();
else if (PART == "chk_turn")     rotate(ANGLE) turntable();
else if (PART == "chk_holder")   translate([0, 0, tt_top]) esp_holder();
else if (PART == "chk_sweep")    intersection(){ rotate(ANGLE) turntable(); sg90(); }   // turntable vs fixed servo (incl. idler boss): must be empty
else if (PART == "chk_horn")     rotate(ANGLE) horn();
else if (PART == "chk_esp")      rotate(ANGLE) esp32_board();
else if (PART == "chk_jump")     rotate(ANGLE) esp32_jumpers();
else if (PART == "chk_plug")     rotate(ANGLE) usb_plug();
else if (PART == "chk_imu")      rotate(ANGLE) imu_module();
else if (PART == "chk_srbr")     rotate(ANGLE) sr04_bracket();
else if (PART == "chk_sr04")     rotate(ANGLE) sr04_module();
// previews
else if (PART == "assembly")     { fixed(); rotate(ANGLE) turning(); color("#333") cable();
                                   if (LAPTOP) { color("#9aa3ad", 0.85) laptop_deck(); color("#555b63", 0.85) laptop_screen(); }
                                   if (MARK[0] > -998) color("#ff00ff") translate(MARK) sphere(r=1.6, $fn=12); }
else if (PART == "exploded") {
  if (MARK[0] > -998) color("#ff00ff") translate(MARK) sphere(r=1.6, $fn=12);
  color("#d9d4c7") base(); color("#2b2b2b") translate([0, 0, plate_t + 0.02]) linear_extrude(0.62) scale_marks();
  translate([0, 0, 25]) color("#3557c4") sg90();
  translate([0, 0, 50]) color("white") horn();
  translate([0, 0, 75]) { color("#e9e4d8") turntable(); }
  translate([0, 0, 115]) { color("#1d1d1f") esp32_board(); color("#2a5bd7") imu_module(); }
  translate([30, 0, 115]) { color("#b9c7d6") sr04_bracket(); color("#2f6db5") sr04_module(); }
  translate([-60, -50, 0]) color("#c9c2b0") cable_mast_world();
  color("#f4f4f4") translate([0, 0, 25]) breadboard();
}
