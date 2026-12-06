"""The design basis: every input in one place, each marked as sourced or assumed.

The cooling load comes from the office's HVAC design (../office-hvac-design): EnergyPlus zone loads for the same
six-storey Vancouver building, plus outdoor air, moisture and fan heat at its six air handlers.

The building is a design case, not a real project. A real job takes the load from a load calculation and the
equipment pressure drops from the selected chiller, coils and valves; here they are typical allowances.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Basis:
    # Building and load (assumed design case)
    location: str = "Vancouver, BC"
    floors: int = 6
    floor_height_m: float = 4.0
    cooling_load_kw: float = 269.3  # the six air handlers' coils together, from the HVAC design (about 77 tons)
    supply_c: float = 7.0
    return_c: float = 13.0

    # Pumping arrangement
    pumps: int = 2  # duty and standby, each for the full flow
    control: str = "variable primary flow, variable-speed pumps on differential pressure at the remote coil"

    # Equipment pressure drops at design flow, kPa (assumed allowances, to be replaced by selected equipment data)
    chiller_evaporator_kpa: float = 60.0
    coil_kpa: float = 45.0
    control_valve_kpa: float = 40.0
    air_separator_kpa: float = 7.0
    suction_strainer_kpa: float = 10.0  # clean Y-strainer; a real selection gives this from the manufacturer's curve

    # Pipe routes, metres one way (assumed layout)
    plant_route_m: float = 12.0  # skid to chiller and to the riser, in the plant room
    floor_route_m: float = 35.0  # riser to the air handler on the top floor
    pump_elevation_m: float = 0.5  # pump centreline above the basement floor
    highest_point_m: float = 26.0  # top of the level-6 coil above the basement floor

    # Pressurisation (assumed)
    top_pressure_kpa: float = 35.0  # gauge pressure kept at the highest point so air vents and nothing boils
    expansion_tank_at_pump_suction: bool = True

    # Operation and energy (assumed unless noted)
    operating_hours: float = 2500.0  # cooling hours a year for an office in a mild climate
    # Share of hours at 100, 75, 50 and 25 % load: the AHRI 550/590 IPLV weighting for chillers (sourced).
    load_weights: dict[float, float] = field(default_factory=lambda: {1.0: 0.01, 0.75: 0.42, 0.50: 0.45, 0.25: 0.12})
    chiller_minimum_flow: float = 0.40  # share of design flow the evaporator needs; a bypass keeps it above this
    electricity_price: float = 0.10  # $/kWh, illustrative

    # Pump and motor (assumed until a catalogue pump is selected)
    pump_efficiency_bep: float = 0.72
    duty_flow_share_of_bep: float = 0.95  # duty point just left of best efficiency, inside the preferred region
    shutoff_head_ratio: float = 1.25  # shut-off head / duty head, typical of an end-suction pump
    drive_efficiency: float = 0.97
    npsh_required_m: float = 5.0  # generous for this pump size; replaced by the catalogue NPSH3

    # Control: the differential pressure held at the farthest coil is reset down as the load falls, so its valve stays
    # nearly open (assumed). Modelled as the setpoint following the square of the flow, never below 40 % of its design value.
    setpoint_reset: bool = True
    setpoint_floor: float = 0.40

    @property
    def mean_c(self) -> float:
        return (self.supply_c + self.return_c) / 2

    @property
    def delta_t(self) -> float:
        return self.return_c - self.supply_c
