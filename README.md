# Chilled-water pump skid

Design of a duty/standby pump skid for the chilled-water loop of a six-storey office building in Vancouver: pipe sizing, pump head, motor, suction margin and yearly energy, then a 3D model, drawings and a parts list.

> **A design case, not a built project.** The building is invented. Its cooling load is calculated in the building's [HVAC design](https://github.com/victorokiki/office-hvac-design); the pressure drops of the chiller, coils and valves are typical allowances, not data from selected equipment. The pump curve is generic until a catalogue pump is chosen, and the pumps, motors and valves in the model are envelopes of the right size, not a maker's design. Every assumption is in [`skid/basis.py`](skid/basis.py).

![The skid from the front: air separator, suction header, two pumps and the discharge header](cad/render-iso.png)

![Sheet 1 of the AutoCAD drawings: general arrangement with plan, elevations, pictorial view and parts list](docs/drawings/sheet-1-general-arrangement.png)

## Results

| | |
| --- | --- |
| Cooling load | 269 kW, 7 °C supply, 13 °C return: the six air handlers' coils, from the HVAC design (it was an assumed 350 kW before that design existed) |
| Design flow | 10.7 L/s (38.5 m³/h) |
| Pump head | 20.4 m (200 kPa), round the path to the top-floor air handler |
| Pipe sizes | 4 in mains and pump branches, 6 in skid headers, 2 in to each air handler |
| Motor | 5 hp (3.7 kW), never overloaded out to 120 % of design flow |
| Suction margin | 38 m of NPSH available, against an assumed 5 m required |
| Power at half flow | 15.9 % of design power with the remote pressure setpoint reset down as the load falls (assumed), against the 30 % ASHRAE 90.1 asks for. Held at a fixed setpoint it would be 31.9 %, and fail |
| Yearly pump energy | 2,340 kWh with the setpoint reset, 3,650 kWh at a fixed setpoint, 7,090 kWh at constant speed |
| Skid | 2.6 × 2.4 m on a C6 channel frame, 1.81 m high; 22 kPa of the head is lost inside it |
| Cost to build | About CA$70,000 in a shop (likely CA$47,000 to CA$88,000), before tax; the two pump packages are half the materials. A planning estimate from retail prices, not a quote |

## How it works

- **Water properties** from IAPWS-IF97 ([`water.py`](skid/water.py)).
- **Pipe friction** by Darcy-Weisbach with the Colebrook equation; **fittings** by Crane TP-410's K = n·fT method; pipes sized for at most 400 Pa/m (ASHRAE Handbook, Fundamentals, ch. 22) and 3 m/s ([`pipes.py`](skid/pipes.py)).
- **Head** as the sum of losses round the index circuit, the skid's own losses with one pump running, and the equipment allowances ([`system.py`](skid/system.py)). The skid's sizes and lengths live in [`layout.py`](skid/layout.py), which the 3D model also reads; a test keeps the pipe lengths in the hydraulics equal to those measured on the model.
- **Pump, motor, NPSH and energy** with the affinity laws, the differential pressure at the remote coil (fixed, or reset with the square of the flow down to 40 % of its design value), NEMA Premium motor efficiencies, the AHRI 550/590 load weighting and the chiller's minimum flow ([`pump.py`](skid/pump.py)).
- **3D model** in build123d ([`model.py`](skid/model.py)): 60 named parts, ASME B16.5 Class 150 flanges, an inline air separator, Y-strainers, rubber connectors, spring check valves and gear-operated butterfly valves. A test checks that no two parts run into each other.
- **Drawings in AutoCAD** ([`autocad.py`](skid/autocad.py), [`draw.lsp`](cad/autocad/draw.lsp)): two A3 sheets in one DWG. Sheet 1 is the general arrangement at 1:25, with plan, elevations, a pictorial view, a parts list counted from the model and balloons pointing at the parts; sheet 2 is the base frame's fabrication drawing, with a section, details at 1:5 and a cut list. Python projects the model's views and sorts each line onto a layer by the part it came from; an AutoLISP script run by AutoCAD's core console does the drafting: layers and linetypes, dimension styles, dimensions, centre lines, a title block with attributes, hatching, paper-space layouts with scaled viewports, and the plots.
- **The base frame in SolidWorks** ([`solidworks.py`](skid/solidworks.py), [`solidworks/`](solidworks)): a weldment of AISC C6x10.5 channels from SolidWorks' own profile library, with its lifting lugs, built through the SolidWorks API from the model's dimensions. A check confirms that every body sits where the 3D model has it; SolidWorks' cut list gives the same lengths as the AutoCAD one, and the frame weighs 274.7 kg. Its drawing has plan, front and right views at 1:20, a pictorial view with balloons and the weldment cut list.
- **A lifting check in SolidWorks Simulation**: the frame hanging from its four lugs, the shackle holes pinned, carrying its own weight and the equipment's with every load doubled for the lift. See [Lifting check](#lifting-check).
- **A first general-arrangement drawing** made without AutoCAD, projected from the model with build123d ([`drawing.py`](skid/drawing.py)).
- **Parts list and cost estimate** taken from the model ([`bom.py`](skid/bom.py)): counts, pipe lengths and steel weights come from its parts; prices are dated retail listings with their sources, or marked as assumptions; shop hours are assumptions at a rate built from the BC median pipefitter wage.

## Files

| File | What it is |
| --- | --- |
| [`cad/pump-skid.step`](cad/pump-skid.step) | The 3D model, for SolidWorks, Inventor, FreeCAD or any CAD program |
| [`cad/pump-skid.dwg`](cad/pump-skid.dwg) | The AutoCAD drawing: layouts GA (sheet 1) and FRAME (sheet 2) |
| [`cad/pump-skid-drawings.pdf`](cad/pump-skid-drawings.pdf) | Both sheets as a PDF; [sheet 1](docs/drawings/sheet-1-general-arrangement.png) and [sheet 2](docs/drawings/sheet-2-base-frame.png) as images |
| [`cad/solidworks/base-frame.SLDPRT`](cad/solidworks/base-frame.SLDPRT), [`.SLDDRW`](cad/solidworks/base-frame.SLDDRW) | The base frame in SolidWorks, and its drawing ([PDF](cad/solidworks/base-frame-drawing.pdf)) |
| [`cad/solidworks/base-frame-lift-check.SLDPRT`](cad/solidworks/base-frame-lift-check.SLDPRT), [`lift-check.json`](cad/solidworks/lift-check.json) | The lifting check: the study, and its results |
| [`cad/general-arrangement.svg`](cad/general-arrangement.svg), [`.dxf`](cad/general-arrangement.dxf) | The first drawing, made without AutoCAD |
| [`cad/pump-skid.glb`](cad/pump-skid.glb) | The model with colours, for rendering and web viewers |
| [`cad/render-iso.png`](cad/render-iso.png), [`render-rear.png`](cad/render-rear.png) | Renders from Blender ([`cad/render.py`](cad/render.py)) |
| [`docs/parts-list.md`](docs/parts-list.md), [`cad/parts-list.csv`](cad/parts-list.csv) | Parts list, also as a spreadsheet |
| [`docs/cost-estimate.md`](docs/cost-estimate.md) | Cost estimate with every price's source |

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev,cad]"      # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest
.venv/bin/python -m skid.model             # STEP and glTF, a few seconds
.venv/bin/python -m skid.drawing           # SVG and DXF, about 90 seconds
.venv/bin/python -m skid.autocad           # DWG, PDF and PNGs; Windows with AutoCAD 2027, a few minutes
.venv/bin/python -m skid.solidworks        # frame, drawing and lifting check; Windows with SolidWorks 2025 open, about 10 minutes
.venv/bin/python -m skid.bom               # parts list and cost estimate
blender --background --factory-startup --python cad/render.py -- iso 128
```

64 tests check the code against hand calculations, Crane's friction factors and the rules it claims to meet, the model against itself and the hydraulics, and the parts lists against the model.

## Lifting check

SolidWorks Simulation, static, on the frame as solid bodies (about 660,000 elements). The frame hangs from pins in its four lug holes and carries:

| Load | Mass | Source |
| --- | --- | --- |
| The frame itself | 275 kg | the SolidWorks model |
| Two pump packages (pump, 5 hp motor, baseplate, guard) | 300 kg each | assumed, until a pump is selected |
| Air separator, empty | 150 kg | assumed |
| Suction pipework, valves and supports | 283 kg | the 3D model's volumes as steel (overstates the solid valve envelopes) |
| Discharge pipework, valves and supports | 447 kg | the same |

Every load is doubled for the jerk of a crane lift, and each channel's share is spread evenly along its top flange.

- **The model balances:** the reactions at the four lugs add up to 34,410 N, the loads to 34,409 N.
- **The channels are lightly stressed:** more than 250 mm from any joint or lug, the largest von Mises stress in a channel is 44 MPa (front channel) and 34 to 43 MPa in the cross channels, against 250 MPa yield for A36. The frame sags 2.8 mm at most.
- **The joints are not:** stress rises to 150 to 210 MPa at the ends of the cross channels, 260 MPa at a front corner, and about 600 MPa on the end channels' flanges where the front cross channel meets them. Those are sharp corners with no weld, so the numbers would grow with a finer mesh and are not a strength. What they show is real: the cross channels are joined to the end channels' flange tips, so their load enters through the flanges, not the web. The joint needs detailing before the frame could be designed.

Not checked: welds, the lugs' own strength against a code (ASME BTH-1), sling angles (the lift is taken as vertical), and the frame on its foundation.

## Still to do

1. Calculation report with the pump and system curves.
2. A catalogue pump selection to replace the generic curve, then the pump's certified dimensions and a distributor price.
3. Pressure gauges, drain and vent valves on the model, and in the parts list.
4. Join the cross channels to the end channels' webs (end plates, or the end channels turned toes-out) and rerun the lifting check.

## What it does not claim

- No code compliance beyond the checks shown: the ASHRAE 90.1 part-load rule is checked, but the motor size at which it applies depends on the edition the jurisdiction adopts, which is not checked here.
- No structural, seismic or vibration-isolation design of the frame.
- The check valves are drawn as spring checks but costed in the hydraulics as swing checks, which lose more: a conservative stand-in until one is selected.
- The variable-speed drives are assumed to be wall-mounted near the skid, so they are not on it.

## Licence

Code: MIT, see [LICENSE](LICENSE).
