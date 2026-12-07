"""The skid in 3D, built from `layout.py` with build123d. Millimetres; X along the skid, Y across it, Z up.

Pumps, valves and the air separator are envelope models: the right size and connections, not a maker's design.
Flanges are ASME B16.5 Class 150. Run `python -m skid.model` to write the STEP and glTF files to `cad/`.
"""

from dataclasses import dataclass, field
from math import cos, radians, sin
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    Circle,
    Color,
    Compound,
    Cone,
    Cylinder,
    Location,
    Part,
    Plane,
    PolarLocations,
    Pos,
    Rot,
    Torus,
    Vector,
    export_gltf,
    export_step,
    revolve,
)

from .basis import Basis
from .layout import Layout
from .pipes import Pipe
from .pump import motor_hp

MIN = (Align.CENTER, Align.CENTER, Align.MIN)

# ASME B16.5 Class 150: nominal size -> (outside diameter, thickness, bolt circle, bolts, hole diameter), mm
FLANGE = {
    2.0: (152.4, 19.1, 120.7, 4, 19.1),
    3.0: (190.5, 23.9, 152.4, 4, 19.1),
    4.0: (228.6, 23.9, 190.5, 8, 19.1),
    6.0: (279.4, 25.4, 241.3, 8, 22.4),
}

# AISC C6x10.5 channel: depth, flange width, web, flange thickness, mm (6.00, 2.034, 0.314, 0.343 in). Square corners:
# the flange slope and root radii are left out.
CHANNEL = (152.4, 51.7, 8.0, 8.7)

COLOURS = {
    "frame": Color(0.18, 0.32, 0.55),
    "pipe": Color(0.55, 0.57, 0.6),
    "valve": Color(0.75, 0.12, 0.1),
    "pump": Color(0.1, 0.35, 0.62),
    "motor": Color(0.28, 0.3, 0.33),
    "rubber": Color(0.08, 0.08, 0.08),
    "vessel": Color(0.82, 0.82, 0.8),
}

X, Y, Z = Vector(1, 0, 0), Vector(0, 1, 0), Vector(0, 0, 1)


def placed(shape: Part, origin, along: Vector, up: Vector | None = None) -> Part:
    """Move a shape built along +Z (from z = 0) so it starts at `origin` and runs along `along`; its +X points `up`."""
    along = Vector(along).normalized()
    if up is None:
        up = Z if abs(along.dot(Z)) < 0.9 else X
    return Plane(origin=Vector(origin), x_dir=Vector(up), z_dir=along).location * shape


# Parts, each built along +Z from z = 0 ---------------------------------------------------------------


def pipe(nps: float, length: float) -> Part:
    p = Pipe(nps)
    return Cylinder(p.outside_m * 500, length, align=MIN) - Cylinder(p.inside_m * 500, length, align=MIN)


def flange(nps: float) -> Part:
    od, t, bc, n, hole = FLANGE[nps]
    disc = Cylinder(od / 2, t, align=MIN) - Cylinder(Pipe(nps).inside_m * 500, t, align=MIN)
    for loc in PolarLocations(bc / 2, n, start_angle=180 / n):
        disc -= loc * Cylinder(hole / 2, t, align=MIN)
    return disc


def flanged(nps: float, body: Part, length: float) -> Part:
    """A body with a flange at each end, `length` overall."""
    t = FLANGE[nps][1]
    return body + flange(nps) + Pos(0, 0, length - t) * flange(nps)


def butterfly_valve(nps: float) -> Part:
    """Wafer butterfly valve with a gear operator on +X."""
    od, _, bc, _, hole = FLANGE[nps]
    width = 54.0 if nps <= 4 else 57.0
    body = Cylinder((bc - hole) / 2 - 4, width, align=MIN) - Cylinder(Pipe(nps).inside_m * 500, width, align=MIN)
    neck = Pos(od / 2 + 40, 0, width / 2) * Box(160, 50, 50)
    gearbox = Pos(od / 2 + 150, 0, width / 2) * Box(70, 110, 90)
    wheel = Pos(od / 2 + 150, 75, width / 2) * Plane.XZ.location * Torus(70, 7)
    return body + neck + gearbox + wheel


def check_valve(nps: float, length: float = 292.0) -> Part:
    """Spring-loaded, globe-style check valve, flanged."""
    od = FLANGE[nps][0]
    body = Pos(0, 0, length / 2) * Cylinder(od * 0.42, length - 2 * FLANGE[nps][1])
    bulge = Pos(0, 0, length / 2) * Cylinder(od * 0.55, length * 0.45)
    return flanged(nps, body + bulge, length)


def y_strainer(nps: float, length: float = 300.0) -> Part:
    """Y-strainer, flanged, with its screen leg towards +X at 45°."""
    p = Pipe(nps)
    body = Pos(0, 0, length / 2) * Cylinder(p.outside_m * 650, length - 2 * FLANGE[nps][1])
    leg_len = p.outside_m * 1000 * 1.5
    leg = Cylinder(p.outside_m * 520, leg_len, align=MIN)
    cap = Pos(0, 0, leg_len) * Cylinder(p.outside_m * 620, 30, align=MIN)
    leg = Location((0, 0, length * 0.3), (0, 45, 0)) * (leg + cap)
    return flanged(nps, body + leg, length)


def flex_connector(nps: float, length: float = 152.0) -> tuple[Part, Part]:
    """Rubber twin-sphere connector between steel flanges: (rubber, flanges), so each gets its own colour."""
    p = Pipe(nps)
    t = FLANGE[nps][1]
    rubber = Pos(0, 0, t) * Cylinder(p.outside_m * 500, length - 2 * t, align=MIN)
    for z in (length * 0.36, length * 0.64):
        rubber += Pos(0, 0, z) * Torus(p.outside_m * 500, p.outside_m * 140)
    return rubber, flange(nps) + Pos(0, 0, length - t) * flange(nps)


def expander(small: float, large: float, length: float, angle_deg: float) -> Part:
    """Concentric expander with flanges; the cone's length follows from the included angle."""
    s, l = Pipe(small), Pipe(large)
    t_s, t_l = FLANGE[small][1], FLANGE[large][1]
    cone_len = (l.outside_m - s.outside_m) * 500 / (sin(radians(angle_deg / 2)) / cos(radians(angle_deg / 2)))
    straight = length - t_s - t_l - cone_len
    outer = Cone(s.outside_m * 500, l.outside_m * 500, cone_len, align=MIN)
    inner = Cone(s.inside_m * 500, l.inside_m * 500, cone_len, align=MIN)
    body = Pos(0, 0, t_s) * (outer - inner) + Pos(0, 0, t_s + cone_len) * pipe(large, straight)
    return flange(small) + body + Pos(0, 0, length - t_l) * flange(large)


def elbow(nps: float) -> Part:
    """Long-radius 90° elbow: enters along +Z at the origin, leaves along +X at (R, 0, R)."""
    p = Pipe(nps)
    r = 1.5 * nps * 25.4
    ring = Circle(p.outside_m * 500) - Circle(p.inside_m * 500)
    return revolve(ring, Axis((r, 0, 0), (0, 1, 0)), 90)


# The skid ---------------------------------------------------------------------------------------------


@dataclass
class Skid:
    layout: Layout = field(default_factory=Layout)
    basis: Basis = field(default_factory=Basis)
    parts: list[tuple[str, str, Part]] = field(default_factory=list)  # (name, colour group, shape)
    pipe_lengths: dict[str, float] = field(default_factory=dict)  # straight pipe in one pump's path, mm

    def add(self, name: str, group: str, shape: Part) -> None:
        self.parts.append((name, group, shape))

    # Key positions, mm
    @property
    def frame_top(self) -> float:
        return CHANNEL[0]

    @property
    def shaft_z(self) -> float:
        return self.frame_top + 30 + 300  # baseplate, then the pump's shaft height above it

    @property
    def header_y(self) -> float:
        return 220.0

    @property
    def pump_xs(self) -> tuple[float, float]:
        mid, half = self.layout.frame_length_m * 500, self.layout.pump_spacing_m * 500
        return mid - half, mid + half

    def build(self) -> "Skid":
        self.frame()
        suction_face_y = self.suction_branches()
        pump_y = suction_face_y + 224  # volute centre behind the suction flange
        for i, x in enumerate(self.pump_xs, 1):
            self.pump(i, x, pump_y)
        discharge_z = self.discharge_branches(pump_y)
        self.headers(discharge_z)
        self.supports(discharge_z)
        return self

    def header_solid(self) -> Part:
        """The header's outside as a solid bar along X through (0, header_y, 0), for trimming branches where they meet it."""
        length = self.layout.frame_length_m * 1000
        return placed(Cylinder(self.layout.header.outside_m * 500, length, align=MIN), (0, self.header_y, 0), X)

    def branch_holes(self, z: float) -> Part:
        """Bores cut through the header's back wall where each branch joins it."""
        r, reach = self.layout.branch.inside_m * 500, self.layout.header.outside_m * 500 + 5
        holes = [placed(Cylinder(r, reach, align=MIN), (x, self.header_y, z), Y) for x in self.pump_xs]
        return holes[0] + holes[1]

    # Frame --------------------------------------------------------------------------------------------
    def frame(self) -> None:
        d, bf, tw, tf = CHANNEL
        length, width = self.layout.frame_length_m * 1000, self.layout.frame_width_m * 1000

        def channel(run: float) -> Part:  # opening towards +Y, running along +X from x = 0
            web = Box(run, tw, d, align=(Align.MIN, Align.MIN, Align.MIN))
            flanges = [Pos(0, 0, z) * Box(run, bf, tf, align=(Align.MIN, Align.MIN, Align.MIN)) for z in (0, d - tf)]
            return web + flanges[0] + flanges[1]

        def turned(angle: float) -> Location:
            return Location((0, 0, 0), (0, 0, angle))

        inner = width - 2 * bf  # end channels fit between the long channels' flanges
        self.add("Base frame, front channel", "frame", channel(length))
        self.add("Base frame, rear channel", "frame", Pos(length, width, 0) * turned(180) * channel(length))
        self.add("Base frame, end channel", "frame", Pos(0, width - bf, 0) * turned(-90) * channel(inner))  # opens towards +X
        self.add("Base frame, end channel", "frame", Pos(length, bf, 0) * turned(90) * channel(inner))  # opens towards -X
        for y in (self.header_y, 1250.0, 1900.0):
            self.add("Base frame, cross channel", "frame", Pos(bf, y - bf / 2, 0) * channel(length - 2 * bf))
        for x in (0.0, length):
            for y in (0.0, width):
                lug = Box(16, 120, 110, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Pos(0, 0, 70) * Location((0, 0, 0), (0, 90, 0)) * Cylinder(18, 20)
                self.add("Lifting lug", "frame", Pos(x + (8 if x == 0 else -8), y + (70 if y == 0 else -70), d) * lug)

    # Suction ------------------------------------------------------------------------------------------
    def suction_branches(self) -> float:
        """Header tee, valve, strainer and flexible connector to each pump. Returns the pump suction flange's y."""
        lay = self.layout
        b = lay.branch.nps
        stub = lay.header.outside_m * 500 + 60
        for i, x in enumerate(self.pump_xs, 1):
            y = self.header_y
            run = [
                (f"Pump {i} suction stub", "pipe", pipe(b, stub), stub),
                (f"Pump {i} suction stub flange", "pipe", flange(b), FLANGE[b][1]),
                (f"Pump {i} suction butterfly valve", "valve", butterfly_valve(b), 54.0),
                (f"Pump {i} suction Y-strainer", "valve", y_strainer(b), 300.0),
            ]
            for name, group, shape, length in run:
                up = -Z if "strainer" in name else Z
                part = placed(shape, (x, y, self.shaft_z), Y, up)
                if name.endswith("stub"):  # starts at the header's axis; trim it where it meets the header wall
                    part -= Pos(0, 0, self.shaft_z) * self.header_solid()
                self.add(name, group, part)
                y += length
            rubber, steel = flex_connector(b)
            self.add(f"Pump {i} suction flexible connector", "rubber", placed(rubber, (x, y, self.shaft_z), Y))
            self.add(f"Pump {i} suction flexible connector flanges", "pipe", placed(steel, (x, y, self.shaft_z), Y))
            y += 152.0
        self.pipe_lengths["suction branch"] = stub
        return y

    # Pumps --------------------------------------------------------------------------------------------
    def pump(self, i: int, x: float, y: float) -> None:
        """End-suction pump and motor on a common baseplate; suction towards -Y, discharge up. Envelope model."""
        z = self.shaft_z
        lay = self.layout
        s, d = lay.pump_suction.nps, lay.pump_discharge.nps
        along_y = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, 1, 0)).location
        casing = along_y * Cylinder(180, 140)
        casing += Pos(0, -70, 0) * along_y * Cylinder(Pipe(s).outside_m * 500, 130, align=MIN).moved(Location((0, 0, -130)))
        casing += Pos(0, -200, 0) * placed(flange(s), (0, 0, 0), -Y)
        casing += Cylinder(Pipe(d).outside_m * 500, 240, align=MIN)
        casing += Pos(0, 0, 240) * flange(d)
        casing += Pos(0, 0, -240) * Box(170, 110, 120)
        casing += Pos(0, 70, 0) * along_y * Cylinder(95, 90, align=MIN)
        casing += Pos(0, 160, 0) * along_y * Cylinder(72, 220, align=MIN)
        casing += Pos(0, 270, -235) * Box(150, 180, 130)
        self.add(f"Pump {i}, end suction, {s:g} x {d:g} in", "pump", Pos(x, y, z) * casing)

        guard = Pos(0, 480, -10) * Box(200, 200, 230)
        self.add(f"Pump {i} coupling guard", "valve", Pos(x, y, z) * guard)

        motor = Pos(0, 580, 0) * along_y * Cylinder(130, 450, align=MIN)
        for k in range(6):
            motor += Pos(0, 600 + k * 75, 0) * along_y * Cylinder(136, 12, align=MIN)
        motor += Pos(0, 1030, 0) * along_y * Cylinder(138, 100, align=MIN)
        motor += Pos(0, 720, 175) * Box(150, 160, 110)
        motor += Pos(0, 805, -215) * Box(240, 300, 170)
        self.add(f"Pump {i} motor, {motor_hp(self.basis, self.layout):g} hp, 4-pole", "motor", Pos(x, y, z) * motor)

        plate = Pos(0, 470, -315) * Box(560, 1500, 30)
        self.add(f"Pump {i} baseplate", "frame", Pos(x, y, z) * plate)

    # Discharge ----------------------------------------------------------------------------------------
    def discharge_branches(self, pump_y: float) -> float:
        """Expander, flexible connector, check and butterfly valves up from each pump, then an elbow towards the header.

        Returns the discharge header's height.
        """
        lay = self.layout
        b, d = lay.branch.nps, lay.pump_discharge.nps
        r = 1.5 * b * 25.4
        rise = 100.0
        for i, x in enumerate(self.pump_xs, 1):
            z = self.shaft_z + 240 + FLANGE[d][1]
            self.add(f"Pump {i} discharge expander, {d:g} to {b:g} in", "pipe", placed(expander(d, b, 150.0, lay.reducer_angle_deg), (x, pump_y, z), Z, X))
            z += 150.0
            rubber, steel = flex_connector(b)
            self.add(f"Pump {i} discharge flexible connector", "rubber", placed(rubber, (x, pump_y, z), Z, X))
            self.add(f"Pump {i} discharge flexible connector flanges", "pipe", placed(steel, (x, pump_y, z), Z, X))
            z += 152.0
            self.add(f"Pump {i} discharge check valve", "valve", placed(check_valve(b), (x, pump_y, z), Z, X))
            z += 292.0
            self.add(f"Pump {i} discharge butterfly valve", "valve", placed(butterfly_valve(b), (x, pump_y, z), Z, -Y))
            z += 54.0
            self.add(f"Pump {i} discharge flange", "pipe", placed(flange(b), (x, pump_y, z), Z, X))
            z += FLANGE[b][1]
            self.add(f"Pump {i} discharge riser", "pipe", placed(pipe(b, rise), (x, pump_y, z), Z, X))
            z += rise
            self.add(f"Pump {i} discharge elbow", "pipe", Plane(origin=(x, pump_y, z), x_dir=-Y, z_dir=Z).location * elbow(b))
            header_z = z + r
            start = pump_y - r
            end = self.header_y + lay.header.outside_m * 500
            branch = placed(pipe(b, start - self.header_y), (x, start, header_z), -Y) - Pos(0, 0, header_z) * self.header_solid()
            self.add(f"Pump {i} discharge pipe to header", "pipe", branch)
        self.pipe_lengths["discharge branch"] = rise + (pump_y - r) - (self.header_y + lay.header.outside_m * 500)
        return header_z

    # Headers and air separator ------------------------------------------------------------------------
    def headers(self, discharge_z: float) -> None:
        lay = self.layout
        h = lay.header.nps
        y, zs = self.header_y, self.shaft_z
        x1, x2 = self.pump_xs
        length = lay.frame_length_m * 1000

        # Inline air separator at the inlet end, then the suction header past both pumps to a blind flange.
        sep_x, sep_r, stand, tall = 330.0, 203.0, 120.0, 900.0
        bottom = self.frame_top + stand
        vessel = Pos(sep_x, y, bottom) * Cylinder(sep_r, tall, align=MIN)
        vessel += Pos(sep_x, y, bottom + tall) * Cylinder(sep_r * 0.55, 60, align=MIN)  # air vent dome
        vessel += Pos(sep_x, y, self.frame_top) * Box(260, 260, stand, align=MIN)
        self.add("Air separator, inline", "vessel", vessel)
        nozzle = 80.0
        self.add("Air separator inlet nozzle", "pipe", placed(pipe(h, nozzle) + Pos(0, 0, nozzle) * flange(h), (sep_x - sep_r, y, zs), -X))
        start = sep_x + sep_r
        end = x2 + 250
        self.add("Suction header", "pipe", placed(pipe(h, end - start), (start, y, zs), X) - self.branch_holes(zs))
        self.add("Suction header blind flange", "pipe", placed(Cylinder(FLANGE[h][0] / 2, FLANGE[h][1], align=MIN), (end, y, zs), X))

        # Discharge header from a blind flange past both pumps to the outlet flange at the frame's end.
        d_start = x1 - 250
        self.add("Discharge header blind flange", "pipe", placed(Cylinder(FLANGE[h][0] / 2, FLANGE[h][1], align=MIN), (d_start, y, discharge_z), -X))
        self.add("Discharge header", "pipe", placed(pipe(h, length - FLANGE[h][1] - d_start), (d_start, y, discharge_z), X) - self.branch_holes(discharge_z))
        self.add("Discharge outlet flange", "pipe", placed(flange(h), (length - FLANGE[h][1], y, discharge_z), X))
        self.pipe_lengths["suction header"] = x2 - start
        self.pipe_lengths["discharge header"] = length - x1

    def supports(self, discharge_z: float) -> None:
        """Square-tube stands (80 x 80 x 6 mm). The discharge stands sit in front of the suction header and reach back over it."""

        def tube(width: float, height: float, length: float, align=MIN) -> Part:  # hollow, wall 6 mm
            return Box(width, height, length, align=align) - Box(width - 12, height - 12, length, align=align)

        r = self.layout.header.outside_m * 500
        y, base_z = self.header_y, self.frame_top
        for x in (1150.0, self.pump_xs[1] + 150):
            top = self.shaft_z - r - 10
            stand = Pos(x, y, base_z) * (Box(200, 200, 12, align=MIN) + tube(80, 80, top - base_z))
            self.add("Pipe support, suction header", "frame", stand + Pos(x, y, top) * Box(120, 200, 10, align=MIN))
        for x in (1450.0, 2300.0):
            top = discharge_z - r - 10
            post_y = 70.0  # base plate flush with the front of the frame
            stand = Pos(x, post_y, base_z) * (Box(140, 140, 12, align=MIN) + tube(80, 80, top - base_z))
            arm_len = y - post_y + 100
            arm = Pos(x, post_y - 40 + arm_len / 2, top - 40) * Rot(90, 0, 0) * tube(80, 80, arm_len, align=(Align.CENTER, Align.CENTER, Align.CENTER))
            self.add("Pipe support, discharge header", "frame", stand + arm + Pos(x, y, top) * Box(120, 200, 10, align=MIN))

    # Output -------------------------------------------------------------------------------------------
    def compound(self) -> Compound:
        children = []
        for name, group, shape in self.parts:
            shape.label = name
            shape.color = COLOURS[group]
            children.append(shape)
        return Compound(children=children, label="Chilled-water pump skid")

    def size_mm(self) -> tuple[float, float, float]:
        box = self.compound().bounding_box()
        return box.size.X, box.size.Y, box.size.Z


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "cad"
    out.mkdir(exist_ok=True)
    skid = Skid().build()
    model = skid.compound()
    export_step(model, out / "pump-skid.step")
    export_gltf(model, str(out / "pump-skid.glb"), binary=True, linear_deflection=0.5, angular_deflection=0.2)
    sx, sy, sz = skid.size_mm()
    print(f"{len(skid.parts)} parts, {sx:.0f} x {sy:.0f} x {sz:.0f} mm; pipe lengths {skid.pipe_lengths}")


if __name__ == "__main__":
    main()
