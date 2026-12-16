"""Command-line interface for uk-stove-sizing."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from .core import (
    ADDONS,
    CHIMNEY_COSTS,
    DEFAULT_ELECTRIC_PENCE_PER_KWH,
    DEFAULT_GAS_PENCE_PER_KWH,
    DEFAULT_WOOD_GBP_PER_M3,
    INSULATION_COEFFICIENTS,
    SCENARIO_MULTIPLIERS,
    STOVE_TIERS,
    calculate_install_cost,
    check_part_j_clearances,
    compare_fuel_running_cost,
    compute_recommended_kw,
    room_volume_from_dimensions,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uk-stove-sizing",
        description=(
            "Offline UK wood-burning stove kW sizing, installation cost bands, "
            "Approved Document J clearance checker, and caller-rate fuel running-cost comparison."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    kw_p = sub.add_parser("kw", help="Calculate recommended stove kW output from room size.")
    kw_p.add_argument("--volume", type=float, help="Room volume in cubic metres (m3).")
    kw_p.add_argument("--length", type=float, help="Room length in metres.")
    kw_p.add_argument("--width", type=float, help="Room width in metres.")
    kw_p.add_argument("--height", type=float, default=2.4, help="Ceiling height in metres (default: 2.4).")
    kw_p.add_argument(
        "--insulation",
        choices=tuple(INSULATION_COEFFICIENTS.keys()),
        default="mid",
        help="UK insulation band (default: mid).",
    )
    kw_p.add_argument("--json", action="store_true", help="Emit JSON output.")

    cost_p = sub.add_parser("cost", help="Estimate UK installed cost bands (GBP).")
    cost_p.add_argument("--postcode", default="B1 1AA", help="UK postcode or area (default: B1 1AA).")
    cost_p.add_argument("--volume", type=float, default=42.0, help="Room volume in m3 (default: 42).")
    cost_p.add_argument("--insulation", choices=tuple(INSULATION_COEFFICIENTS.keys()), default="mid")
    cost_p.add_argument("--chimney", choices=tuple(CHIMNEY_COSTS.keys()), default="existing-needs-liner")
    cost_p.add_argument("--scenario", choices=tuple(SCENARIO_MULTIPLIERS.keys()), default="standard")
    cost_p.add_argument("--stove-tier", choices=tuple(STOVE_TIERS.keys()), default="mid")
    cost_p.add_argument("--multifuel", action="store_true", help="Use 904-grade multifuel liner (+30%).")
    cost_p.add_argument("--addon", action="append", choices=tuple(ADDONS.keys()), default=[])
    cost_p.add_argument("--json", action="store_true", help="Emit JSON output.")

    pj_p = sub.add_parser("part-j", help="Check Approved Document J (England) hearth & flue minimums.")
    pj_p.add_argument("--kw", type=float, required=True, help="Stove rated output in kW.")
    pj_p.add_argument("--front-mm", type=float, default=300.0)
    pj_p.add_argument("--side-mm", type=float, default=150.0)
    pj_p.add_argument("--thickness-mm", type=float, default=12.0)
    pj_p.add_argument("--above-100c", action="store_true", help="Stove is NOT certified <100C hearth temp.")
    pj_p.add_argument("--open-doors", action="store_true", help="Stove can operate with doors open.")
    pj_p.add_argument("--flue-mm", type=int, default=150)
    pj_p.add_argument("--flue-clearance-mm", type=float, default=450.0)
    pj_p.add_argument("--flue-height-m", type=float, default=4.5)
    pj_p.add_argument("--air-perm", type=float, default=6.0, help="Air permeability m3/(h.m2).")
    pj_p.add_argument("--stabiliser", action="store_true", help="Flue draught stabiliser fitted.")
    pj_p.add_argument("--no-co-alarm", action="store_true", help="Mark CO alarm as not confirmed.")
    pj_p.add_argument("--json", action="store_true", help="Emit JSON output.")

    fuel_p = sub.add_parser("fuel", help="Compare wood vs gas and electric running costs.")
    fuel_p.add_argument("--kwh", type=float, default=2700.0, help="Annual useful heat demand (kWh).")
    fuel_p.add_argument("--wood-gbp-m3", type=float, default=DEFAULT_WOOD_GBP_PER_M3)
    fuel_p.add_argument("--gas-p-kwh", type=float, default=DEFAULT_GAS_PENCE_PER_KWH)
    fuel_p.add_argument("--electric-p-kwh", type=float, default=DEFAULT_ELECTRIC_PENCE_PER_KWH)
    fuel_p.add_argument("--stove-eff", type=float, default=0.80)
    fuel_p.add_argument("--boiler-eff", type=float, default=0.90)
    fuel_p.add_argument("--json", action="store_true", help="Emit JSON output.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "kw":
        if args.volume is not None:
            vol = args.volume
        elif args.length is not None and args.width is not None:
            vol = room_volume_from_dimensions(args.length, args.width, args.height)
        else:
            parser.error("Provide --volume OR both --length and --width.")
        res = compute_recommended_kw(vol, args.insulation)
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"Room volume: {res.room_volume_m3} m3 ({res.insulation}, divisor {res.coefficient:.0f})")
            print(f"Thermodynamic point demand: {res.point_kw:.2f} kW")
            print(f"Recommended Ecodesign range: {res.recommended_min_kw:.1f}-{res.recommended_max_kw:.1f} kW")
            print(res.oversizing_note)
            print(f"Note: {res.disclaimer}")
        return 0

    if args.command == "cost":
        res = calculate_install_cost(
            postcode=args.postcode,
            insulation=args.insulation,
            room_volume_m3=args.volume,
            chimney_status=args.chimney,
            scenario=args.scenario,
            stove_tier=args.stove_tier,
            multifuel=args.multifuel,
            addons=args.addon,
        )
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"Region: {res.region_label} (labour multiplier {res.regional_multiplier:.2f}x)")
            print(
                f"Estimated installed total: £{res.total_low_gbp:,} - £{res.total_high_gbp:,} "
                f"(mid £{res.total_mid_gbp:,})"
            )
            print(
                f"Recommended stove output: {res.recommended_kw.recommended_min_kw:.1f}-"
                f"{res.recommended_kw.recommended_max_kw:.1f} kW (point {res.recommended_kw.point_kw:.2f} kW)"
            )
            print(f"Note: {res.disclaimer}")
        return 0

    if args.command == "part-j":
        res = check_part_j_clearances(
            rated_output_kw=args.kw,
            hearth_front_projection_mm=args.front_mm,
            hearth_side_projection_mm=args.side_mm,
            hearth_thickness_mm=args.thickness_mm,
            certified_below_100c_hearth=not args.above_100c,
            can_operate_doors_open=args.open_doors,
            flue_diameter_mm=args.flue_mm,
            single_skin_flue_clearance_mm=args.flue_clearance_mm,
            flue_height_m=args.flue_height_m,
            air_permeability_m3_per_h_m2=args.air_perm,
            has_draught_stabiliser=args.stabiliser,
            co_alarm_bs_en_50291=not args.no_co_alarm,
        )
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"Part J planning check: {'PASS' if res.compliant else 'FAIL'}")
            print(f"Required permanent air vent area (J1 Table 1): {res.required_vent_area_mm2} mm2")
            for chk in res.checks:
                status = "OK" if chk["passed"] else "FAIL"
                print(f"  [{status}] {chk['requirement']}: {chk['actual']} ({chk['minimum']})")
            print(f"Attribution: {res.attribution}")
            print(f"Note: {res.disclaimer}")
        return 0

    if args.command == "fuel":
        res = compare_fuel_running_cost(
            annual_useful_kwh=args.kwh,
            wood_gbp_per_m3=args.wood_gbp_m3,
            gas_pence_per_kwh=args.gas_p_kwh,
            electric_pence_per_kwh=args.electric_p_kwh,
            stove_efficiency=args.stove_eff,
            gas_boiler_efficiency=args.boiler_eff,
        )
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"Annual useful heat demand: {res.annual_useful_kwh:.1f} kWh (~{res.estimated_loose_m3_per_year:.2f} loose m3 logs)")
            print(
                f"Useful unit cost: Wood {res.wood_pence_per_useful_kwh:.2f}p/kWh | "
                f"Gas {res.gas_pence_per_useful_kwh:.2f}p/kWh | "
                f"Electric {res.electric_pence_per_useful_kwh:.2f}p/kWh"
            )
            print(
                f"Annual total: Wood £{res.annual_wood_total_gbp:.2f} (£{res.annual_wood_fuel_gbp:.2f} logs + £{res.annual_wood_maintenance_gbp:.2f} sweep/CO) | "
                f"Gas £{res.annual_gas_gbp:.2f} | Electric £{res.annual_electric_gbp:.2f}"
            )
            print(res.rates_note)
            print(f"Note: {res.disclaimer}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
