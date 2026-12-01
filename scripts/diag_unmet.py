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
    systems = sys.argv[2:] or ["vav_chiller_boiler", "pthp"]
    for hvac in systems:
        spec = BuildingSpec(
            name=f"diag {hvac}",
            location="washington_dc",
            geometry=Geometry.from_floor_area(2790, num_floors=3, window_to_wall_ratio=0.3),
            hvac=HVACSystem(hvac),
            run_period="annual",
        )
        weather = resolve_weather(spec.location)
        text = build_idf(spec)
        text += "\n" + "\n".join(f"Output:Variable,*,{v},Hourly;" for v in DIAG_VARS) + "\n"
        run_dir = out / hvac
        run_dir.mkdir(parents=True, exist_ok=True)
        idf = run_dir / "model.idf"
        idf.write_text(text)
        res = run_energyplus(idf, weather.epw, run_dir, timeout_s=1800)
        print(f"== {hvac}: rc={res.returncode} elapsed={res.elapsed_s:.0f}s ok={res.success}")
        print("   unmet (heating, cooling):", unmet_hours(res.sql_path))


if __name__ == "__main__":
    main()
