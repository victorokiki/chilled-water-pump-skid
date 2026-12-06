"""The 3D model: no parts inside one another, everything on the frame, and the same pipe lengths as the hydraulics."""

import itertools

import pytest

pytest.importorskip("build123d")

from skid.layout import Layout  # noqa: E402
from skid.model import Skid  # noqa: E402


@pytest.fixture(scope="module")
def skid():
    return Skid().build()


def test_no_part_runs_into_another(skid):
    boxes = [(name, shape, shape.bounding_box()) for name, _, shape in skid.parts]
    clashes = []
    for (n1, a, b1), (n2, b, b2) in itertools.combinations(boxes, 2):
        if not b1.disjoint(b2) and (a & b).volume > 1000:  # more than 1 cm³
            clashes.append((n1, n2))
    assert clashes == []


def test_everything_sits_on_the_frame(skid):
    lay = Layout()
    box = skid.compound().bounding_box()
    assert box.min.X >= -1 and box.max.X <= lay.frame_length_m * 1000 + 1
    assert box.min.Y >= -1 and box.max.Y <= lay.frame_width_m * 1000 + 1
    assert box.min.Z >= -1


def test_hydraulic_pipe_lengths_match_the_model(skid):
    lay = Layout()
    for key, metres in (
        ("suction header", lay.suction_header_m),
        ("suction branch", lay.suction_branch_m),
        ("discharge branch", lay.discharge_branch_m),
        ("discharge header", lay.discharge_header_m),
    ):
        assert skid.pipe_lengths[key] / 1000 == pytest.approx(metres, abs=0.01), key


def test_the_skid_has_its_equipment(skid):
    names = [name for name, _, _ in skid.parts]

    def count(text: str) -> int:
        return sum(text in n for n in names)

    assert count("motor") == 2
    assert count("butterfly valve") == 4
    assert count("check valve") == 2
    assert count("Y-strainer") == 2
    assert count("flexible connector flanges") == 4
    assert count("Air separator, inline") == 1
    assert sum(n.startswith("Pump ") and ", end suction," in n for n in names) == 2
