"""Properties of liquid water, from the IAPWS industrial formulation (IAPWS-IF97) through the `iapws` package."""

from dataclasses import dataclass
from functools import cache

from iapws import IAPWS97

G = 9.80665  # m/s², standard gravity
P_ATM = 101.325  # kPa, standard atmosphere


@dataclass(frozen=True)
class Water:
    temperature_c: float
    density: float  # kg/m³
    cp: float  # kJ/(kg·K)
    viscosity: float  # Pa·s
    vapour_pressure: float  # kPa, absolute


@cache
def water(temperature_c: float, pressure_kpa_abs: float = 400.0) -> Water:
    """Liquid water at a temperature and absolute pressure. The loop runs at about 4 bar, which barely changes these values."""
    w = IAPWS97(T=temperature_c + 273.15, P=pressure_kpa_abs / 1000)
    sat = IAPWS97(T=temperature_c + 273.15, x=0)
    return Water(temperature_c, float(w.rho), float(w.cp), float(w.mu), float(sat.P) * 1000)
