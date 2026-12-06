"""Parts list and cost estimate: quantities match the model, and the money adds up."""

import math

import pytest

pytest.importorskip("build123d")

from skid.bom import CATALOGUE, CONTINGENCY, M_PER_FT, PIPE_WASTE, USD_TO_CAD, estimate, quantities, welds  # noqa: E402
from skid.layout import Layout  # noqa: E402
from skid.model import Skid  # noqa: E402


@pytest.fixture(scope="module")
def skid():
    return Skid().build()


@pytest.fixture(scope="module")
def q(skid):
    return quantities(skid)


def test_equipment_and_valve_counts(q):
    assert q["pump"] == 2
    assert q["air_separator"] == 1
    assert q["butterfly_4"] == 4  # suction and discharge, each pump
    assert q["check_4"] == 2
    assert q["strainer_4"] == 2
    assert q["flex_4"] == 4
    assert q["branch_6x4"] == 4
    assert q["elbow_4"] == 2


def test_header_pipe_is_the_two_headers_plus_waste(skid, q):
    metres = sum(s.bounding_box().size.X for n, _, s in skid.parts if n in ("Suction header", "Discharge header")) / 1000
    assert q["pipe_6"] == math.ceil(metres * PIPE_WASTE / M_PER_FT)


def test_frame_channel_matches_the_frame(q):
    lay = Layout()
    # Two long channels, two end channels and three cross channels, roughly the frame's size
    rough_m = 2 * lay.frame_length_m + 2 * lay.frame_width_m + 3 * lay.frame_length_m
    assert q["channel"] * M_PER_FT == pytest.approx(rough_m, rel=0.1)


def test_flanges_and_bolt_sets_follow_the_joints(q):
    assert q["flange_wn_4"] == 6  # per pump: stub, discharge riser, expander
    assert q["flange_wn_3"] == 2
    assert q["flange_wn_6"] == 4  # two for blinds, the outlet, and the air separator joint
    assert q["bolts_4"] == 12 and q["bolts_3"] == 2 and q["bolts_6"] == 3
    w = welds(q)
    assert w["6 in butt weld"] == q["flange_wn_6"]


def test_every_priced_item_says_where_its_price_came_from():
    for key, item in CATALOGUE.items():
        if item.price is None:
            continue
        p = item.price
        assert p.low <= p.mid <= p.high, key
        assert p.source, key
        assert p.url or p.source.startswith("assumption"), key


def test_line_costs_convert_from_us_dollars(skid):
    est = estimate(skid)
    pump = next(line for line in est.lines if line.key == "pump")
    assert pump.cost(1) == pytest.approx(2 * CATALOGUE["pump"].price.mid * USD_TO_CAD)


def test_totals_add_up_and_are_ordered(skid):
    est = estimate(skid)
    for i in range(3):
        assert est.materials(i) == pytest.approx(sum(line.cost(i) for line in est.lines))
        assert est.total(i) == pytest.approx((est.materials(i) + est.labour(i)) * (1 + CONTINGENCY))
    assert est.total(0) < est.total(1) < est.total(2)
    assert est.hours == pytest.approx(sum(t.hours_each * t.count for t in est.tasks))


def test_pumps_are_the_biggest_cost(skid):
    est = estimate(skid)
    biggest = max(est.lines, key=lambda line: line.cost(1))
    assert biggest.key == "pump"
