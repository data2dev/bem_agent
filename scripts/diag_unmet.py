"""Diagnostic (temporary): annual runs with extra hourly outputs to find unmet hours.

Usage: python scripts/diag_unmet.py OUT_DIR [hvac ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

from bem_agent.model import BuildingSpec, HVACSystem, resolve_weather
from bem_agent.model.geometry import Geometry
from bem_agent.model.building import build_idf
from bem_agent.results.sql import unmet_hours
from bem_agent.sim.runner import run_energyplus
from bem_agent.results.etl import _source, capacity_summary, extract_equipment_sizing
import bem_agent.model.schedules as sched

DIAG_VARS = [
    "Zone Thermostat Cooling Setpoint Temperature",
    "Zone Thermostat Heating Setpoint Temperature",
    "Zone Air System Sensible Cooling Rate",
    "Zone Air System Sensible Heating Rate",
    "Zone Air Terminal VAV Damper Position",
    "Zone Air Terminal Sensible Cooling Rate",
    "System Node Temperature",
    "System Node Mass Flow Rate",
    "System Node Setpoint Temperature",
    "Fan Air Mass Flow Rate",
    "Fan Electricity Rate",
    "Cooling Coil Total Cooling Rate",
    "Heating Coil Heating Rate",
    "Chiller Evaporator Cooling Rate",
    "Chiller Part Load Ratio",
    "Plant Supply Side Unmet Demand Rate",
    "Air System Outdoor Air Flow Fraction",
    "Zone Packaged Terminal Heat Pump Total Cooling Rate",
    "Zone Packaged Terminal Heat Pump Total Heating Rate",
    "Zone Cooling Setpoint Not Met Time",
    "Zone Cooling Setpoint Not Met While Occupied Time",
    "Zone Heating Setpoint Not Met Time",
    "Availability Manager Night Cycle Control Status",
    "Site Outdoor Air Drybulb Temperature",
]


def main() -> None:
    out = Path(sys.argv[1])
    orig = sched.compact_schedule

    def setback_dd(name, type_limits, weekdays, saturday, sunday_holidays, **kw):
        if name in (sched.HEATING_SP, sched.COOLING_SP):
            kw = {}
        return orig(name, type_limits, weekdays, saturday, sunday_holidays, **kw)

    for variant in ["base", "A_factors", "B_setback_dd"]:
        sched.compact_schedule = setback_dd if variant == "B_setback_dd" else orig
        for hvac in ["vav_chiller_boiler", "pthp"]:
            spec = BuildingSpec(
                name=f"diag {hvac}",
                location="washington_dc",
                geometry=Geometry.from_floor_area(2790, num_floors=3, window_to_wall_ratio=0.3),
                hvac=HVACSystem(hvac),
                run_period="annual",
            )
            weather = resolve_weather(spec.location)
            text = build_idf(spec)
            if variant == "A_factors":
                text += "\nSizing:Parameters,1.25,1.15;\n"
            text += "\n" + "\n".join(f"Output:Variable,*,{v},Hourly;" for v in DIAG_VARS) + "\n"
            run_dir = out / variant / hvac
            run_dir.mkdir(parents=True, exist_ok=True)
            idf = run_dir / "model.idf"
            idf.write_text(text)
            res = run_energyplus(idf, weather.epw, run_dir, timeout_s=1800)
            print(f"== {variant} {hvac}: ok={res.success} {res.elapsed_s:.0f}s")
            print("   unmet (heating, cooling):", unmet_hours(res.sql_path))
            cap = capacity_summary(extract_equipment_sizing(_source(res.sql_path)))
            print("   capacity:", cap)


if __name__ == "__main__":
    main()
