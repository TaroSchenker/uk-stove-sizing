"""Core deterministic UK stove sizing, install cost, Part J & fuel-cost engine.

Built from the open planning methodology of LogBurnerCost (https://logburnercost.co.uk/).
Zero third-party retail product feeds, zero affiliate links, zero external network calls.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Iterable, Mapping

CALCULATOR_VERSION = "v1.2"
DATA_AS_OF = "2026-09-10"
OFGEM_CAP_PERIOD = "2026-10-01 to 2026-12-31 (Ofgem Q4 2026 reference)"

DISCLAIMER = (
    "Illustrative UK planning estimate only — not HETAS certification, a Building Control "
    "sign-off, a binding installer quote, or a site survey. Always confirm final appliance "
    "sizing, flue design, hearth construction, and clearances with a HETAS-registered "
    "installer or local authority Building Control and the stove manufacturer's instructions."
)

OGL_PART_J_ATTRIBUTION = (
    "Contains public sector information from UK Building Regulations Approved Document J "
    "(England, 2010 with 2013 and 2022 amendments), licensed under the Open Government "
    "Licence v3.0 (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). "
    "Wales publishes its own Approved Document J; Scotland and Northern Ireland maintain "
    "separate building standards."
)

# Volumetric thermal sizing divisors (m3 per kW under standard UK winter design conditions)
INSULATION_COEFFICIENTS: Mapping[str, float] = {
    "pre1919": 10.0,   # Solid brick, single glazing, draughty floors
    "mid": 14.0,       # 1919-2006 cavity walls, partial double glazing
    "post2006": 20.0,  # Post-2006 new build, high airtightness & insulation
}

KW_TOLERANCE = 0.15
KW_MIN = 4.0
KW_MAX = 8.0

# UK consumer-facing GBP ranges (inc. VAT where applicable, checked 2026-09-10)
STOVE_TIERS: Mapping[str, tuple[int, int, int]] = {
    "entry": (500, 900, 1500),
    "mid": (1500, 2000, 3000),
    "premium": (3000, 4500, 8000),
}

CHIMNEY_COSTS: Mapping[str, tuple[int, int, int]] = {
    "existing-lined": (0, 0, 0),
    "existing-needs-liner": (800, 1100, 1500),
    "no-chimney": (1800, 2500, 3500),
}

MULTIFUEL_LINER_PREMIUM = 1.3  # 904-grade vs 316-grade flue liner

LABOUR_BASE: Mapping[str, tuple[int, int, int]] = {
    "existing-lined": (500, 700, 900),
    "existing-needs-liner": (800, 1100, 1500),
    "no-chimney": (1000, 1750, 2500),
}

HEARTH_GBP = (150, 300, 600)
REGISTER_PLATE_GBP = (150, 250, 400)
CO_ALARM_GBP = (15, 30, 80)
SWEEP_GBP = (60, 75, 120)

ADDONS: Mapping[str, tuple[int, int, int]] = {
    "scaffolding": (300, 550, 800),
    "structural-work": (600, 1200, 2640),
    "asbestos": (165, 300, 500),
    "old-fireplace": (250, 325, 400),
}

SCENARIO_MULTIPLIERS: Mapping[str, tuple[float, float]] = {
    "standard": (1.0, 1.0),
    "no-chimney": (1.0, 1.0),
    "conservatory": (1.24, 1.61),
    "corner": (1.06, 1.21),
    "back-boiler": (1.65, 2.10),
    "double-sided": (1.45, 2.00),
    "media-wall": (1.45, 2.30),
    "garden-room": (1.15, 1.45),
    "shed": (1.06, 1.24),
    "listed-building": (1.15, 1.76),
    "flat": (1.15, 1.82),
    "inglenook": (1.09, 1.30),
    "replacement-swap": (0.33, 0.61),
}

# UK postcode-area regional labour multipliers (baseline 1.00 = Midlands)
REGIONAL_MULTIPLIERS: Mapping[str, tuple[float, str]] = {
    # London inner
    "EC": (1.35, "London (inner)"),
    "WC": (1.35, "London (inner)"),
    "SW": (1.35, "London (inner)"),
    "E": (1.30, "London (East)"),
    "N": (1.30, "London (North)"),
    "NW": (1.30, "London (North-West)"),
    "SE": (1.30, "London (South-East)"),
    "W": (1.30, "London (West)"),
    # Greater London
    "BR": (1.20, "Greater London"),
    "CR": (1.20, "Greater London"),
    "DA": (1.20, "Greater London"),
    "EN": (1.20, "Greater London"),
    "HA": (1.20, "Greater London"),
    "IG": (1.20, "Greater London"),
    "KT": (1.20, "Greater London"),
    "RM": (1.20, "Greater London"),
    "SM": (1.20, "Greater London"),
    "TW": (1.20, "Greater London"),
    "UB": (1.20, "Greater London"),
    "WD": (1.20, "Greater London"),
    # South-East
    "BN": (1.15, "South-East England"),
    "GU": (1.15, "South-East England"),
    "ME": (1.10, "South-East England"),
    "OX": (1.15, "South-East England"),
    "PO": (1.10, "South-East England"),
    "RG": (1.15, "South-East England"),
    "SL": (1.15, "South-East England"),
    "SO": (1.10, "South-East England"),
    "TN": (1.15, "South-East England"),
    # East of England
    "AL": (1.10, "East of England"),
    "CB": (1.05, "East of England"),
    "CM": (1.10, "East of England"),
    "CO": (1.05, "East of England"),
    "HP": (1.10, "East of England"),
    "IP": (1.05, "East of England"),
    "LU": (1.10, "East of England"),
    "MK": (1.05, "East of England"),
    "NR": (1.00, "East of England"),
    "PE": (1.00, "East of England"),
    "SG": (1.10, "East of England"),
    "SS": (1.05, "East of England"),
    # South-West
    "BA": (1.05, "South-West England"),
    "BH": (1.05, "South-West England"),
    "BS": (1.05, "South-West England"),
    "DT": (1.00, "South-West England"),
    "EX": (1.00, "South-West England"),
    "GL": (1.05, "South-West England"),
    "PL": (1.00, "South-West England"),
    "SN": (1.05, "South-West England"),
    "TA": (1.00, "South-West England"),
    "TQ": (1.00, "South-West England"),
    "TR": (1.00, "South-West England"),
    # Midlands (baseline)
    "B": (1.00, "West Midlands"),
    "CV": (1.00, "West Midlands"),
    "DE": (1.00, "East Midlands"),
    "DY": (1.00, "West Midlands"),
    "HR": (1.00, "West Midlands"),
    "LE": (1.00, "East Midlands"),
    "NG": (1.00, "East Midlands"),
    "NN": (1.00, "East Midlands"),
    "ST": (1.00, "West Midlands"),
    "TF": (1.00, "West Midlands"),
    "WR": (1.00, "West Midlands"),
    "WS": (1.00, "West Midlands"),
    "WV": (1.00, "West Midlands"),
    # North-West
    "CH": (0.95, "North-West England"),
    "CW": (0.95, "North-West England"),
    "FY": (0.90, "North-West England"),
    "L": (0.95, "North-West England"),
    "LA": (0.95, "North-West England"),
    "M": (0.95, "North-West England"),
    "OL": (0.95, "North-West England"),
    "PR": (0.95, "North-West England"),
    "SK": (0.95, "North-West England"),
    "WA": (0.95, "North-West England"),
    "WN": (0.95, "North-West England"),
    # Yorkshire & North-East
    "BB": (0.90, "Yorkshire"),
    "BD": (0.90, "Yorkshire"),
    "BL": (0.90, "Yorkshire"),
    "HD": (0.90, "Yorkshire"),
    "HG": (0.95, "Yorkshire"),
    "HU": (0.90, "Yorkshire"),
    "HX": (0.90, "Yorkshire"),
    "LN": (0.90, "Lincolnshire"),
    "LS": (0.95, "Yorkshire"),
    "S": (0.90, "Yorkshire"),
    "WF": (0.90, "Yorkshire"),
    "YO": (0.95, "Yorkshire"),
    "DH": (0.90, "North-East England"),
    "DL": (0.90, "North-East England"),
    "NE": (0.90, "North-East England"),
    "SR": (0.90, "North-East England"),
    "TS": (0.90, "North-East England"),
    # Scotland
    "AB": (0.95, "Scotland"),
    "DD": (0.90, "Scotland"),
    "DG": (0.90, "Scotland"),
    "EH": (0.95, "Scotland (Edinburgh)"),
    "FK": (0.90, "Scotland"),
    "G": (0.95, "Scotland (Glasgow)"),
    "HS": (1.10, "Scotland (Highlands & Islands)"),
    "IV": (1.00, "Scotland"),
    "KA": (0.90, "Scotland"),
    "KW": (1.10, "Scotland (Highlands & Islands)"),
    "KY": (0.90, "Scotland"),
    "ML": (0.90, "Scotland"),
    "PA": (0.95, "Scotland"),
    "PH": (0.95, "Scotland"),
    "TD": (0.90, "Scotland"),
    "ZE": (1.15, "Scotland (Shetland)"),
    # Wales
    "CF": (0.95, "Wales"),
    "LD": (0.90, "Wales"),
    "LL": (0.90, "Wales"),
    "NP": (0.95, "Wales"),
    "SA": (0.90, "Wales"),
    "SY": (0.90, "Wales"),
    # Northern Ireland
    "BT": (0.85, "Northern Ireland"),
}

# Dated UK Q4 2026 illustrative reference fuel defaults (caller rates always take precedence)
DEFAULT_WOOD_GBP_PER_M3 = 170.0
DEFAULT_WOOD_KG_PER_LOOSE_M3 = 300.0
DEFAULT_WOOD_KWH_PER_KG = 4.1  # Forest Research ~20% moisture kiln-dried hardwood
DEFAULT_STOVE_EFFICIENCY = 0.80
DEFAULT_GAS_PENCE_PER_KWH = 7.97  # Ofgem Q4 2026 price cap (1 Oct - 31 Dec 2026)
DEFAULT_GAS_BOILER_EFFICIENCY = 0.90
DEFAULT_ELECTRIC_PENCE_PER_KWH = 26.32  # Ofgem Q4 2026 price cap (1 Oct - 31 Dec 2026)
DEFAULT_ANNUAL_SWEEP_GBP = 75.0
DEFAULT_ANNUAL_CO_ALARM_AMORT_GBP = 10.0


def _round_half_up(value: float, places: int = 0) -> float:
    q = Decimal("1") if places == 0 else Decimal(f"1e-{places}")
    return float(Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP))


def _round_int(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class BandedAmount:
    low: int
    mid: int
    high: int


@dataclass(frozen=True)
class KwRecommendation:
    room_volume_m3: float
    insulation: str
    coefficient: float
    point_kw: float
    recommended_min_kw: float
    recommended_max_kw: float
    oversizing_note: str
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class InstallCostEstimate:
    total_low_gbp: int
    total_mid_gbp: int
    total_high_gbp: int
    recommended_kw: KwRecommendation
    region_label: str
    regional_multiplier: float
    scenario: str
    scenario_multiplier_low: float
    scenario_multiplier_high: float
    breakdown: dict[str, dict[str, int]]
    version: str = CALCULATOR_VERSION
    data_as_of: str = DATA_AS_OF
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict:
        data = asdict(self)
        data["recommended_kw"] = self.recommended_kw.to_dict()
        return data


@dataclass(frozen=True)
class PartJCheckResult:
    compliant: bool
    checks: list[dict[str, object]]
    required_vent_area_mm2: int
    min_single_skin_flue_clearance_mm: int
    required_hearth_thickness_rule: str
    attribution: str = OGL_PART_J_ATTRIBUTION
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class FuelComparisonResult:
    annual_useful_kwh: float
    wood_useful_kwh_per_m3: float
    estimated_loose_m3_per_year: float
    wood_pence_per_useful_kwh: float
    gas_pence_per_useful_kwh: float
    electric_pence_per_useful_kwh: float
    annual_wood_fuel_gbp: float
    annual_wood_maintenance_gbp: float
    annual_wood_total_gbp: float
    annual_gas_gbp: float
    annual_electric_gbp: float
    rates_note: str
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict:
        return asdict(self)


def get_regional_multiplier(postcode: str) -> tuple[float, str]:
    """Resolve UK regional labour multiplier from a postcode or postcode area."""
    if not postcode or not isinstance(postcode, str):
        return (1.0, "UK (baseline)")
    normalised = re.sub(r"\s+", "", postcode.upper())
    match = re.match(r"^[A-Z]+", normalised)
    if not match:
        return (1.0, "UK (baseline)")
    leading = match.group(0)
    for length in (2, 1):
        prefix = leading[:length]
        if prefix in REGIONAL_MULTIPLIERS:
            return REGIONAL_MULTIPLIERS[prefix]
    return (1.0, "UK (baseline)")


def compute_recommended_kw(
    room_volume_m3: float,
    insulation: str = "mid",
) -> KwRecommendation:
    """Compute thermodynamic stove kW output from room volume (m3) and UK insulation band."""
    if not isinstance(room_volume_m3, (int, float)) or room_volume_m3 <= 0 or room_volume_m3 > 1000:
        raise ValueError("room_volume_m3 must be a positive number up to 1000 m3.")
    if insulation not in INSULATION_COEFFICIENTS:
        raise ValueError(
            f"Unknown insulation band '{insulation}'. Expected one of: {', '.join(INSULATION_COEFFICIENTS)}."
        )

    coeff = INSULATION_COEFFICIENTS[insulation]
    point = float(room_volume_m3) / coeff
    clamped_min = _clamp(point * (1.0 - KW_TOLERANCE), KW_MIN, KW_MAX)
    clamped_max = _clamp(point * (1.0 + KW_TOLERANCE), KW_MIN, KW_MAX)

    if point < 3.8:
        note = (
            f"Raw heat-loss demand is {point:.2f} kW (below the 4.0 kW Ecodesign clamp). "
            "Avoid oversizing to a 5 kW+ stove in a compact or well-insulated room."
        )
    elif point > 8.0:
        note = (
            f"Raw heat-loss demand is {point:.2f} kW (above 8.0 kW typical domestic clamp). "
            "Check permanent ventilation rules (Part J1) and consult a HETAS installer."
        )
    else:
        note = (
            "Matches standard UK Ecodesign domestic stove output range. "
            "Confirm whether permanent room ventilation is required under Approved Document J1."
        )

    return KwRecommendation(
        room_volume_m3=round(float(room_volume_m3), 2),
        insulation=insulation,
        coefficient=coeff,
        point_kw=_round_half_up(point, 2),
        recommended_min_kw=_round_half_up(clamped_min, 1),
        recommended_max_kw=_round_half_up(clamped_max, 1),
        oversizing_note=note,
    )


def room_volume_from_dimensions(length_m: float, width_m: float, height_m: float = 2.4) -> float:
    """Compute room volume in cubic metres from length, width, and ceiling height (metres)."""
    for name, val in (("length_m", length_m), ("width_m", width_m), ("height_m", height_m)):
        if not isinstance(val, (int, float)) or val <= 0 or val > 30:
            raise ValueError(f"{name} must be > 0 and <= 30 metres.")
    return round(float(length_m) * float(width_m) * float(height_m), 2)


def calculate_install_cost(
    *,
    postcode: str = "B1 1AA",
    insulation: str = "mid",
    room_volume_m3: float = 42.0,
    chimney_status: str = "existing-needs-liner",
    scenario: str = "standard",
    stove_tier: str = "mid",
    multifuel: bool = False,
    addons: Iterable[str] = (),
) -> InstallCostEstimate:
    """Calculate UK log burner installed cost bands (low/mid/high GBP, v1.2 parity)."""
    if stove_tier not in STOVE_TIERS:
        raise ValueError(f"Unknown stove_tier '{stove_tier}'.")
    if chimney_status not in CHIMNEY_COSTS:
        raise ValueError(f"Unknown chimney_status '{chimney_status}'.")
    if scenario not in SCENARIO_MULTIPLIERS:
        raise ValueError(f"Unknown scenario '{scenario}'.")

    addon_list = list(addons)
    for key in addon_list:
        if key not in ADDONS:
            raise ValueError(f"Unknown addon '{key}'.")

    kw = compute_recommended_kw(room_volume_m3, insulation)
    reg_mult, reg_label = get_regional_multiplier(postcode)
    scen_low, scen_high = SCENARIO_MULTIPLIERS[scenario]
    scen_mid = (scen_low + scen_high) / 2.0

    stove = STOVE_TIERS[stove_tier]
    liner_premium = MULTIFUEL_LINER_PREMIUM if multifuel else 1.0
    chimney_base = CHIMNEY_COSTS[chimney_status]
    chimney_raw = tuple(c * liner_premium for c in chimney_base)

    labour_base = LABOUR_BASE[chimney_status]
    labour_raw = (
        labour_base[0] * reg_mult * scen_low,
        labour_base[1] * reg_mult * scen_mid,
        labour_base[2] * reg_mult * scen_high,
    )

    addons_raw = [0.0, 0.0, 0.0]
    for key in addon_list:
        band = ADDONS[key]
        addons_raw[0] += band[0]
        addons_raw[1] += band[1]
        addons_raw[2] += band[2]

    components_raw = [
        stove,
        chimney_raw,
        labour_raw,
        HEARTH_GBP,
        REGISTER_PLATE_GBP,
        CO_ALARM_GBP,
        SWEEP_GBP,
        tuple(addons_raw),
    ]
    total_low = _round_int(sum(c[0] for c in components_raw))
    total_mid = _round_int(sum(c[1] for c in components_raw))
    total_high = _round_int(sum(c[2] for c in components_raw))

    def _band_dict(vals: tuple[float, float, float]) -> dict[str, int]:
        return {
            "low": _round_int(vals[0]),
            "mid": _round_int(vals[1]),
            "high": _round_int(vals[2]),
        }

    breakdown = {
        "stove": _band_dict(stove),
        "chimney_flue": _band_dict(chimney_raw),
        "labour": _band_dict(labour_raw),
        "hearth": _band_dict(HEARTH_GBP),
        "register_plate": _band_dict(REGISTER_PLATE_GBP),
        "co_alarm": _band_dict(CO_ALARM_GBP),
        "sweep": _band_dict(SWEEP_GBP),
        "addons": _band_dict(tuple(addons_raw)),
    }

    return InstallCostEstimate(
        total_low_gbp=total_low,
        total_mid_gbp=total_mid,
        total_high_gbp=total_high,
        recommended_kw=kw,
        region_label=reg_label,
        regional_multiplier=reg_mult,
        scenario=scenario,
        scenario_multiplier_low=scen_low,
        scenario_multiplier_high=scen_high,
        breakdown=breakdown,
    )


def check_part_j_clearances(
    *,
    rated_output_kw: float,
    hearth_front_projection_mm: float = 300.0,
    hearth_side_projection_mm: float = 150.0,
    hearth_thickness_mm: float = 12.0,
    certified_below_100c_hearth: bool = True,
    can_operate_doors_open: bool = False,
    flue_diameter_mm: int = 150,
    single_skin_flue_clearance_mm: float = 450.0,
    flue_height_m: float = 4.5,
    air_permeability_m3_per_h_m2: float = 6.0,
    has_draught_stabiliser: bool = False,
    co_alarm_bs_en_50291: bool = True,
) -> PartJCheckResult:
    """Check key England Building Regulations Approved Document J planning thresholds."""
    if rated_output_kw <= 0 or rated_output_kw > 50:
        raise ValueError("rated_output_kw must be > 0 and <= 50 kW.")
    if flue_diameter_mm < 100 or flue_diameter_mm > 300:
        raise ValueError("flue_diameter_mm must be between 100 and 300 mm.")

    min_front = 300.0 if can_operate_doors_open else 225.0
    min_side = 150.0
    min_thickness = 12.0 if certified_below_100c_hearth else 250.0
    min_flue_clearance = int(3 * flue_diameter_mm)
    min_flue_height = 4.5

    # Part J1 Table 1 (England) permanent ventilation area (mm2)
    airtight = air_permeability_m3_per_h_m2 <= 5.0
    if has_draught_stabiliser:
        if airtight:
            vent_mm2 = _round_int(850.0 * rated_output_kw)
        else:
            vent_mm2 = _round_int(
                300.0 * min(5.0, rated_output_kw) + 850.0 * max(0.0, rated_output_kw - 5.0)
            )
    else:
        if airtight:
            vent_mm2 = _round_int(550.0 * rated_output_kw)
        else:
            vent_mm2 = _round_int(550.0 * max(0.0, rated_output_kw - 5.0))

    thickness_rule = (
        "Superimposed non-combustible hearth >= 12 mm (permitted only where stove is certified < 100 C hearth temp)."
        if certified_below_100c_hearth
        else "Constructional hearth >= 250 mm solid masonry (or >= 125 mm masonry over >= 50 mm ventilated air gap)."
    )

    checks: list[dict[str, object]] = [
        {
            "requirement": "J4 Hearth front projection",
            "actual": f"{hearth_front_projection_mm:.0f} mm",
            "minimum": f">= {min_front:.0f} mm",
            "passed": hearth_front_projection_mm >= min_front,
        },
        {
            "requirement": "J4 Hearth side/rear projection",
            "actual": f"{hearth_side_projection_mm:.0f} mm",
            "minimum": f">= {min_side:.0f} mm",
            "passed": hearth_side_projection_mm >= min_side,
        },
        {
            "requirement": "J4 Hearth thickness",
            "actual": f"{hearth_thickness_mm:.0f} mm",
            "minimum": f">= {min_thickness:.0f} mm",
            "passed": hearth_thickness_mm >= min_thickness,
        },
        {
            "requirement": "J4 Single-skin flue clearance to combustibles (3x diameter)",
            "actual": f"{single_skin_flue_clearance_mm:.0f} mm",
            "minimum": f">= {min_flue_clearance} mm",
            "passed": single_skin_flue_clearance_mm >= min_flue_clearance,
        },
        {
            "requirement": "J2 Minimum total flue height",
            "actual": f"{flue_height_m:.2f} m",
            "minimum": f">= {min_flue_height:.1f} m",
            "passed": flue_height_m >= min_flue_height,
        },
        {
            "requirement": "J3 Carbon monoxide alarm (BS EN 50291-1:2018)",
            "actual": "Installed in stove room" if co_alarm_bs_en_50291 else "Not confirmed",
            "minimum": "Mandatory in room with appliance",
            "passed": bool(co_alarm_bs_en_50291),
        },
    ]

    return PartJCheckResult(
        compliant=all(bool(item["passed"]) for item in checks),
        checks=checks,
        required_vent_area_mm2=vent_mm2,
        min_single_skin_flue_clearance_mm=min_flue_clearance,
        required_hearth_thickness_rule=thickness_rule,
    )


def compare_fuel_running_cost(
    *,
    annual_useful_kwh: float = 2700.0,
    wood_gbp_per_m3: float = DEFAULT_WOOD_GBP_PER_M3,
    gas_pence_per_kwh: float = DEFAULT_GAS_PENCE_PER_KWH,
    electric_pence_per_kwh: float = DEFAULT_ELECTRIC_PENCE_PER_KWH,
    wood_kg_per_loose_m3: float = DEFAULT_WOOD_KG_PER_LOOSE_M3,
    wood_kwh_per_kg: float = DEFAULT_WOOD_KWH_PER_KG,
    stove_efficiency: float = DEFAULT_STOVE_EFFICIENCY,
    gas_boiler_efficiency: float = DEFAULT_GAS_BOILER_EFFICIENCY,
    annual_sweep_gbp: float = DEFAULT_ANNUAL_SWEEP_GBP,
    annual_co_alarm_amort_gbp: float = DEFAULT_ANNUAL_CO_ALARM_AMORT_GBP,
) -> FuelComparisonResult:
    """Compare wood, mains gas, and direct electric running costs from caller-supplied rates."""
    if annual_useful_kwh <= 0 or annual_useful_kwh > 100000:
        raise ValueError("annual_useful_kwh must be > 0 and <= 100000.")
    if wood_gbp_per_m3 <= 0 or gas_pence_per_kwh <= 0 or electric_pence_per_kwh <= 0:
        raise ValueError("Fuel unit rates must be positive.")
    if not (0.3 <= stove_efficiency <= 0.98) or not (0.5 <= gas_boiler_efficiency <= 1.0):
        raise ValueError("Efficiencies must be realistic fractions (stove 0.30-0.98, boiler 0.50-1.00).")

    useful_kwh_per_m3 = wood_kg_per_loose_m3 * wood_kwh_per_kg * stove_efficiency
    wood_p_per_kwh = (wood_gbp_per_m3 * 100.0) / useful_kwh_per_m3
    gas_p_per_kwh = gas_pence_per_kwh / gas_boiler_efficiency
    electric_p_per_kwh = electric_pence_per_kwh

    loose_m3_year = annual_useful_kwh / useful_kwh_per_m3
    annual_wood_fuel = (annual_useful_kwh * wood_p_per_kwh) / 100.0
    annual_maint = annual_sweep_gbp + annual_co_alarm_amort_gbp
    annual_wood_total = annual_wood_fuel + annual_maint
    annual_gas = (annual_useful_kwh * gas_p_per_kwh) / 100.0
    annual_electric = (annual_useful_kwh * electric_p_per_kwh) / 100.0

    return FuelComparisonResult(
        annual_useful_kwh=_round_half_up(annual_useful_kwh, 1),
        wood_useful_kwh_per_m3=_round_half_up(useful_kwh_per_m3, 1),
        estimated_loose_m3_per_year=_round_half_up(loose_m3_year, 2),
        wood_pence_per_useful_kwh=_round_half_up(wood_p_per_kwh, 2),
        gas_pence_per_useful_kwh=_round_half_up(gas_p_per_kwh, 2),
        electric_pence_per_useful_kwh=_round_half_up(electric_p_per_kwh, 2),
        annual_wood_fuel_gbp=_round_half_up(annual_wood_fuel, 2),
        annual_wood_maintenance_gbp=_round_half_up(annual_maint, 2),
        annual_wood_total_gbp=_round_half_up(annual_wood_total, 2),
        annual_gas_gbp=_round_half_up(annual_gas, 2),
        annual_electric_gbp=_round_half_up(annual_electric, 2),
        rates_note=(
            f"Computed from caller-supplied rates (reference defaults: £{DEFAULT_WOOD_GBP_PER_M3:.0f}/m3 "
            f"kiln-dried logs, {DEFAULT_GAS_PENCE_PER_KWH:.2f}p/kWh gas, "
            f"{DEFAULT_ELECTRIC_PENCE_PER_KWH:.2f}p/kWh electricity — {OFGEM_CAP_PERIOD})."
        ),
    )
