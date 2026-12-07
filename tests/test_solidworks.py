"""The SolidWorks side's inputs and checks, without SolidWorks: the frame's dimensions, the lifting loads, the body check."""

import pytest

from skid import solidworks as S
from skid.model import Skid


@pytest.fixture(scope="module")
def skid():
    return Skid().build()


@pytest.fixture(scope="module")
def params(skid):
    return S.frame_params(skid)


def test_frame_params_match_the_model(params):
    assert params["length"] == [2600.0] and params["width"] == [2400.0] and params["depth"] == [152.4]
    assert params["cross"] == [220.0, 1250.0, 1900.0]
    assert params["lug"][:3] == pytest.approx([16, 120, 110])


def test_every_part_has_a_load_path(skid):
    loads = S.lift_loads(skid)
    pipework = sum(v for k, v in loads.items()) - S.AIR_SEPARATOR_KG - 2 * S.PUMP_PACKAGE_KG
    equipment = ("Base frame", "Lifting lug", "Air separator, inline")
    expected = sum(shape.volume * S.STEEL for name, _, shape in skid.parts
                   if not (name.startswith(equipment) or ", end suction" in name or " motor" in name
                           or name.endswith(("baseplate", "coupling guard"))))
    assert pipework == pytest.approx(expected)
    assert loads["load_cross_1250"] == loads["load_cross_1900"] == S.PUMP_PACKAGE_KG


def report_for(params, shift=0.0):
    L, W, d, bf = params["length"][0], params["width"][0], params["depth"][0], params["flange"][0]
    t, w, h, _, _, cy = params["lug"]
    boxes = [(0, L, 0, bf, 0, d), (0, L, W - bf, W, 0, d), (0, bf, bf, W - bf, 0, d), (L - bf, L, bf, W - bf, 0, d)]
    boxes += [(bf, L - bf, yc - bf / 2, yc + bf / 2, 0, d) for yc in params["cross"]]
    boxes += [(x, x + t, y - w / 2, y + w / 2, d, d + h) for x in (0, L - t) for y in (cy, W - cy)]
    boxes[0] = tuple(v + shift for v in boxes[0])
    return "\n".join(f"BODY b{i}|" + "|".join(f"{v:.1f}" for v in b) for i, b in enumerate(boxes))


def test_frame_check_passes_the_right_bodies_and_catches_a_moved_one(params):
    S.check_frame(report_for(params), params)
    with pytest.raises(AssertionError):
        S.check_frame(report_for(params, shift=5.0), params)
