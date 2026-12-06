"""General-arrangement drawing on A3: plan, front and side elevations at 1:25, an isometric view and notes.

Run `python -m skid.drawing` to write cad/general-arrangement.svg and .dxf. Views are projected from the 3D model,
so they change when the model does.
"""

from pathlib import Path

import build123d as bd
from build123d import Align, Edge, PageSize, Polyline, Pos, Text, Vector, scale

from .basis import Basis
from .layout import Layout
from .model import Skid
from .pump import motor_hp
from .system import design_flow_m3s, design_head_m

SCALE = 25  # 1:25
TEXT = 3.0  # mm on the sheet
VIEWS = {
    # name: (look from, look up, sheet centre, axes (u, v) of the model shown across and up)
    "PLAN": ((0, 0, 1), (0, 1, 0), (-120, 70), ("X", "Y")),
    "FRONT ELEVATION": ((0, -1, 0), (0, 0, 1), (-120, -28), ("X", "Z")),
    "SIDE ELEVATION": ((1, 0, 0), (0, 0, 1), (-10, -28), ("Y", "Z")),
}


class Sheet:
    def __init__(self):
        self.lines: list = []  # view outlines
        self.thin: list = []  # dimensions and leaders
        self.text: list = []  # filled text and arrowheads
        self.frames: dict[str, tuple[Vector, Vector]] = {}  # view name -> (model centre (u, v), sheet centre)

    def to_sheet(self, view: str, u: float, v: float) -> Vector:
        mid, centre = self.frames[view]
        return Vector(centre.X + (u - mid.X) / SCALE, centre.Y + (v - mid.Y) / SCALE)

    def add_view(self, name: str, shape, look_from, look_up, centre, label_at: str = "below") -> None:
        lines = bd.Drawing(shape, look_at=(0, 0, 0), look_from=look_from, look_up=look_up, with_hidden=False).visible_lines
        box = lines.bounding_box()
        mid = Vector((box.min.X + box.max.X) / 2, (box.min.Y + box.max.Y) / 2)
        self.frames[name] = (mid, Vector(*centre))
        self.lines.append(Pos(centre[0] - mid.X / SCALE, centre[1] - mid.Y / SCALE) * scale(lines, 1 / SCALE))
        half_w, half_h = (box.max.X - box.min.X) / SCALE / 2, (box.max.Y - box.min.Y) / SCALE / 2
        if label_at == "below":
            self.label(name, centre[0], centre[1] - half_h - 5, Align.CENTER)
        else:  # left-aligned below, clear of the title block
            self.label(name, centre[0] - half_w, centre[1] - half_h - 5, Align.MIN)

    def label(self, words: str, x: float, y: float, align=Align.CENTER, size: float = TEXT * 1.2) -> None:
        self.text.append(Pos(x, y) * Text(words, size, align=(align, Align.CENTER)))

    def dimension(self, view: str, a: tuple[float, float], b: tuple[float, float], offset_mm: float, label: str | None = None) -> None:
        """A linear dimension between two model points (u, v) in a view, drawn `offset_mm` (model mm) to one side."""
        p, q = self.to_sheet(view, *a), self.to_sheet(view, *b)
        along = (q - p).normalized()
        side = Vector(-along.Y, along.X) * (offset_mm / SCALE)
        gap, over = side.normalized() * 1.0, side.normalized() * 1.5
        p2, q2 = p + side, q + side
        self.thin += [Edge.make_line(p + gap, p2 + over), Edge.make_line(q + gap, q2 + over), Edge.make_line(p2, q2)]
        for tip, direction in ((p2, along), (q2, -along)):
            wing = Vector(-direction.Y, direction.X) * 0.6
            self.text.append(bd.make_face(Polyline(tip, tip + direction * 2.5 + wing, tip + direction * 2.5 - wing, close=True)))
        words = label or f"{(Vector(*b) - Vector(*a)).length:.0f}"
        middle = (p2 + q2) / 2 + side.normalized() * 2.2
        angle = 90 if abs(along.Y) > abs(along.X) else 0
        self.text.append(Pos(middle.X, middle.Y) * Text(words, TEXT, rotation=angle, align=(Align.CENTER, Align.CENTER)))


def build_sheet(skid: Skid | None = None) -> tuple[Sheet, bd.TechnicalDrawing]:
    skid = skid or Skid().build()
    model = skid.compound()
    lay, basis = Layout(), Basis()
    sheet = Sheet()
    for name, (look_from, look_up, centre, _) in VIEWS.items():
        sheet.add_view(name, model, look_from, look_up, centre, "left" if name == "SIDE ELEVATION" else "below")

    iso = bd.Drawing(model, look_at=(0, 0, 0), look_from=(1, -1.1, 0.9), look_up=(0, 0, 1), with_hidden=False).visible_lines
    box = iso.bounding_box()
    iso_scale = 32
    sheet.lines.append(Pos(118 - (box.min.X + box.max.X) / 2 / iso_scale, 78 - (box.min.Y + box.max.Y) / 2 / iso_scale) * scale(iso, 1 / iso_scale))
    sheet.label("ISOMETRIC (NOT TO SCALE)", 118, 78 - (box.max.Y - box.min.Y) / iso_scale / 2 - 5)

    length, width = lay.frame_length_m * 1000, lay.frame_width_m * 1000
    x1, x2 = skid.pump_xs
    height = skid.size_mm()[2]
    discharge_z = max(z for name, _, s in skid.parts if name == "Discharge header" for z in (s.bounding_box().center().Z,))
    sheet.dimension("FRONT ELEVATION", (0, 0), (length, 0), -250)
    sheet.dimension("FRONT ELEVATION", (0, 0), (0, height), 300)
    sheet.dimension("PLAN", (0, 0), (0, width), 300)
    sheet.dimension("PLAN", (x1, width), (x2, width), 200)
    sheet.dimension("SIDE ELEVATION", (width, 0), (width, skid.shaft_z), -250, f"{skid.shaft_z:.0f} CL SUCTION")
    sheet.dimension("SIDE ELEVATION", (width, 0), (width, discharge_z), -700, f"{discharge_z:.0f} CL DISCHARGE")

    notes = [
        "NOTES",
        "1. Duty/standby chilled-water pump skid: one pump runs,",
        "    the other stands by.",
        f"2. Design point {design_flow_m3s(basis) * 1000:.1f} L/s at {design_head_m(basis):.1f} m. {motor_hp(basis):g} hp motors",
        "    on variable-speed drives, mounted off the skid.",
        f"3. Pipe: Schedule 40 carbon steel. Headers {lay.header.label},",
        f"    branches {lay.branch.label}. Flanges ASME B16.5 Class 150.",
        "4. Base frame: C6x10.5 channel, four lifting lugs.",
        "5. Pumps, motors, valves and air separator are envelopes:",
        "    confirm against the selected equipment's drawings.",
        "6. Dimensions in mm, heights from the underside of the frame.",
        "7. Design case only: not for construction.",
    ]
    for i, line in enumerate(notes):
        sheet.label(line, 78, 6 - i * 5.0, Align.MIN, TEXT * (1.25 if i == 0 else 1.0))

    border = bd.TechnicalDrawing(
        designed_by="Victor Okiki",
        page_size=PageSize.A3,
        title="Chilled-water pump skid",
        sub_title="General arrangement",
        drawing_number="CWPS-GA-001",
        sheet_number=1,
        drawing_scale=SCALE,
        nominal_text_size=6,
        line_width=0.35,
    )
    return sheet, border


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "cad"
    out.mkdir(exist_ok=True)
    sheet, border = build_sheet()

    svg = bd.ExportSVG(scale=1.0, margin=5, line_weight=0.35)
    svg.add_layer("border", fill_color=(0, 0, 0), line_weight=0.1)
    svg.add_layer("views", line_weight=0.3)
    svg.add_layer("dimensions", line_weight=0.15)
    svg.add_layer("text", fill_color=(0, 0, 0), line_weight=0.05)
    svg.add_shape(border, layer="border")
    for shape in sheet.lines:
        svg.add_shape(shape, layer="views")
    svg.add_shape(sheet.thin, layer="dimensions")
    svg.add_shape(sheet.text, layer="text")
    svg.write(out / "general-arrangement.svg")

    dxf = bd.ExportDXF()
    for layer in ("border", "views", "dimensions", "text"):
        dxf.add_layer(layer)
    dxf.add_shape(border, layer="border")
    for shape in sheet.lines:
        dxf.add_shape(shape, layer="views")
    dxf.add_shape(sheet.thin, layer="dimensions")
    dxf.add_shape(sheet.text, layer="text")
    dxf.write(out / "general-arrangement.dxf")
    print("wrote", out / "general-arrangement.svg", "and .dxf")


if __name__ == "__main__":
    main()
