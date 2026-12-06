"""Pipe friction and fittings, checked against hand calculations and Crane TP-410's tables."""

from math import log10, pi

import pytest

from skid.pipes import ROUGHNESS_M, SCH40, Pipe, friction_factor, reducer_k, size_pipe
from skid.water import water

W = water(10.0)


def test_water_at_10_c_matches_steam_tables():
    assert W.density == pytest.approx(999.7, abs=0.2)
    assert W.cp == pytest.approx(4.19, abs=0.01)
    assert W.viscosity == pytest.approx(1.306e-3, rel=0.01)
    assert water(13.0).vapour_pressure == pytest.approx(1.50, abs=0.02)


def test_schedule_40_inside_diameters():
    assert Pipe(4.0).inside_m * 1000 == pytest.approx(102.26, abs=0.01)
    assert Pipe(2.0).inside_m * 1000 == pytest.approx(52.48, abs=0.01)
    assert Pipe(6.0).inside_m * 1000 == pytest.approx(154.08, abs=0.01)


@pytest.mark.parametrize(("nps", "crane"), [(2.0, 0.019), (3.0, 0.018), (4.0, 0.017), (6.0, 0.015), (8.0, 0.014)])
def test_fully_turbulent_friction_factor_matches_crane(nps, crane):
    assert Pipe(nps).f_turbulent == pytest.approx(crane, abs=0.001)


def test_laminar_flow_uses_64_over_re():
    assert friction_factor(1000, 0.001) == pytest.approx(0.064)


@pytest.mark.parametrize("re", [1e4, 1e5, 1e6, 1e7])
@pytest.mark.parametrize("rough", [1e-5, 4.5e-4, 1e-3, 1e-2])
def test_friction_factor_solves_colebrook(re, rough):
    f = friction_factor(re, rough)
    assert 1 / f**0.5 == pytest.approx(-2 * log10(rough / 3.7 + 2.51 / (re * f**0.5)), rel=1e-9)
    swamee_jain = 0.25 / log10(rough / 3.7 + 5.74 / re**0.9) ** 2  # an explicit approximation, within about 3 %
    assert f == pytest.approx(swamee_jain, rel=0.03)


def test_friction_in_4_inch_pipe_at_design_flow_by_hand():
    # Q = 13.91 L/s, D = 0.10226 m: A = 8.213e-3 m², v = 1.694 m/s, Re = 999.7 × 1.694 × 0.10226 / 1.306e-3 = 1.33e5.
    # ε/D = 0.046 / 102.26 = 4.50e-4. Swamee-Jain: f = 0.25 / log10(1.216e-4 + 1.405e-4)² = 0.01949.
    # Δp/L = f / D × ρv²/2 = 0.01949 / 0.10226 × 1434 = 273 Pa/m.
    assert Pipe(4.0).pressure_drop_per_m(0.01391, W.density, W.viscosity) == pytest.approx(273, rel=0.02)


def test_expander_by_hand():
    # 3 in to 4 in, 30° included angle: β = 77.93 / 102.26 = 0.762; K = 2.6 × sin 15° × (1 - β²)² = 0.118.
    assert reducer_k(Pipe(3.0), Pipe(4.0), 30, expanding=True) == pytest.approx(0.118, abs=0.002)


def test_sizing_picks_the_smallest_pipe_within_the_limits():
    for flow in (0.0023, 0.00696, 0.01391, 0.03):
        pipe = size_pipe(flow, W.density, W.viscosity)
        assert pipe.pressure_drop_per_m(flow, W.density, W.viscosity) <= 400 and pipe.velocity(flow) <= 3.0
        smaller = [n for n in SCH40 if n < pipe.nps]
        if smaller:
            below = Pipe(smaller[-1])
            assert below.pressure_drop_per_m(flow, W.density, W.viscosity) > 400 or below.velocity(flow) > 3.0


def test_design_sizes():
    assert size_pipe(0.01391, W.density, W.viscosity).nps == 4.0
    assert size_pipe(0.01391 / 6, W.density, W.viscosity).nps == 2.0


def test_area_and_roughness_are_consistent():
    p = Pipe(4.0)
    assert p.area_m2 == pytest.approx(pi * 0.10226**2 / 4, rel=1e-4)
    assert ROUGHNESS_M == 0.046e-3
