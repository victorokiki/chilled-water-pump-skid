"""The pressure the pump must make: the losses round the index circuit (the path to the top-floor air handler), at design flow."""

from dataclasses import dataclass

from .basis import Basis
from .layout import Layout
from .pipes import Pipe, reducer_k, size_pipe, velocity_pressure
from .water import G, water


@dataclass(frozen=True)
class Loss:
    item: str
    pipe: str  # size, or "" for equipment
    flow_ls: float
    kpa: float


@dataclass(frozen=True)
class Segment:
    """A run of pipe there and back (supply and return), with its fittings counted one way."""

    name: str
    flow_share: float
    length_m: float
    fittings: dict[str, int]


def design_flow_m3s(basis: Basis) -> float:
    w = water(basis.mean_c)
    return basis.cooling_load_kw / (w.density * w.cp * basis.delta_t)


def index_circuit(basis: Basis) -> list[Segment]:
    segments = [Segment("Plant room", 1.0, basis.plant_route_m, {"elbow_90_long_radius": 4, "tee_run": 2, "butterfly_valve": 1})]
    for level in range(1, basis.floors + 1):
        share = (basis.floors - level + 1) / basis.floors  # each floor below takes its share off the riser
        fittings = {"elbow_90_long_radius": 1} if level == 1 else {"tee_run": 1}
        segments.append(Segment(f"Riser, level {level - 1} to {level}", share, basis.floor_height_m, fittings))
    segments.append(Segment(f"Level {basis.floors} branch", 1 / basis.floors, basis.floor_route_m, {"elbow_90_long_radius": 5, "butterfly_valve": 1}))
    return segments


def segment_losses(basis: Basis) -> list[Loss]:
    w = water(basis.mean_c)
    q = design_flow_m3s(basis)
    losses = []
    for s in index_circuit(basis):
        flow = q * s.flow_share
        pipe = size_pipe(flow, w.density, w.viscosity)
        k = sum(n * pipe.fitting_k(name) for name, n in s.fittings.items())
        pa = 2 * (s.length_m * pipe.pressure_drop_per_m(flow, w.density, w.viscosity) + k * velocity_pressure(pipe.velocity(flow), w.density))
        losses.append(Loss(s.name, pipe.label, flow * 1000, pa / 1000))
    return losses


def skid_losses(basis: Basis, layout: Layout = Layout()) -> list[Loss]:
    """Losses through the skid with one pump running."""
    w = water(basis.mean_c)
    q = design_flow_m3s(basis)
    h, b, d = layout.header, layout.branch, layout.pump_discharge

    def vp(pipe: Pipe) -> float:
        return velocity_pressure(pipe.velocity(q), w.density)

    def pipe_pa(pipe: Pipe, length: float) -> float:
        return length * pipe.pressure_drop_per_m(q, w.density, w.viscosity)

    ls = q * 1000
    return [
        Loss("Suction header", h.label, ls, pipe_pa(h, layout.suction_header_m) / 1000),
        Loss("Suction tee into the branch", b.label, ls, b.fitting_k("tee_branch") * vp(b) / 1000),
        Loss("Suction pipe and isolating valve", b.label, ls, (pipe_pa(b, layout.suction_branch_m) + b.fitting_k("butterfly_valve") * vp(b)) / 1000),
        Loss("Suction strainer (allowance)", "", ls, basis.suction_strainer_kpa),
        Loss("Discharge expander", f"{d.label} to {b.label}", ls, reducer_k(d, b, layout.reducer_angle_deg, expanding=True) * vp(d) / 1000),
        # The check valve is costed as a swing check (100 fT), a conservative stand-in until a spring check is selected.
        Loss("Discharge check and isolating valves", b.label, ls, (b.fitting_k("swing_check_valve") + b.fitting_k("butterfly_valve")) * vp(b) / 1000),
        Loss("Discharge pipe and elbow", b.label, ls, (pipe_pa(b, layout.discharge_branch_m) + b.fitting_k("elbow_90_long_radius") * vp(b)) / 1000),
        Loss("Discharge tee into the header", b.label, ls, b.fitting_k("tee_branch") * vp(b) / 1000),
        Loss("Discharge header", h.label, ls, pipe_pa(h, layout.discharge_header_m) / 1000),
        Loss("Air separator (allowance)", "", ls, basis.air_separator_kpa),
    ]


def equipment_losses(basis: Basis) -> list[Loss]:
    q = design_flow_m3s(basis) * 1000
    share = q / basis.floors
    return [
        Loss("Chiller evaporator (allowance)", "", q, basis.chiller_evaporator_kpa),
        Loss(f"Level {basis.floors} cooling coil (allowance)", "", share, basis.coil_kpa),
        Loss(f"Level {basis.floors} control valve (allowance)", "", share, basis.control_valve_kpa),
    ]


def all_losses(basis: Basis, layout: Layout = Layout()) -> list[Loss]:
    return [*segment_losses(basis), *skid_losses(basis, layout), *equipment_losses(basis)]


def design_head_kpa(basis: Basis, layout: Layout = Layout()) -> float:
    return sum(loss.kpa for loss in all_losses(basis, layout))


def design_head_m(basis: Basis, layout: Layout = Layout()) -> float:
    return design_head_kpa(basis, layout) * 1000 / (water(basis.mean_c).density * G)


def control_setpoint_kpa(basis: Basis) -> float:
    """Differential pressure held across the remote air handler (coil and control valve): the head left at zero flow."""
    return basis.coil_kpa + basis.control_valve_kpa


def system_head_kpa(basis: Basis, flow_share: float, layout: Layout = Layout()) -> float:
    """Head the system needs at a share of design flow. The differential pressure at the remote coil is held constant,
    or reset down with the flow when the basis says so."""
    setpoint = control_setpoint_kpa(basis)
    held = setpoint * max(flow_share**2, basis.setpoint_floor) if basis.setpoint_reset else setpoint
    return held + (design_head_kpa(basis, layout) - setpoint) * flow_share**2
