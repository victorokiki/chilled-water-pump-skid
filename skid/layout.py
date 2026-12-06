"""The skid's arrangement: pipe sizes and lengths. The hydraulic losses and the CAD model both read this, so they agree.

Two end-suction pumps side by side, each with its own valves, share a suction header and a discharge header.
Only one pump runs; the other stands by.
"""

from dataclasses import dataclass

from .pipes import Pipe


@dataclass(frozen=True)
class Layout:
    header: Pipe = Pipe(6.0)  # one size above the branches, skipping 5 in, which is rarely stocked
    branch: Pipe = Pipe(4.0)
    pump_suction: Pipe = Pipe(4.0)  # pump connections assumed until a catalogue pump is chosen
    pump_discharge: Pipe = Pipe(3.0)
    reducer_angle_deg: float = 30.0

    # Lengths of straight pipe in one pump's path, metres
    suction_header_m: float = 1.2  # inlet to the farther pump's branch
    suction_branch_m: float = 0.9
    discharge_branch_m: float = 1.1
    discharge_header_m: float = 1.2

    # Frame
    pump_spacing_m: float = 1.1  # centre to centre
    frame_length_m: float = 2.6
    frame_width_m: float = 2.2
