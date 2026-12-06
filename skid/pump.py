"""The pump the skid needs: duty point, a generic curve through it, motor size, suction margin and yearly energy.

The curve is generic (a parabola through the duty point with a typical shut-off head) until a catalogue pump is
selected. Speed changes follow the affinity laws: flow scales with speed, head with its square.
"""

from dataclasses import dataclass
from math import sqrt

from .basis import Basis
from .layout import Layout
from .system import design_flow_m3s, design_head_kpa, skid_losses, system_head_kpa
from .water import G, P_ATM, water

MOTOR_HP = (1, 1.5, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 40, 50)  # NEMA standard ratings
HP_KW = 0.7457
# NEMA Premium nominal full-load efficiency, 4-pole enclosed (TEFC) motors (NEMA MG 1, table 12-12)
MOTOR_EFFICIENCY = {3: 0.895, 5: 0.895, 7.5: 0.917, 10: 0.917, 15: 0.924, 20: 0.930}


@dataclass(frozen=True)
class Curve:
    """Full-speed head H = H0 - c·Q² (kPa, Q in m³/s) and a parabolic efficiency peaking at the best efficiency flow."""

    shutoff_kpa: float
    c: float
    bep_flow: float
    bep_efficiency: float

    def head_kpa(self, flow: float, speed: float = 1.0) -> float:
        return speed**2 * self.shutoff_kpa - self.c * flow**2

    def efficiency(self, flow: float, speed: float = 1.0) -> float:
        x = flow / speed / self.bep_flow  # the affinity laws move the whole efficiency curve with speed
        return max(self.bep_efficiency * x * (2 - x), 1e-6)

    def shaft_kw(self, flow: float, speed: float = 1.0) -> float:
        return flow * self.head_kpa(flow, speed) / self.efficiency(flow, speed)

    def speed_for(self, flow: float, head_kpa: float) -> float:
        """Speed (share of full) at which the pump delivers this flow at this head."""
        return sqrt((head_kpa + self.c * flow**2) / self.shutoff_kpa)


def curve(basis: Basis, layout: Layout = Layout()) -> Curve:
    q, h = design_flow_m3s(basis), design_head_kpa(basis, layout)
    h0 = basis.shutoff_head_ratio * h
    return Curve(h0, (h0 - h) / q**2, q / basis.duty_flow_share_of_bep, basis.pump_efficiency_bep)


def motor_hp(basis: Basis, layout: Layout = Layout()) -> float:
    """The smallest standard motor that is never overloaded, out to 120 % of design flow on the full-speed curve."""
    c, q = curve(basis, layout), design_flow_m3s(basis)
    worst = max(c.shaft_kw(q * i / 100) for i in range(1, 121))
    return next(hp for hp in MOTOR_HP if hp * HP_KW >= worst)


def motor_efficiency(basis: Basis, layout: Layout = Layout()) -> float:
    return MOTOR_EFFICIENCY[motor_hp(basis, layout)]


@dataclass(frozen=True)
class Operating:
    flow_share: float
    flow_ls: float
    head_kpa: float
    speed: float
    efficiency: float
    electrical_kw: float


def variable_speed(basis: Basis, flow_share: float, layout: Layout = Layout()) -> Operating:
    c, q = curve(basis, layout), design_flow_m3s(basis) * flow_share
    head = system_head_kpa(basis, flow_share, layout)
    n = c.speed_for(q, head)
    kw = c.shaft_kw(q, n) / (motor_efficiency(basis, layout) * basis.drive_efficiency)
    return Operating(flow_share, q * 1000, head, n, c.efficiency(q, n), kw)


def constant_speed(basis: Basis, flow_share: float, layout: Layout = Layout()) -> Operating:
    """Full speed, with the control valves throttling away the extra head."""
    c, q = curve(basis, layout), design_flow_m3s(basis) * flow_share
    return Operating(flow_share, q * 1000, c.head_kpa(q), 1.0, c.efficiency(q), c.shaft_kw(q) / motor_efficiency(basis, layout))


def power_at_half_flow(basis: Basis, layout: Layout = Layout()) -> float:
    """Electrical power at 50 % flow as a share of design power. ASHRAE 90.1 asks for 30 % or less."""
    return variable_speed(basis, 0.5, layout).electrical_kw / variable_speed(basis, 1.0, layout).electrical_kw


@dataclass(frozen=True)
class Suction:
    pressure_kpa_gauge: float
    losses_m: float
    npsh_available_m: float
    npsh_required_m: float

    @property
    def margin_ratio(self) -> float:
        return self.npsh_available_m / self.npsh_required_m


def suction(basis: Basis, layout: Layout = Layout()) -> Suction:
    """NPSH available. The expansion tank joins at the pump suction, so the pressure there is set by the fill, at any flow."""
    w = water(basis.return_c)  # the pumps sit upstream of the chiller, in the return water
    gauge = w.density * G * (basis.highest_point_m - basis.pump_elevation_m) / 1000 + basis.top_pressure_kpa
    before_eye = sum(loss.kpa for loss in skid_losses(basis, layout) if loss.item.startswith(("Suction tee", "Suction pipe", "Suction strainer")))

    def head(kpa: float) -> float:
        return kpa * 1000 / (w.density * G)

    available = head(P_ATM + gauge - w.vapour_pressure) - head(before_eye)
    return Suction(gauge, head(before_eye), available, basis.npsh_required_m)


@dataclass(frozen=True)
class Energy:
    variable_kwh: float
    constant_kwh: float

    @property
    def saved_kwh(self) -> float:
        return self.constant_kwh - self.variable_kwh


def yearly_energy(basis: Basis, layout: Layout = Layout()) -> Energy:
    """Pump electricity over the cooling season. Flow follows load, but never below the chiller's minimum flow."""
    var = const = 0.0
    for load, weight in basis.load_weights.items():
        share = max(load, basis.chiller_minimum_flow)
        hours = weight * basis.operating_hours
        var += variable_speed(basis, share, layout).electrical_kw * hours
        const += constant_speed(basis, share, layout).electrical_kw * hours
    return Energy(var, const)
