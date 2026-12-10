// Mars 5 Ultra flat calibration coupon — 20 x 20 x 13 mm
// Exposure/resolution check: 20 mm base, 5/2/1 mm holes, 0.5/1.0/1.5/2.0 mm fins,
// 0.5 mm slot, 3 mm pin. Print flat, no supports, 0.05 mm layers, 0.5 s rest.
// $fn controls the cylinder facets; 64 is smooth enough at this scale.

$fn = 64;

module base_block() {
    cube([20, 20, 5]);
}

module through_features() {
    // 5 mm, 2 mm and 1 mm through-holes
    translate([6, 17, -1]) cylinder(h = 8, r = 2.5);
    translate([10, 17, -1]) cylinder(h = 8, r = 1.0);
    translate([16, 17, -1]) cylinder(h = 8, r = 0.5);
    // 0.5 mm slot through the base
    translate([1.5, 4, -1]) cube([0.5, 8, 8]);
}

module fins() {
    // 0.5, 1.0, 1.5 and 2.0 mm vertical fins; 0.1 mm overlap into the base
    translate([3.75, 4, 4.9]) cube([0.5, 10, 8.1]);
    translate([7.5,  4, 4.9]) cube([1.0, 10, 8.1]);
    translate([11.25, 4, 4.9]) cube([1.5, 10, 8.1]);
    translate([15.0, 4, 4.9]) cube([2.0, 10, 8.1]);
}

module pin() {
    // 3 mm diameter pin, 0.1 mm overlap into the base
    translate([10, 2, 4.9]) cylinder(h = 6.1, r = 1.5);
}

difference() {
    union() {
        base_block();
        fins();
        pin();
    }
    through_features();
}
