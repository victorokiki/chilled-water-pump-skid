"""The base frame in SolidWorks: a weldment of AISC C6x10.5 channels with lifting lugs, its drawing and a lifting check.

    python -m skid.solidworks       # Windows, with SolidWorks 2025 running

Writes the frame's dimensions from the 3D model to cad/solidworks/frame-params.txt, compiles the C# programs in
solidworks/ against SolidWorks' API (with the .NET Framework compiler that ships with Windows) and runs them against
the open SolidWorks. Each prints what it made; this checks the result against the model.
"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .model import CHANNEL, Skid

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "solidworks"
OUT = ROOT / "cad" / "solidworks"
BUILD = OUT / "build"
API = Path(r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist")
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
REFS = ["SolidWorks.Interop.sldworks.dll", "SolidWorks.Interop.swconst.dll", "SolidWorks.Interop.cosworks.dll"]


def frame_params(skid: Skid) -> dict[str, list[float]]:
    d, bf, tw, tf = CHANNEL
    lug = next(s.bounding_box() for n, _, s in skid.parts if n == "Lifting lug")
    cross = sorted({round(s.bounding_box().center().Y, 1) for n, _, s in skid.parts if n == "Base frame, cross channel"})
    return {
        "length": [skid.layout.frame_length_m * 1000], "width": [skid.layout.frame_width_m * 1000],
        "depth": [d], "flange": [51.6],  # SolidWorks' AISC library draws C6x10.5 with a 51.6 mm (2.03 in) flange
        "cross": cross,
        "lug": [lug.size.X, lug.size.Y, lug.size.Z, 70.0, 36.0, lug.center().Y],  # t, w, h, hole height, hole diameter, centre y
    }


# Lifting check. Assumed masses (no equipment has been selected): replace with certified weights when it is.
PUMP_PACKAGE_KG = 300.0  # each: end-suction pump, 5 hp motor, baseplate, coupling and guard
AIR_SEPARATOR_KG = 150.0  # empty
LIFT_FACTOR = 2.0  # on every load, for the jerk of a crane lift
STEEL = 7.85e-6  # kg/mm3
YIELD_MPA = 250.0  # ASTM A36
CLEAR_MM = 250.0  # stress "in the channel" is read at least this far from its ends, joints and lugs


def lift_loads(skid: Skid) -> dict[str, float]:
    """Mass carried by each channel, kg. Pipework, valves and supports come from the model's own volumes at the density of
    steel (the valve envelopes are mostly solid, so this overstates them); the suction side reaches the frame through the
    suction-header supports on the front cross channel, the discharge side through the discharge supports on the front
    channel. Each pump package rests on the two cross channels under its baseplate; the air separator on the front cross
    channel."""
    suction = discharge = 0.0
    for name, _, shape in skid.parts:
        equipment = (name.startswith(("Base frame", "Lifting lug", "Air separator, inline")) or ", end suction" in name
                     or " motor" in name or name.endswith(("baseplate", "coupling guard")))
        if equipment:
            continue
        lower = name.lower()
        if "suction" in lower or "inlet" in lower:
            suction += shape.volume * STEEL
        elif "discharge" in lower or "outlet" in lower:
            discharge += shape.volume * STEEL
        else:
            raise ValueError(f"no load path for {name}")
    cross = sorted({round(s.bounding_box().center().Y, 1) for n, _, s in skid.parts if n == "Base frame, cross channel"})
    return {
        f"load_cross_{cross[0]:g}": AIR_SEPARATOR_KG + suction,
        f"load_cross_{cross[1]:g}": PUMP_PACKAGE_KG,  # half of each of the two pump packages
        f"load_cross_{cross[2]:g}": PUMP_PACKAGE_KG,
        "load_front": discharge,
    }


def write_params(params: dict[str, list[float]], name: str = "frame-params.txt") -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    lines = ["# Written by python -m skid.solidworks from the 3D model: millimetres"]
    lines += [f"{k} {','.join(f'{v:g}' for v in vals)}" for k, vals in params.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def compile_program(name: str) -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    exe = BUILD / f"{name}.exe"
    refs = [f"-r:{API / r}" for r in REFS]
    subprocess.run([str(CSC), "-nologo", "-platform:x64", f"-out:{exe}", *refs, str(SRC / f"{name}.cs")], check=True)
    for r in REFS:  # the interop assemblies sit beside the program so it finds them
        target = BUILD / r
        if not target.exists():
            target.write_bytes((API / r).read_bytes())
    return exe


def run(name: str, *args: str) -> str:
    exe = compile_program(name)
    done = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=1800)
    print(done.stdout)
    if done.returncode != 0:
        raise RuntimeError(f"{name} failed:\n{done.stdout}\n{done.stderr}")
    return done.stdout


def check_frame(report: str, params: dict[str, list[float]]) -> None:
    """The weldment's bodies against the frame in the model: every channel and lug where the model has it."""
    bodies = [tuple(float(v) for v in m.group(2).split("|")) for m in re.finditer(r"^BODY (.*?)\|(.*)$", report, re.M)]
    L, W, d, bf = params["length"][0], params["width"][0], params["depth"][0], params["flange"][0]
    expected = [  # x0, x1, y0, y1, z0, z1
        (0, L, 0, bf, 0, d), (0, L, W - bf, W, 0, d), (0, bf, bf, W - bf, 0, d), (L - bf, L, bf, W - bf, 0, d),
        *[(bf, L - bf, yc - bf / 2, yc + bf / 2, 0, d) for yc in params["cross"]],
    ]
    t, w, h, _, _, cy = params["lug"]
    expected += [(x, x + t, y - w / 2, y + w / 2, d, d + h) for x in (0, L - t) for y in (cy, W - cy)]
    missing = [e for e in expected if not any(all(abs(a - b) < 0.6 for a, b in zip(e, body)) for body in bodies)]
    if missing or len(bodies) != len(expected):
        raise AssertionError(f"{len(bodies)} bodies made, {len(expected)} expected; not found: {missing}")
    print(f"frame checked: {len(bodies)} bodies where the model has them")


def main() -> None:
    skid = Skid().build()
    params = frame_params(skid)
    report = run("BaseFrame", str(write_params(params)), str(OUT))
    check_frame(report, params)
    run("Drawing", str(OUT / "base-frame.SLDPRT"), str(OUT))
    lift_check(skid, params)


def lift_check(skid: Skid, params: dict[str, list[float]]) -> dict:
    loads = lift_loads(skid)
    bf = params["flange"][0]
    lift = dict(params) | {"factor": [LIFT_FACTOR], "mesh": [20.0], "clear": [CLEAR_MM], "yield": [YIELD_MPA]}
    for key, kg in loads.items():  # where to push: the middle of that channel's top flange
        y = bf / 2 if key == "load_front" else float(key.rsplit("_", 1)[1])
        lift[key] = [y, kg]
    results = Path(tempfile.gettempdir()) / "pump-skid-lift-check"
    report = run("LiftCheck", str(OUT / "base-frame.SLDPRT"), str(write_params(lift, "lift-params.txt")), str(OUT), str(results))
    applied = float(re.search(r"APPLIED ([\d.]+) N", report).group(1))
    channels = {}
    for m in re.finditer(r"^CHANNEL (\S+)\|([\d.]+)\|([\d,.-]+)\|([\d.]+)\|([\d,.-]+)", report, re.M):
        channels[m.group(1)] = {"max_MPa": float(m.group(2)), "max_at_mm": [float(v) for v in m.group(3).split(",")],
                                "clear_of_joints_MPa": float(m.group(4)), "clear_at_mm": [float(v) for v in m.group(5).split(",")]}
    peak_at = re.search(r"^PEAK [\d.]+\|([\d,.-]+)", report, re.M)
    out = (results / "base-frame-lift-check-Lift on four lugs.OUT").read_text(errors="replace")
    reaction = float(re.search(r"Total React\.\s+\S+\s+(\S+)", out).group(1))
    disp = float(re.search(r"MAXIMUM RESULTANT DISPLACEMENT\s+NODE\s+\d+\s+MAX\.\s+(\S+)", out).group(1)) * 1000
    peak = re.search(r"MAXIMUM NODAL VON MISES STRESS.*?NODE\s+(\d+)\s+MAX\.\s+(\S+)", out, re.S)
    stress, peak_node = float(peak.group(2)) / 1e6, int(peak.group(1))
    if abs(reaction - applied) > 0.01 * applied:
        raise AssertionError(f"reactions {reaction:.0f} N do not balance the loads {applied:.0f} N")
    bmp = results / "lift-check-stress.bmp"
    if bmp.exists():
        Image.open(bmp).save(OUT / "lift-check-stress.png", optimize=True)
    result = {
        "loads_kg": {k: round(v, 1) for k, v in loads.items()},
        "assumed": {"pump_package_kg": PUMP_PACKAGE_KG, "air_separator_kg": AIR_SEPARATOR_KG, "lift_factor": LIFT_FACTOR},
        "applied_N": applied, "reaction_N": reaction,
        "channels": channels, "peak_von_mises_MPa": round(stress, 1), "peak_node": peak_node,
        "peak_at_mm": [float(v) for v in peak_at.group(1).split(",")] if peak_at else None,
        "max_displacement_mm": round(disp, 2), "yield_MPa": YIELD_MPA, "clear_mm": CLEAR_MM,
    }
    (OUT / "lift-check.json").write_text(json.dumps(result, indent=2) + chr(10), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
