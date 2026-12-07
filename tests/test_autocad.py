"""The AutoCAD drawings' inputs, checked without AutoCAD: the parts list against the model, balloon layout, LISP output."""

import re

import pytest

from skid import autocad as A
from skid.model import CHANNEL, Skid


@pytest.fixture(scope="module")
def skid():
    return Skid().build()


def test_every_balloon_points_at_a_part_and_every_count_finds_one(skid):
    names = [n for n, _, _ in skid.parts]
    for it in A.items(skid.basis, skid.layout):
        assert any(n.startswith(it.instance) for n in names), it.instance
        if it.pattern:
            assert any(re.search(it.pattern, n) for n in names), it.pattern


def test_parts_list_counts_match_the_model(skid):
    names = [n for n, _, _ in skid.parts]
    count = {it.number: sum(1 for n in names if re.search(it.pattern, n)) for it in A.items(skid.basis, skid.layout) if it.pattern}
    # two pumps, each with a valve either side, a strainer, two flexible connectors and a check valve
    assert (count[1], count[2], count[4], count[5], count[6], count[7]) == (2, 2, 4, 2, 4, 2)
    assert (count[10], count[11], count[12], count[14]) == (1, 1, 2, 4)


def test_channel_is_a_c6x10_5():
    d, bf, tw, tf = CHANNEL
    area_mm2 = 2 * bf * tf + tw * (d - 2 * tf)
    # AISC lists 3.08 in2 (1987 mm2); the square-cornered profile drawn comes within 1 %
    assert area_mm2 == pytest.approx(1987, rel=0.01)
    assert A.CHANNEL_KG_PER_M == pytest.approx(15.63, abs=0.01)


def test_balloons_spread_apart_but_stay_put_when_clear():
    assert A.spread([0, 1000, 2000], 300) == pytest.approx([0, 1000, 2000])
    out = A.spread([500, 510, 520], 300)
    assert sorted(out) == pytest.approx([210, 510, 810])  # spaced by the gap, centred where they wanted to be
    assert out.index(min(out)) == 0  # order kept


def test_lisp_values():
    assert A.lisp("A \"B\" C:\\D") == '"A \\"B\\" C:\\\\D"'
    assert A.lisp([1, 2.5, "x", [True]]) == '(list 1 2.500 "x" (list T))'
