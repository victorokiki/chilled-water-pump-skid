# Chilled-water pump skid

Design of a duty/standby pump skid for the chilled-water loop of a six-storey office building in Vancouver: pipe sizing, pump head, motor, suction margin and yearly energy, then a 3D model, drawings and a parts list.

> **A design case, not a built project.** The building is invented. The cooling load and the pressure drops of the chiller, coils and valves are typical allowances, not data from selected equipment. The pump curve is generic until a catalogue pump is chosen. Every assumption is in [`skid/basis.py`](skid/basis.py).

## Results so far

| | |
| --- | --- |
| Cooling load | 350 kW, 7 °C supply, 13 °C return |
| Design flow | 13.9 L/s (50 m³/h) |
| Pump head | 22.5 m (221 kPa), round the path to the top-floor air handler |
| Pipe sizes | 4 in mains and pump branches, 6 in skid headers, 2 in to each air handler |
| Motor | 7.5 hp (5.5 kW), never overloaded out to 120 % of design flow |
| Suction margin | 38 m of NPSH available, against an assumed 5 m required |
| Power at half flow | 29.8 % of design power. ASHRAE 90.1 asks for 30 % or less: a narrow pass, sensitive to the control setpoint |
| Yearly pump energy | 4,890 kWh with variable speed, 9,930 kWh at constant speed |

## How it works

- **Water properties** from IAPWS-IF97 ([`water.py`](skid/water.py)).
- **Pipe friction** by Darcy-Weisbach with the Colebrook equation; **fittings** by Crane TP-410's K = n·fT method; pipes sized for at most 400 Pa/m (ASHRAE Handbook, Fundamentals, ch. 22) and 3 m/s ([`pipes.py`](skid/pipes.py)).
- **Head** as the sum of losses round the index circuit, the skid's own losses with one pump running, and the equipment allowances ([`system.py`](skid/system.py)). The skid's sizes and lengths live in [`layout.py`](skid/layout.py), which the 3D model will also read.
- **Pump, motor, NPSH and energy** with the affinity laws, a constant differential pressure at the remote coil, the AHRI 550/590 load weighting and the chiller's minimum flow ([`pump.py`](skid/pump.py)).

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest
```

43 tests check the code against hand calculations, Crane's friction factors and the rules it claims to meet.

## Still to do

1. 3D model and general-arrangement drawing, from `layout.py`.
2. Renders.
3. Parts list and cost estimate.
4. Calculation report with the pump and system curves.
5. A catalogue pump selection to replace the generic curve.

## What it does not claim

- No code compliance beyond the checks shown: the ASHRAE 90.1 part-load rule is checked, but the motor size at which it applies depends on the edition the jurisdiction adopts, which is not checked here.
- No structural, seismic or vibration-isolation design of the frame.
