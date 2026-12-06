"""Steel pipe: sizes, friction and fitting losses.

Pipe dimensions: ASME B36.10M, Schedule 40. Fitting losses: Crane Technical Paper 410, where a fitting's
resistance K is a multiple of the pipe's fully turbulent friction factor fT.
"""

from dataclasses import dataclass
from math import log10, pi, radians, sin

ROUGHNESS_M = 0.046e-3  # clean commercial steel (Crane TP-410)

# Nominal size (inches) -> (DN, outside diameter mm, wall mm), Schedule 40.
SCH40 = {
    1.5: (40, 48.3, 3.68),
    2.0: (50, 60.3, 3.91),
    2.5: (65, 73.0, 5.16),
    3.0: (80, 88.9, 5.49),
    4.0: (100, 114.3, 6.02),
    5.0: (125, 141.3, 6.55),
    6.0: (150, 168.3, 7.11),
    8.0: (200, 219.1, 8.18),
    10.0: (250, 273.0, 9.27),
}

# Fitting resistance as a multiple of fT (Crane TP-410).
K_PER_FT = {
    "elbow_90_long_radius": 14,  # welded, r/d = 1.5
    "elbow_90_standard": 30,
    "tee_run": 20,  # flow straight through
    "tee_branch": 60,  # flow turning through the branch
    "butterfly_valve": 45,  # sizes 2 to 8 in
    "gate_valve": 8,
    "swing_check_valve": 100,
}


@dataclass(frozen=True)
class Pipe:
    nps: float  # nominal size, inches

    @property
    def dn(self) -> int:
        return SCH40[self.nps][0]

    @property
    def outside_m(self) -> float:
        return SCH40[self.nps][1] / 1000

    @property
    def inside_m(self) -> float:
        _, od, wall = SCH40[self.nps]
        return (od - 2 * wall) / 1000

    @property
    def area_m2(self) -> float:
        return pi * self.inside_m**2 / 4

    @property
    def label(self) -> str:
        return f'{self.nps:g}" (DN{self.dn})'

    def velocity(self, flow_m3s: float) -> float:
        return flow_m3s / self.area_m2

    def reynolds(self, flow_m3s: float, density: float, viscosity: float) -> float:
        return density * self.velocity(flow_m3s) * self.inside_m / viscosity

    @property
    def f_turbulent(self) -> float:
        """fT, the friction factor when the flow is fully rough: the limit of the Colebrook equation."""
        return (-2 * log10(ROUGHNESS_M / self.inside_m / 3.7)) ** -2

    def friction_factor(self, reynolds: float) -> float:
        return friction_factor(reynolds, ROUGHNESS_M / self.inside_m)

    def pressure_drop_per_m(self, flow_m3s: float, density: float, viscosity: float) -> float:
        """Darcy-Weisbach friction loss in Pa per metre of straight pipe."""
        v = self.velocity(flow_m3s)
        f = self.friction_factor(self.reynolds(flow_m3s, density, viscosity))
        return f / self.inside_m * density * v**2 / 2

    def fitting_k(self, name: str) -> float:
        return K_PER_FT[name] * self.f_turbulent


def friction_factor(reynolds: float, relative_roughness: float) -> float:
    """Darcy friction factor: 64/Re when laminar, else the Colebrook equation solved by fixed-point iteration."""
    if reynolds < 2300:
        return 64 / reynolds
    x = -2 * log10(relative_roughness / 3.7 + 5.74 / reynolds**0.9)  # Swamee-Jain, as the first guess
    for _ in range(50):
        new = -2 * log10(relative_roughness / 3.7 + 2.51 * x / reynolds)
        if abs(new - x) < 1e-12:
            break
        x = new
    return 1 / x**2


def velocity_pressure(velocity: float, density: float) -> float:
    """ρv²/2 in Pa: a fitting with resistance K loses K times this."""
    return density * velocity**2 / 2


def reducer_k(small: Pipe, large: Pipe, angle_deg: float, expanding: bool) -> float:
    """A concentric reducer, K referred to the small pipe's velocity (Crane TP-410, gradual change, angle up to 45°)."""
    beta = small.inside_m / large.inside_m
    half = sin(radians(angle_deg) / 2)
    return 2.6 * half * (1 - beta**2) ** 2 if expanding else 0.8 * half * (1 - beta**2)


def size_pipe(flow_m3s: float, density: float, viscosity: float, max_pa_per_m: float = 400.0, max_velocity: float = 3.0) -> Pipe:
    """The smallest Schedule 40 size within the friction and velocity limits.

    ASHRAE Handbook, Fundamentals, chapter 22: hydronic piping is usually sized for 100 to 400 Pa/m.
    3 m/s is about the 10 ft/s limit commonly used for steel pipe, against noise and erosion.
    """
    for nps in SCH40:
        pipe = Pipe(nps)
        if pipe.pressure_drop_per_m(flow_m3s, density, viscosity) <= max_pa_per_m and pipe.velocity(flow_m3s) <= max_velocity:
            return pipe
    raise ValueError(f"no Schedule 40 size up to 10 in carries {flow_m3s * 1000:.1f} L/s within the limits")
