"""Unit tests for uk-stove-sizing."""

import json
import unittest

from uk_stove_sizing import (
    DISCLAIMER,
    OGL_PART_J_ATTRIBUTION,
    calculate_install_cost,
    check_part_j_clearances,
    compare_fuel_running_cost,
    compute_recommended_kw,
    get_regional_multiplier,
    room_volume_from_dimensions,
)
from uk_stove_sizing.cli import main


class TestUkStoveSizing(unittest.TestCase):
    def test_room_volume_and_kw_sizing(self):
        vol = room_volume_from_dimensions(5.0, 4.0, 2.4)
        self.assertEqual(vol, 48.0)

        kw70 = compute_recommended_kw(70.0, "mid")
        self.assertEqual(kw70.point_kw, 5.0)
        self.assertEqual(kw70.recommended_min_kw, 4.3)
        self.assertEqual(kw70.recommended_max_kw, 5.8)

        kw_small = compute_recommended_kw(29.0, "post2006")
        self.assertEqual(kw_small.point_kw, 1.45)
        self.assertEqual(kw_small.recommended_min_kw, 4.0)
        self.assertEqual(kw_small.recommended_max_kw, 4.0)
        self.assertIn("Avoid oversizing", kw_small.oversizing_note)

    def test_regional_postcode_resolution(self):
        self.assertEqual(get_regional_multiplier("sw1a 1aa"), (1.35, "London (inner)"))
        self.assertEqual(get_regional_multiplier("E1 6AN"), (1.30, "London (East)"))
        self.assertEqual(get_regional_multiplier("BT1 5GS"), (0.85, "Northern Ireland"))
        self.assertEqual(get_regional_multiplier("ZZ99 1AA"), (1.00, "UK (baseline)"))

    def test_install_cost_exact_formula_parity(self):
        # Midlands baseline, mid stove, existing-needs-liner, wood-only, no addons
        midlands = calculate_install_cost(
            postcode="B1 1AA",
            insulation="mid",
            room_volume_m3=42.0,
            chimney_status="existing-needs-liner",
            scenario="standard",
            stove_tier="mid",
            multifuel=False,
        )
        self.assertEqual(midlands.total_low_gbp, 3475)
        self.assertEqual(midlands.total_mid_gbp, 4855)
        self.assertEqual(midlands.total_high_gbp, 7200)

        # Inner London + multifuel + scaffolding
        london = calculate_install_cost(
            postcode="SW1A 1AA",
            insulation="mid",
            room_volume_m3=70.0,
            chimney_status="existing-needs-liner",
            scenario="standard",
            stove_tier="mid",
            multifuel=True,
            addons=["scaffolding"],
        )
        self.assertEqual(london.breakdown["chimney_flue"], {"low": 1040, "mid": 1430, "high": 1950})
        self.assertEqual(london.breakdown["labour"], {"low": 1080, "mid": 1485, "high": 2025})
        self.assertEqual(london.total_low_gbp, 4295)
        self.assertEqual(london.total_mid_gbp, 6120)
        self.assertEqual(london.total_high_gbp, 8975)
        self.assertEqual(london.disclaimer, DISCLAIMER)

    def test_part_j_clearances_and_ventilation(self):
        ok = check_part_j_clearances(rated_output_kw=5.0, air_permeability_m3_per_h_m2=6.0)
        self.assertTrue(ok.compliant)
        self.assertEqual(ok.required_vent_area_mm2, 0)
        self.assertEqual(ok.min_single_skin_flue_clearance_mm, 450)
        self.assertIn("Open Government Licence v3.0", ok.attribution)
        self.assertEqual(ok.attribution, OGL_PART_J_ATTRIBUTION)

        airtight = check_part_j_clearances(rated_output_kw=5.0, air_permeability_m3_per_h_m2=4.5)
        self.assertEqual(airtight.required_vent_area_mm2, 2750)

        bad_hearth = check_part_j_clearances(
            rated_output_kw=5.0,
            hearth_thickness_mm=12.0,
            certified_below_100c_hearth=False,
        )
        self.assertFalse(bad_hearth.compliant)

    def test_fuel_running_cost_caller_rates(self):
        res = compare_fuel_running_cost(
            annual_useful_kwh=2700.0,
            wood_gbp_per_m3=170.0,
            gas_pence_per_kwh=7.97,
            electric_pence_per_kwh=26.32,
        )
        self.assertEqual(res.wood_useful_kwh_per_m3, 984.0)
        self.assertEqual(res.wood_pence_per_useful_kwh, 17.28)
        self.assertEqual(res.gas_pence_per_useful_kwh, 8.86)
        self.assertEqual(res.electric_pence_per_useful_kwh, 26.32)
        self.assertGreater(res.annual_wood_total_gbp, res.annual_gas_gbp)
        self.assertLess(res.annual_wood_total_gbp, res.annual_electric_gbp)

    def test_cli_json_commands(self):
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["kw", "--volume", "70", "--insulation", "mid", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["point_kw"], 5.0)
        self.assertEqual(payload["recommended_max_kw"], 5.8)

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            compute_recommended_kw(-5, "mid")
        with self.assertRaises(ValueError):
            compute_recommended_kw(40, "unknown")
        with self.assertRaises(ValueError):
            compare_fuel_running_cost(annual_useful_kwh=1000, wood_gbp_per_m3=0)


if __name__ == "__main__":
    unittest.main()
