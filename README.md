# uk-stove-sizing

Zero-dependency Python library and CLI for deterministic UK wood-burning stove sizing, installation cost planning bands, England Approved Document J hearth and clearance checks, and caller-rate wood-vs-gas/electric running-cost comparisons.

Maintained by [LogBurnerCost](https://logburnercost.co.uk/) (operated by Known by One, LLC).

## Features

- **Room Heat-Loss kW Sizing (`compute_recommended_kw`):** Volumetric thermal sizing (`volume / coefficient`) across three UK insulation bands (`pre1919` divisor `10`, `mid` 1919–2006 divisor `14`, `post2006` divisor `20`), with ±15% Ecodesign clamp (`4.0–8.0 kW`) and explicit raw point output so compact rooms avoid oversizing.
- **UK Installation Cost Bands (`calculate_install_cost`):** Low / mid / high GBP consumer planning bands covering 120 UK postcode-area regional labour multipliers, 3 chimney statuses (`existing-lined`, `existing-needs-liner`, `no-chimney`), 13 installation scenarios, 904-grade multifuel liner uplift (`1.3×`), and 4 optional add-ons (`scaffolding`, `structural-work`, `asbestos`, `old-fireplace`).
- **Approved Document J Clearance & Ventilation Checks (`check_part_j_clearances`):** Checks hearth front/side projections, superimposed (`>=12 mm`, `<100 °C` certified) vs constructional (`>=250 mm`) hearth thickness, single-skin flue clearance (`>=3×` pipe diameter), minimum flue height (`4.5 m`), Part J1 Table 1 permanent air-vent area (`mm²`), and BS EN 50291-1:2018 CO alarm requirement.
- **Caller-Rate Fuel Running-Cost Comparison (`compare_fuel_running_cost`):** Compares kiln-dried logs (`£/m³`), mains gas (`p/kWh`), and direct electricity (`p/kWh`) using caller-supplied unit rates (with clearly dated UK Q4 2026 Ofgem reference defaults). Zero external API calls, zero retail product feeds, and zero affiliate links.

## Quick Start

```python
from uk_stove_sizing import (
    calculate_install_cost,
    check_part_j_clearances,
    compare_fuel_running_cost,
    compute_recommended_kw,
)

kw = compute_recommended_kw(70.0, insulation="mid")
print(kw.point_kw, kw.recommended_min_kw, kw.recommended_max_kw)  # 5.0 4.3 5.8

est = calculate_install_cost(
    postcode="SW1A 1AA",
    insulation="mid",
    room_volume_m3=70.0,
    chimney_status="existing-needs-liner",
    stove_tier="mid",
)
print(est.region_label, est.total_low_gbp, est.total_mid_gbp, est.total_high_gbp)

part_j = check_part_j_clearances(rated_output_kw=5.0, air_permeability_m3_per_h_m2=6.0)
print(part_j.compliant, part_j.required_vent_area_mm2)

fuel = compare_fuel_running_cost(
    annual_useful_kwh=2700.0,
    wood_gbp_per_m3=170.0,
    gas_pence_per_kwh=7.97,
    electric_pence_per_kwh=26.32,
)
print(fuel.wood_pence_per_useful_kwh, fuel.gas_pence_per_useful_kwh)
```

### CLI Usage

```bash
uk-stove-sizing kw --length 5 --width 4 --height 2.4 --insulation mid
uk-stove-sizing cost --postcode SW1A1AA --volume 70 --stove-tier mid
uk-stove-sizing part-j --kw 5.5 --air-perm 4.5
uk-stove-sizing fuel --kwh 2700 --wood-gbp-m3 170 --gas-p-kwh 7.97 --electric-p-kwh 26.32
```

## Disclaimer & Open Government Licence Attribution

- **Illustrative planning estimate only:** This library is not HETAS certification, a Building Control sign-off, a binding installer quote, or a site survey. LogBurnerCost (Known by One, LLC) is an independent consumer guide and calculator, not a stove manufacturer, retailer, installer, or regulator.
- **Public Sector Information (UK OGL v3.0):** Approved Document J hearth, flue, and ventilation reference dimensions contain public sector information from UK Building Regulations Approved Document J (England, 2010 with 2013 and 2022 amendments), licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Wales publishes its own Approved Document J; Scotland and Northern Ireland maintain separate building standards.

## Further Reading

- [LogBurnerCost UK Installation Cost Calculator](https://logburnercost.co.uk/)
- [What Size Log Burner Do I Need? (UK Sizing Guide)](https://logburnercost.co.uk/what-size-log-burner-do-i-need)
- [UK Log Burner Running Cost Guide](https://logburnercost.co.uk/log-burner-running-cost)
- [Building Regulations Part J Reference](https://logburnercost.co.uk/installers/building-regulations-part-j)
