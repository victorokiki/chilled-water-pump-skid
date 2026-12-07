"""The skid's drawings in AutoCAD: a general arrangement (sheet 1) and the base frame's fabrication drawing (sheet 2).

    python -m skid.autocad          # needs AutoCAD 2027; about three minutes

Python projects the 3D model's plan, front, side and pictorial views at full size and sorts every projected line onto a
layer by the part it came from; it also counts the parts list from the model and works out where each balloon points.
That goes to cad/autocad/skid-views.dxf and skid-data.lsp. AutoCAD's core console then opens the views and runs
cad/autocad/draw.lsp, which does the drafting: layers, linetypes, text and dimension styles, dimensions, centre lines,
balloons, the title block (a block with attributes), the parts list and cut list, the base frame's views, section and
details, the two paper-space layouts with their scaled viewports, and the plots. The results are cad/pump-skid.dwg,
cad/pump-skid-drawings.pdf and a PNG of each sheet in docs/drawings/.
"""

import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import build123d as bd
import numpy as np
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.gp import gp_Ax2
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape
from PIL import Image
from scipy.spatial import cKDTree

from .basis import Basis
from .layout import Layout
from .model import CHANNEL, Skid
from .pump import motor_hp

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "cad" / "autocad"
DWG = ROOT / "cad" / "pump-skid.dwg"
PDF = ROOT / "cad" / "pump-skid-drawings.pdf"
PNG_DIR = ROOT / "docs" / "drawings"
CONSOLE_PATHS = [os.environ.get("ACCORECONSOLE", ""), r"D:\AutoCAD 2027\accoreconsole.exe",
                 r"C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe"]

SCALE = 25  # sheet 1, orthographic views
STEP = 2.0  # mm between points sampled along projected lines
GAP_UP, GAP_RIGHT = 790.0, 900.0  # model mm between the front elevation and the plan above it / the side view to its right
LAYERS = {  # colour group in the model -> layer
    "frame": "M-SKID-FRAM", "pipe": "M-SKID-PIPE", "valve": "M-SKID-VALV", "pump": "M-SKID-PUMP",
    "motor": "M-SKID-MOTR", "rubber": "M-SKID-FLEX", "vessel": "M-SKID-VESL",
}
# Steel: AISC C6x10.5 weighs 10.5 lb/ft; plate at 7850 kg/m3
CHANNEL_KG_PER_M = 10.5 * 0.45359237 / 0.3048
STEEL_KG_PER_MM3 = 7.85e-6


@dataclass(frozen=True)
class View:
    look_from: tuple
    look_up: tuple
    shift: tuple  # where the view's (u, v) origin goes in model space


@dataclass(frozen=True)
class Item:
    number: int
    description: str
    pattern: str | None  # part names counted for the quantity; None for a fixed quantity
    view: str  # view the balloon goes on
    instance: str  # name of the part it points to
    side: str  # where the balloon sits: above, below or right of the view
    qty: str | None = None
    nudge: float = 0.0  # model mm to move the balloon along its row, to keep its leader off a centre line


def views(skid: Skid) -> dict[str, View]:
    length, width, height = skid.size_mm()
    return {
        "FRONT": View((0, -1, 0), (0, 0, 1), (0.0, 0.0)),
        "PLAN": View((0, 0, 1), (0, 1, 0), (0.0, math.ceil(height / 10) * 10 + GAP_UP)),
        "SIDE": View((1, 0, 0), (0, 0, 1), (length + GAP_RIGHT, 0.0)),
        "ISO": View((1, -1.1, 0.9), (0, 0, 1), (12000.0, 0.0)),
    }


def items(basis: Basis, layout: Layout) -> list[Item]:
    h, b, d = layout.header.nps, layout.branch.nps, layout.pump_discharge.nps
    return [
        Item(1, f"PUMP, END SUCTION, {b:g} x {d:g} IN, BASEPLATE, COUPLING, GUARD", r"^Pump \d, end suction", "SIDE", "Pump 2, end suction", "below"),
        Item(2, f"MOTOR, {motor_hp(basis, layout):g} HP, 4-POLE (WITH ITEM 1)", r"^Pump \d motor", "PLAN", "Pump 1 motor", "above", nudge=-300.0),
        Item(3, f"AIR SEPARATOR, INLINE, {h:g} IN", r"^Air separator, inline", "FRONT", "Air separator, inline", "above"),
        Item(4, f"BUTTERFLY VALVE, LUG, GEAR OPERATOR, {b:g} IN", r"butterfly valve", "SIDE", "Pump 2 discharge butterfly valve", "right"),
        Item(5, f"Y-STRAINER, {b:g} IN", r"Y-strainer", "SIDE", "Pump 2 suction Y-strainer", "below"),
        Item(6, f"FLEXIBLE CONNECTOR, TWIN SPHERE, {b:g} IN", r"flexible connector$", "SIDE", "Pump 2 suction flexible connector", "below"),
        Item(7, f"CHECK VALVE, SPRING, {b:g} IN", r"check valve", "SIDE", "Pump 2 discharge check valve", "right"),
        Item(8, f"CONCENTRIC EXPANDER, {d:g} x {b:g} IN", r"expander", "SIDE", "Pump 2 discharge expander", "right"),
        Item(9, f"ELBOW, 90 DEG LONG RADIUS, {b:g} IN", r"discharge elbow", "SIDE", "Pump 2 discharge elbow", "right"),
        Item(10, f"SUCTION HEADER, {h:g} IN SCH 40", r"^Suction header$", "FRONT", "Suction header", "below"),
        Item(11, f"DISCHARGE HEADER, {h:g} IN SCH 40", r"^Discharge header$", "FRONT", "Discharge header", "above"),
        Item(12, f"BLIND FLANGE, {h:g} IN CLASS 150", r"blind flange", "FRONT", "Discharge header blind flange", "above"),
        Item(13, "BASE FRAME, C6 x 10.5 (SHEET 2)", None, "FRONT", "Base frame, front channel", "below", "1"),
        Item(14, "LIFTING LUG (SHEET 2)", r"^Lifting lug", "FRONT", "Lifting lug", "below"),
        Item(15, "PIPE SUPPORT, SUCTION HEADER", r"^Pipe support, suction", "FRONT", "Pipe support, suction header", "below"),
        Item(16, "PIPE SUPPORT, DISCHARGE HEADER", r"^Pipe support, discharge", "FRONT", "Pipe support, discharge header", "below"),
        Item(17, f"PIPE {b:g} IN SCH 40 AND WELD-NECK FLANGES CLASS 150", None, "SIDE", "Pump 2 discharge pipe to header", "above", "AS REQD"),
    ]


# Projection ---------------------------------------------------------------------------------------------------------


def project(shape, view: View) -> list[bd.Edge]:
    lines = bd.Drawing(shape, look_at=(0, 0, 0), look_from=view.look_from, look_up=view.look_up, with_hidden=False).visible_lines
    return [] if lines is None else list(lines.edges())


def samples(edge: bd.Edge, step: float) -> list[tuple[float, float]]:
    n = max(3, math.ceil(edge.length / step) + 1)
    return [(p.X, p.Y) for p in (edge.position_at(t) for t in np.linspace(0, 1, n))]


def segment_samples(edge: bd.Edge, step: float) -> list[tuple[float, float]]:
    """Points along one of the straight segments that mesh-based hidden-line removal gives (they have no 3D curve)."""
    ends = [(v.X, v.Y) for v in edge.vertices()]
    if len(ends) < 2:
        return ends
    (x0, y0), (x1, y1) = ends[0], ends[-1]
    n = max(2, math.ceil(math.hypot(x1 - x0, y1 - y0) / step) + 1)
    return [(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) for t in np.linspace(0, 1, n)]


def project_mesh(shape, view: View) -> list[bd.Edge]:
    """Visible lines by OCCT's mesh-based hidden-line removal: within a fraction of a millimetre of the exact lines,
    and far quicker, which is all that sorting lines by part needs."""
    BRepMesh_IncrementalMesh(shape.wrapped, 0.2, False, 0.2, True)
    algo = HLRBRep_PolyAlgo()
    algo.Load(shape.wrapped)
    direction = bd.Vector(view.look_from).normalized()
    across = bd.Vector(view.look_up).normalized().cross(direction)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(bd.Vector(0, 0, 0).to_pnt(), direction.to_dir(), across.to_dir())))
    algo.Update()
    lines = HLRBRep_PolyHLRToShape()
    lines.Update(algo)
    found = [c for c in (lines.VCompound(), lines.Rg1LineVCompound(), lines.OutLineVCompound()) if not c.IsNull()]
    return [e for c in found for e in bd.Compound(c).edges()]


def project_all(skid: Skid) -> dict[str, tuple[list[bd.Edge], list[int], dict[int, np.ndarray]]]:
    """Each view's visible lines, the part each line belongs to (-1 if none matched), and for each part sampled points on
    its lines that are visible in the whole view.

    Every part is also projected alone; a line of the whole view goes to the part whose own projection runs along it.
    """
    out = {}
    for key, view in views(skid).items():
        edges = project(skid.compound(), view)
        parts = []
        for i, (_, _, shape) in enumerate(skid.parts):
            pts = [p for e in project_mesh(shape, view) for p in segment_samples(e, STEP)]
            parts.append((i, np.array(pts or np.zeros((0, 2)))))
        points = np.concatenate([pts for _, pts in parts if len(pts)])
        owners = np.concatenate([np.full(len(pts), i) for i, pts in parts if len(pts)])
        tree = cKDTree(points)
        labels, visible = [], {}
        for e in edges:
            probe = np.array(samples(e, max(e.length / 6, 0.1))[1:-1])
            dist, idx = tree.query(probe)
            votes = owners[idx[dist < STEP * 0.6]]
            part = int(np.bincount(votes).argmax()) if len(votes) else -1
            labels.append(part)
            if part >= 0:
                visible.setdefault(part, []).extend(samples(e, 10.0))
        out[key] = (edges, labels, {k: np.array(v) for k, v in visible.items()})
    return out


# Balloons -----------------------------------------------------------------------------------------------------------


def anchor(points: np.ndarray, side: str) -> tuple[float, float]:
    """A visible point on the part, on the side facing its balloon."""
    lo, hi = points.min(axis=0), points.max(axis=0)
    centre, extent = (lo + hi) / 2, (hi - lo)
    toward = {"above": (0, 1), "below": (0, -1), "right": (1, 0)}[side]
    target = centre + np.array(toward) * extent * 0.3
    best = points[np.argmin(((points - target) ** 2).sum(axis=1))]
    return float(best[0]), float(best[1])


def spread(wanted: list[float], gap: float) -> list[float]:
    """Positions along a row, each at least `gap` from the next, moved as little as possible from where they want to be."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    placed = [wanted[i] for i in order]
    for _ in range(50):  # push apart, then pull each cluster back towards its wanted centre
        for k in range(1, len(placed)):
            placed[k] = max(placed[k], placed[k - 1] + gap)
        clusters, start = [], 0
        for k in range(1, len(placed) + 1):
            if k == len(placed) or placed[k] - placed[k - 1] > gap + 1e-6:
                clusters.append((start, k))
                start = k
        for a, b in clusters:
            shift = np.mean([wanted[order[k]] for k in range(a, b)]) - np.mean(placed[a:b])
            for k in range(a, b):
                placed[k] += shift
    out = [0.0] * len(wanted)
    for k, i in enumerate(order):
        out[i] = placed[k]
    return out


# Output -------------------------------------------------------------------------------------------------------------


def lisp_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def lisp(value) -> str:
    if isinstance(value, str):
        return lisp_str(value)
    if isinstance(value, bool):
        return "T" if value else "nil"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.3f}"
    return "(list " + " ".join(lisp(v) for v in value) + ")"


def export(skid: Skid) -> dict:
    basis, lay = skid.basis, skid.layout
    vs = views(skid)
    length, width, height = skid.size_mm()
    name_of = [name for name, _, _ in skid.parts]
    group_of = [group for _, group, _ in skid.parts]

    dxf = bd.ExportDXF(unit=bd.Unit.MM)
    for layer in [*LAYERS.values(), "M-SKID"]:
        dxf.add_layer(layer)
    extents, visible = {}, {}
    projected = project_all(skid)
    for key, view in vs.items():
        edges, labels, vis = projected[key]
        box = bd.Compound(edges).bounding_box()
        shift = view.shift if key != "ISO" else (view.shift[0] - box.min.X, -box.min.Y)
        extents[key] = (box.min.X + shift[0], box.min.Y + shift[1], box.max.X + shift[0], box.max.Y + shift[1])
        visible[key] = {i: pts + np.array(shift) for i, pts in vis.items()}
        by_layer: dict[str, list] = {}
        for e, part in zip(edges, labels):
            by_layer.setdefault(LAYERS[group_of[part]] if part >= 0 else "M-SKID", []).append(e)
        for layer, es in by_layer.items():
            dxf.add_shape(bd.Pos(*shift) * bd.Compound(es), layer=layer)
        print(f"{key}: {len(edges)} lines, {sum(1 for p in labels if p < 0)} not matched to a part")
    WORK.mkdir(parents=True, exist_ok=True)
    dxf.write(WORK / "skid-views.dxf")

    # Parts list and balloons
    rows, balloons = [], []
    for it in items(basis, lay):
        qty = it.qty or str(sum(1 for n in name_of if re.search(it.pattern, n)))
        rows.append((str(it.number), it.description, qty))
        exact = [k for k, n in enumerate(name_of) if n == it.instance]
        part = (exact or [k for k, n in enumerate(name_of) if n.startswith(it.instance)] or [None])[0]
        if part is None or part not in visible[it.view]:
            raise ValueError(f"item {it.number}: {it.instance} is not visible in the {it.view} view")
        balloons.append([it.number, it.view, it.side, *anchor(visible[it.view][part], it.side), it.nudge])
    gap, clear = 12 * SCALE, 14 * SCALE  # balloon spacing; distance of a row from its view
    for view, side in {(b[1], b[2]) for b in balloons}:
        group = [b for b in balloons if b[1] == view and b[2] == side]
        x0, y0, x1, y1 = extents[view]
        if side == "right":
            ys = spread([b[4] + b[5] for b in group], gap)
            for b, y in zip(group, ys):
                b[5:] = [x1 + clear, y]
        else:
            xs = spread([b[3] + b[5] for b in group], gap)
            row = y1 + clear if side == "above" else y0 - clear - 23 * SCALE  # below: under the two rows of dimensions
            for b, x in zip(group, xs):
                b[5:] = [x, row]

    # Key points for dimensions and centre lines, in model mm
    x1, x2 = skid.pump_xs
    pump_y = next(s.bounding_box().center().Y for n, _, s in skid.parts if n == "Pump 1 discharge riser")  # volute axis
    discharge_z = next(s.bounding_box().center().Z for n, _, s in skid.parts if n == "Discharge header")
    sep = next(s.bounding_box() for n, _, s in skid.parts if n == "Air separator, inline")
    plates = [s.bounding_box() for n, _, s in skid.parts if n.endswith("baseplate")]
    stands = [s.bounding_box() for n, _, s in skid.parts if n.startswith("Pipe support")]
    d, bf, tw, tf = CHANNEL
    cross = sorted({round(s.bounding_box().center().Y, 1) for n, _, s in skid.parts if n == "Base frame, cross channel"})
    lug = next(s.bounding_box() for n, _, s in skid.parts if n == "Lifting lug")
    end_len, cross_len = width - 2 * bf, length - 2 * bf
    lug_kg = (lug.size.Y * lug.size.Z - math.pi * 18**2) * lug.size.X * STEEL_KG_PER_MM3
    cuts = [
        ("C1", "LONG CHANNEL", "C6x10.5", length, 2),
        ("C2", "END CHANNEL", "C6x10.5", end_len, 2),
        ("C3", "CROSS CHANNEL", "C6x10.5", cross_len, len(cross)),
    ]
    cut_rows = [(m, desc, sec, f"{L:.0f}", str(n), f"{L / 1000 * CHANNEL_KG_PER_M:.1f}", f"{n * L / 1000 * CHANNEL_KG_PER_M:.1f}")
                for m, desc, sec, L, n in cuts]
    cut_rows.append(("L1", "LIFTING LUG", f"PL{lug.size.X:.0f}x{lug.size.Y:.0f}x{lug.size.Z:.0f}", "-", "4", f"{lug_kg:.1f}", f"{4 * lug_kg:.1f}"))
    total = sum(n * L / 1000 * CHANNEL_KG_PER_M for *_, L, n in cuts) + 4 * lug_kg

    data = {
        "L": length, "W": width, "H": height, "X1": x1, "X2": x2, "ZS": skid.shaft_z, "ZD": discharge_z,
        "HY": skid.header_y, "PY": pump_y, "SEPX": sep.center().X, "SEPTOP": sep.max.Z,
        "PLANDY": vs["PLAN"].shift[1], "SIDEDX": vs["SIDE"].shift[0], "SCALE": SCALE,
        "EXT": [list(extents[k]) for k in ("FRONT", "PLAN", "SIDE", "ISO")],
        "ISOSCALE": iso_scale(extents["ISO"]),
        "BALLOONS": balloons, "PARTS": rows,
        "CH": [d, bf, tw, tf], "CROSS": cross, "LUG": [lug.size.X, lug.size.Y, lug.size.Z, 70.0, 36.0, lug.center().Y],
        "PLATES": [[p.min.X, p.min.Y, p.max.X, p.max.Y] for p in plates],
        "STANDS": [[s.min.X, s.min.Y, s.max.X, s.max.Y] for s in stands],
        "CUTS": cut_rows, "MASS": f"{total:.0f}",
        "NOTES": notes(skid, height),
        "FILES": [str(DWG).replace("\\", "/"), str(WORK).replace("\\", "/")],
    }
    with open(WORK / "skid-data.lsp", "w", encoding="utf-8", newline="\r\n") as f:
        f.write(";; Written by python -m skid.autocad from the 3D model: do not edit.\n")
        for key, value in data.items():
            f.write(f"(setq *{key}* {lisp(value)})\n")
    return data


def iso_scale(ext) -> int:
    width, height = ext[2] - ext[0], ext[3] - ext[1]
    need = max(width / 118, height / 110)
    return int(math.ceil(need / 5) * 5)


def notes(skid: Skid, height: float) -> list[str]:
    from .system import design_flow_m3s, design_head_m

    basis, lay = skid.basis, skid.layout
    return [
        "1. DUTY/STANDBY CHILLED-WATER PUMP SKID: ONE PUMP RUNS, THE OTHER STANDS BY.",
        f"2. DESIGN POINT {design_flow_m3s(basis) * 1000:.1f} L/s AT {design_head_m(basis):.1f} m HEAD. "
        f"{motor_hp(basis, lay):g} hp MOTORS ON VARIABLE-SPEED DRIVES MOUNTED OFF THE SKID.",
        f"3. PIPE: SCHEDULE 40 CARBON STEEL, ASTM A53 B. HEADERS {lay.header.nps:g} IN, BRANCHES {lay.branch.nps:g} IN. "
        "FLANGES ASME B16.5 CLASS 150.",
        "4. PUMPS, MOTORS, VALVES AND AIR SEPARATOR ARE SIZE ENVELOPES: CONFIRM AGAINST THE SELECTED EQUIPMENT'S "
        "CERTIFIED DRAWINGS BEFORE FABRICATION.",
        "5. DIMENSIONS IN MILLIMETRES. HEIGHTS FROM THE UNDERSIDE OF THE BASE FRAME. CL = CENTRE LINE.",
        "6. THE FRAME, LUGS AND SUPPORTS HAVE NOT BEEN DESIGNED FOR LIFTING, SEISMIC OR VIBRATION LOADS.",
        "7. DESIGN CASE ONLY: NOT FOR CONSTRUCTION.",
        "8. VIEW OUTLINES PROJECTED FROM THE 3D MODEL CAD/PUMP-SKID.STEP; DRAFTED IN AUTOCAD.",
    ]


# AutoCAD ------------------------------------------------------------------------------------------------------------


def console() -> str:
    for path in CONSOLE_PATHS:
        if path and Path(path).exists():
            return path
    raise FileNotFoundError("AutoCAD's accoreconsole.exe not found; set ACCORECONSOLE to its path")


def run_console(drawing: Path, script: Path, log: Path) -> str:
    """Run a script on a drawing in AutoCAD's core console; returns what it printed, also kept in `log`."""
    if " " in str(WORK):
        raise ValueError(f"the folder {WORK} has a space in its path, which AutoCAD's -PUBLISH cannot take")
    with open(log, "wb") as out:
        subprocess.run([console(), "/i", str(drawing), "/s", str(script), "/l", "en-US"],
                       cwd=WORK, stdout=out, stderr=subprocess.STDOUT, timeout=900, check=False)
    text = log.read_bytes().replace(b"\0", b"").decode("utf-8", "replace")
    log.write_text(text, encoding="utf-8")
    return text


def run_autocad() -> None:
    work = str(WORK).replace("\\", "/")
    sheets = [("GA", "sheet-1-general-arrangement"), ("FRAME", "sheet-2-base-frame")]
    for f in [DWG, PDF, *[WORK / f"{s}.png" for _, s in sheets]]:
        f.unlink(missing_ok=True)
    script = [
        '(setvar "SECURELOAD" 0)',
        f'(load "{work}/skid-data.lsp")',
        f'(load "{work}/draw.lsp")',
        "(skid-drawings)",
        "_.QUIT _Y",
        "",
    ]
    (WORK / "build.scr").write_text("\r\n".join(script), encoding="utf-8")
    text = run_console(WORK / "skid-views.dxf", WORK / "build.scr", WORK / "console.log")
    if not DWG.exists() or "SKID-DRAWINGS-DONE" not in text:
        raise RuntimeError(f"AutoCAD did not finish; see {WORK / 'console.log'}")

    # Both sheets in one PDF, by AutoCAD's PUBLISH with each layout's page setup (saved when draw.lsp plotted it)
    dsd = "[DWF6Version]\nVer=1\n[DWF6MinorVersion]\nMinorVer=1\n"
    for layout, _ in sheets:
        dsd += (f"[DWF6Sheet:pump-skid-{layout}]\nDWG={DWG}\nLayout={layout}\nSetup=\nOriginalSheetPath={DWG}\n"
                "Has Plot Port=0\nHas3DDWF=0\n")
    dsd += (f"[Target]\nType=6\nDWF={PDF}\nOUT={PDF.parent}\\\nPWD=\n[PdfOptions]\nIncludeHyperlinks=TRUE\n"
            "CreateBookmarks=TRUE\nCaptureFontsInDrawing=TRUE\nConvertTextToGeometry=FALSE\nVectorResolution=1200\n"
            "RasterResolution=400\n[SheetSet Properties]\nIsSheetSet=FALSE\nIsHomogeneous=FALSE\nSheetSet Name=\n"
            "NoOfCopies=1\nPlotStampOn=FALSE\nViewFile=FALSE\nJobID=0\nSelectionSetName=\nAcadProfile=\nCategoryName=\n"
            "LogFilePath=\nIncludeLayer=FALSE\nLineMerge=FALSE\nCurrentPrecision=\nPromptForDwfName=FALSE\n"
            "PwdProtectPublishedDWF=FALSE\nPromptForPwd=FALSE\nRepublishingMarkups=FALSE\nPublishSheetSetMetadata=FALSE\n"
            "PublishSheetMetadata=FALSE\n3DDWFOptions=0 0\n")
    (WORK / "sheets.dsd").write_text(dsd, encoding="utf-8")
    # Called from LISP, so no stray Enter repeats the command. It refuses a quoted path, hence no spaces in WORK.
    dsd_path = str(WORK / "sheets.dsd").replace("\\", "/")
    (WORK / "publish.scr").write_text(f'(setvar "BACKGROUNDPLOT" 0)\r\n(command "_.-PUBLISH" "{dsd_path}")\r\n_.QUIT\r\n_Y\r\n',
                                      encoding="utf-8")
    run_console(DWG, WORK / "publish.scr", WORK / "publish.log")
    if not PDF.exists():
        raise RuntimeError(f"PUBLISH wrote no PDF; see {WORK / 'publish.log'}")

    PNG_DIR.mkdir(parents=True, exist_ok=True)
    for _, stem in sheets:  # trim the white margin AutoCAD leaves when fitting A3 onto the PNG
        img = Image.open(WORK / f"{stem}.png").convert("RGB")
        dark = np.array(img).min(axis=2) < 250
        ys, xs = np.where(dark)
        pad = 24
        img = img.crop((xs.min() - pad, ys.min() - pad, xs.max() + 1 + pad, ys.max() + 1 + pad))
        img.save(PNG_DIR / f"{stem}.png", optimize=True)


def main() -> None:
    skid = Skid().build()
    export(skid)
    run_autocad()
    print("wrote", DWG.relative_to(ROOT), PDF.relative_to(ROOT), "and", PNG_DIR.relative_to(ROOT))


if __name__ == "__main__":
    main()
