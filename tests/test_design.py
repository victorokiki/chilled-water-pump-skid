"""The system, the pump and the energy, checked against hand calculations and the rules they claim to meet."""

import pytest

from skid.basis import Basis
from skid.pump import HP_KW, constant_speed, curve, motor_efficiency, motor_hp, power_at_half_flow, suction, variable_speed, yearly_energy
from skid.system import all_losses, control_setpoint_kpa, design_flow_m3s, design_head_kpa, design_head_m, system_head_kpa
from skid.water import G, water

B = Basis()


def test_design_flow_by_hand():
    # 269.3 kW (the office's six coils) / (999.7 kg/m³ × 4.192 kJ/kg·K × 6 K) = 10.71 L/s
    assert design_flow_m3s(B) * 1000 == pytest.approx(10.71, abs=0.02)


def test_head_is_the_sum_of_the_losses():
    assert design_head_kpa(B) == pytest.approx(sum(loss.kpa for loss in all_losses(B)))
    assert design_head_m(B) == pytest.approx(design_head_kpa(B) * 1000 / (water(B.mean_c).density * G))


def test_every_loss_is_positive_and_the_head_is_plausible():
    assert all(loss.kpa > 0 for loss in all_losses(B))
    assert 150 < design_head_kpa(B) < 300  # a six-storey building with a chiller and coils


def test_system_curve_runs_from_the_setpoint_to_the_design_point():
    fixed = Basis(setpoint_reset=False)
    assert system_head_kpa(fixed, 0) == pytest.approx(control_setpoint_kpa(fixed))
    assert system_head_kpa(fixed, 1) == pytest.approx(design_head_kpa(fixed))


def test_setpoint_reset_follows_the_flow_down_to_its_floor():
    assert system_head_kpa(B, 1) == pytest.approx(design_head_kpa(B))
    assert system_head_kpa(B, 0) == pytest.approx(B.setpoint_floor * control_setpoint_kpa(B))
    for q in (0.4, 0.6, 0.8):
        assert system_head_kpa(B, q) < system_head_kpa(Basis(setpoint_reset=False), q)


def test_pump_curve_passes_through_the_duty_point():
    c, q = curve(B), design_flow_m3s(B)
    assert c.head_kpa(q) == pytest.approx(design_head_kpa(B))
    assert c.head_kpa(0) == pytest.approx(1.25 * design_head_kpa(B))
    assert c.efficiency(q) == pytest.approx(0.72 * 0.95 * (2 - 0.95))  # parabola at 95 % of best-efficiency flow


def test_affinity_laws():
    c, q = curve(B), design_flow_m3s(B)
    for n in (0.5, 0.8):
        assert c.head_kpa(q * n, n) == pytest.approx(c.head_kpa(q) * n**2)  # head scales with speed squared
        assert c.efficiency(q * n, n) == pytest.approx(c.efficiency(q))  # efficiency moves with the curve
        assert c.shaft_kw(q * n, n) == pytest.approx(c.shaft_kw(q) * n**3)  # power with speed cubed


def test_speed_found_gives_the_head_asked_for():
    c, q = curve(B), design_flow_m3s(B) * 0.6
    head = system_head_kpa(B, 0.6)
    assert c.head_kpa(q, c.speed_for(q, head)) == pytest.approx(head)


def test_motor_is_the_smallest_that_never_overloads():
    c, q = curve(B), design_flow_m3s(B)
    worst = max(c.shaft_kw(q * i / 100) for i in range(1, 121))
    hp = motor_hp(B)
    assert hp * HP_KW >= worst
    assert hp == 5 and 3 * HP_KW < worst


def test_hydraulic_power_by_hand():
    # Q × Δp = 0.01071 m³/s × 199.9 kPa = 2.14 kW; / 0.718 = 2.98 kW shaft; / (0.895 × 0.97) = 3.43 kW
    full = variable_speed(B, 1.0)
    assert motor_efficiency(B) == 0.895  # NEMA Premium, 5 hp 4-pole enclosed
    assert full.electrical_kw == pytest.approx(design_flow_m3s(B) * design_head_kpa(B) / full.efficiency / 0.895 / 0.97)
    assert full.electrical_kw == pytest.approx(3.43, abs=0.02)


def test_variable_speed_meets_the_ashrae_part_load_rule_with_setpoint_reset():
    assert power_at_half_flow(B) <= 0.30
    # Held at a fixed setpoint it does not: the remote pressure is too large a share of this smaller head
    assert power_at_half_flow(Basis(setpoint_reset=False)) > 0.30


def test_variable_speed_saves_at_every_part_load():
    for share in (0.4, 0.5, 0.75):
        assert variable_speed(B, share).electrical_kw < constant_speed(B, share).electrical_kw
        assert constant_speed(B, share).head_kpa > system_head_kpa(B, share)  # the valves throw the difference away


def test_suction_pressure_by_hand():
    # Expansion tank at the pump suction: ρg × (26 - 0.5) m + 35 kPa = 999.4 × 9.807 × 25.5 / 1000 + 35 = 284.9 kPa
    s = suction(B)
    assert s.pressure_kpa_gauge == pytest.approx(284.9, abs=0.3)
    assert s.margin_ratio > 2


def test_flow_never_drops_below_the_chillers_minimum():
    low = Basis(load_weights={0.25: 1.0})
    floor = Basis(load_weights={0.40: 1.0})
    assert yearly_energy(low).variable_kwh == pytest.approx(yearly_energy(floor).variable_kwh)


def test_yearly_energy_by_hand():
    e = yearly_energy(B)
    by_hand = sum(w * B.operating_hours * variable_speed(B, max(load, 0.4)).electrical_kw for load, w in B.load_weights.items())
    assert e.variable_kwh == pytest.approx(by_hand)
    assert e.saved_kwh > 0
