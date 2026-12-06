"""Parts list and cost estimate, taken from the 3D model.

Quantities come from the model: counts of valves and equipment, pipe lengths from each pipe's extent, steel weights
from volumes. Prices are US retail listings found in December 2026 (each with its source), converted to Canadian
dollars at an assumed rate, or are marked as assumptions. Labour is hours per task times a shop rate built from the
BC median pipefitter wage. Run `python -m skid.bom` to write docs/parts-list.md, docs/cost-estimate.md and
cad/parts-list.csv.
"""

import csv
import dataclasses
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .model import Skid
from .pump import motor_hp

USD_TO_CAD = 1.40  # assumed exchange rate: set it to the day's rate
STEEL_KG_PER_MM3 = 7.85e-6
PIPE_WASTE = 1.10  # 10 % more pipe than measured, for cuts and offcuts
CONTINGENCY = 0.15  # on the total, for what is not yet known
M_PER_FT = 0.3048


@dataclass(frozen=True)
class Price:
    """A unit price in US dollars: low, the figure used, and high; with where it came from."""

    low: float
    mid: float
    high: float
    source: str  # "assumption" or a short description of the listing
    url: str = ""


@dataclass(frozen=True)
class Item:
    description: str
    spec: str
    unit: str  # "each", "ft" or "kg"
    price: Price | None  # None: included in another item


CATALOGUE: dict[str, Item] = {
    "pump": Item(
        "Pump package: end-suction pump, 1800 rpm motor, coupling, guard and baseplate",
        "4 x 3 in assumed; select from a catalogue",
        "each",
        Price(5000, 8863, 9093, "Bell & Gossett e-1510 2.5BB, 7.5 hp, new list (Zoro), used for the 5 hp pump: no 5 hp e-1510 price found, and the 10 hp lists for less ($8,528); low end is a used Armstrong 4030, 7.5 hp (Genemco); high adds the delivery surcharge",
              "https://www.zoro.com/bell-gossett-base-mounted-pump-series-e-1510-e1510-25bb-213t-s/i/G316141241/"),
    ),
    "air_separator": Item(
        "Air separator, inline, flanged",
        "6 in, ASME, Class 125",
        "each",
        Price(6473, 6922, 7370, "Bell & Gossett Rolairtrol RL-6F (Jackson Systems) and Taco 4906AD air and dirt separator, midpoint used; both are larger types than a plain inline separator, so likely high",
              "https://jacksonsystems.com/product/bell-gossett-5363-06f-12-003-rolairtrol-air-separator-6-flange-rl-6f/"),
    ),
    "butterfly_4": Item(
        "Butterfly valve, lug, gear operator",
        "4 in, ductile iron, EPDM seat, 200 psi",
        "each",
        Price(206, 293, 714, "Watts M6780005 (SupplyHouse) low, Chicago Valves 55L2623040 (Zoro) used, Nibco NLG110H (SupplyHouse) high",
              "https://www.supplyhouse.com/Watts-M6780005-4-88IPH65-Lug-Ductile-Iron-Butterfly-Valve-Gear-Operator-200-PSI"),
    ),
    "strainer_4": Item(
        "Y-strainer, flanged",
        "4 in, cast iron, Class 125, stainless screen",
        "each",
        Price(288, 434, 580, "Keckley 41FFY (Zoro) low, Legend T-19 (Zoro) high; figure used is the midpoint",
              "https://www.zoro.com/keckley-y-strainer-4-pipe-flanged-cast-iron-200-psi-at-150-degrees-f-wog-125-psi-at-450-degrees-f-wsp-41ffy-ci062p34-fbi-a7/i/G1612759"),
    ),
    "check_4": Item(
        "Check valve, spring-loaded, globe style, flanged",
        "4 in, cast iron, Class 125",
        "each",
        Price(903, 1072, 1861, "Val-Matic 1804A (Zoro), Champion 4SCG12 (USA Blue Book) near the figure used, NIBCO F-910-B (Pollard) high",
              "https://www.zoro.com/val-matic-4-flanged-cast-iron-silent-check-valve-1804a-dsy/i/G3051361/"),
    ),
    "flex_4": Item(
        "Flexible connector, twin-sphere rubber, flanged",
        "4 in, EPDM, Class 150 drilling",
        "each",
        Price(209, 235, 270, "Zoro AMTE204 (EPDM) low, AMT204 used, Cooney Brothers EFP 302NN0400 high",
              "https://www.zoro.com/zoro-select-expansion-joint-4-in-double-sphere-amte204/i/G0938481/"),
    ),
    "pipe_4": Item("Pipe, carbon steel, plain bevelled end", '4 in Schedule 40, ASTM A53 B', "ft",
                   Price(26, 28, 40, "Zoro 4 in Schedule 40 10 ft length (about $28/ft); Ferguson A53 bevelled (about $40/ft) high",
                         "https://www.ferguson.com/product/4-in.-black-plain-%28beveled%29-end-a53-schedule-40-carbon-steel-pipe-%28domestic%29-dbppea53p/29388.html")),
    "pipe_6": Item("Pipe, carbon steel, plain bevelled end", '6 in Schedule 40, ASTM A53 B', "ft",
                   Price(27.55, 30.57, 33.32, "Ferguson 6 in Schedule 40 A53B, double random length; IBISWorld 2026 category benchmark high",
                         "https://www.ferguson.com/product/6-in.-sch.-40-a53b-erw-pipe-drl-double-random-length-black-carbon-steel-dbppea53bdrlu/106076.html")),
    "flange_wn_3": Item("Flange, weld neck, raised face", "3 in Class 150, ASTM A105", "each",
                        Price(45, 50, 58, "assumption: scaled from the 4 in price")),
    "flange_wn_4": Item("Flange, weld neck, raised face", "4 in Class 150, ASTM A105", "each",
                        Price(63.25, 63.25, 72.15, "Weldbend via Kelly Supply; Zoro high", "https://kscdirect.com/itemDetail/6830456/4-class-150-weld-neck-flange-rf")),
    "flange_wn_6": Item("Flange, weld neck, raised face", "6 in Class 150, ASTM A105", "each",
                        Price(92.19, 92.19, 96.59, "Kelly Supply; Zoro high", "https://kscdirect.com/itemDetail/6324110/6-class-150-weld-neck-flange-rf")),
    "flange_blind_6": Item("Flange, blind, raised face", "6 in Class 150, ASTM A105", "each",
                           Price(85, 95, 115, "assumption: about the price of a 6 in weld neck flange")),
    "elbow_4": Item("Elbow, 90° long radius, butt weld", "4 in Schedule 40, ASTM A234 WPB", "each",
                    Price(70, 84.39, 100, "Zoro 4 in long-radius carbon steel elbow, standard weight; range assumed",
                          "https://www.zoro.com/zoro-select-long-radius-elbow-carbon-steel-2751-psi-011-040-000/i/G8082767")),
    "reducer_4x3": Item("Reducer, concentric, butt weld", "4 x 3 in Schedule 40, ASTM A234 WPB", "each",
                        Price(35, 45, 60, "assumption")),
    "branch_6x4": Item("Branch outlet (weldolet) for a 4 in branch on a 6 in header", "6 x 4 in, standard weight, ASTM A105", "each",
                       Price(60, 85, 120, "assumption")),
    "channel": Item("Channel, hot rolled", "C6 x 10.5, ASTM A36", "ft",
                    Price(12.40, 21.00, 26.40, "Steel Supply LP 40 ft bar low; Speedy Metals 60 in cut used; 24 in cut high",
                          "https://speedymetals.com/p-4001-c6-x-105-channel-a-36-1020-hot-rolled-steel.aspx")),
    "plate": Item("Steel plate and tube: lifting lugs, pipe supports, saddles", "ASTM A36 / A500", "kg",
                  Price(2.5, 3.5, 5.0, "assumption: cut steel bought by weight")),
    "bolts_3": Item("Bolt, nut and gasket set", "3 in Class 150", "each", Price(10, 18, 30, "assumption")),
    "bolts_4": Item("Bolt, nut and gasket set", "4 in Class 150 (longer bolts where a wafer valve sits between)", "each", Price(15, 25, 40, "assumption")),
    "bolts_6": Item("Bolt, nut and gasket set", "6 in Class 150", "each", Price(25, 40, 60, "assumption")),
    "paint": Item("Primer and enamel for frame and pipe", "", "each", Price(150, 250, 400, "assumption: one lot")),
    "included": Item("Included with the pump package", "", "each", None),
}


@dataclass(frozen=True)
class Task:
    description: str
    hours_each: float
    count: float
    source: str = "assumption"


SHOP_RATE_CAD = (85.0, 105.0, 130.0)  # $/h: low, used, high
SHOP_RATE_NOTE = (
    "BC median pipefitter wage, $42.05/h (Job Bank, 2025), times about 2.5 for benefits, overhead and profit: an assumption"
)
SHOP_RATE_URL = "https://www.jobbank.gc.ca/marketreport/wages-occupation/21473/BC"
LABOUR_SPREAD = 0.30  # hours could be 30 % lower or higher


def _length_m(shape, axis: str | None = None) -> float:
    size = shape.bounding_box().size
    return (max(size.X, size.Y, size.Z) if axis is None else getattr(size, axis)) / 1000


def quantities(skid: Skid | None = None) -> dict[str, float]:
    """Each catalogue item and how many: counts, feet of pipe or channel, or kilograms of steel. Read from the model."""
    skid = skid or Skid().build()
    q: dict[str, float] = defaultdict(float)
    pipe_m: dict[str, float] = defaultdict(float)
    for name, _, shape in skid.parts:
        n = name.lower()
        if ", end suction," in n:
            q["pump"] += 1
        elif n.startswith("air separator, inline"):
            q["air_separator"] += 1
        elif "butterfly valve" in n:
            q["butterfly_4"] += 1
        elif "y-strainer" in n:
            q["strainer_4"] += 1
        elif "check valve" in n:
            q["check_4"] += 1
        elif n.endswith("flexible connector"):
            q["flex_4"] += 1
        elif n.endswith(("suction stub", "discharge riser", "discharge pipe to header")):
            pipe_m["pipe_4"] += _length_m(shape)
            if n.endswith(("suction stub", "discharge pipe to header")):
                q["branch_6x4"] += 1  # each of these joins a header
        elif n in ("suction header", "discharge header"):
            pipe_m["pipe_6"] += _length_m(shape, "X")
        elif n.endswith(("suction stub flange", "discharge flange")):
            q["flange_wn_4"] += 1
        elif "discharge expander" in n:  # a shop spool: 3 in flange, reducer, 4 in flange
            q["flange_wn_3"] += 1
            q["reducer_4x3"] += 1
            q["flange_wn_4"] += 1
        elif n.endswith("discharge elbow"):
            q["elbow_4"] += 1
        elif n.endswith("blind flange"):
            q["flange_blind_6"] += 1
            q["flange_wn_6"] += 1  # welded on the header end, for the blind to bolt to
        elif n == "discharge outlet flange":
            q["flange_wn_6"] += 1
        elif n.startswith("base frame"):
            q["channel"] += _length_m(shape) / M_PER_FT
        elif n.startswith(("lifting lug", "pipe support")):
            q["plate"] += shape.volume * STEEL_KG_PER_MM3
        elif n.startswith("pump") and (" motor, " in n or n.endswith(("coupling guard", "baseplate"))):
            q["included"] += 1
        # Not bought separately: the connectors' steel flanges and the air separator's own nozzle.

    # The suction header joins the air separator's outlet flange.
    q["flange_wn_6"] += 1
    for key, metres in pipe_m.items():
        q[key] = math.ceil(metres * PIPE_WASTE / M_PER_FT)
    q["channel"] = math.ceil(q["channel"] * 1.05)  # 5 % for cuts
    q["plate"] = math.ceil(q["plate"])

    # Bolted joints. Per pump, 4 in: header valve and strainer (one set through the wafer valve), strainer to connector,
    # connector to pump, expander to connector, connector to check valve, check valve and wafer valve to flange.
    # 3 in: pump to expander. 6 in: header to air separator, and the two blind flanges.
    pumps = q["pump"]
    q["bolts_4"] = 6 * pumps
    q["bolts_3"] = 1 * pumps
    q["bolts_6"] = 1 + q["flange_blind_6"]
    q["paint"] = 1
    return dict(q)


def welds(q: dict[str, float]) -> dict[str, float]:
    """Butt and branch welds, from the fittings. Per pump: stub to flange, flange to riser, riser to elbow, elbow to pipe,
    and in the expander spool reducer to pipe and pipe to flange (4 in), flange to reducer (3 in)."""
    pumps = q["pump"]
    return {
        "3 in butt weld": pumps,
        "4 in butt weld": 6 * pumps,
        "6 in butt weld": q["flange_wn_6"],  # one per weld neck flange on the headers
        "6 x 4 in branch weld": q["branch_6x4"],
    }


def tasks(q: dict[str, float]) -> list[Task]:
    w = welds(q)
    joints = q["bolts_3"] + q["bolts_4"] + q["bolts_6"]
    return [
        Task("Cut, fit and weld the channel frame (10 joints)", 2.0, 10),
        Task("Lifting lugs, fitted and welded", 1.0, 4),
        Task("Pipe supports, fabricated and welded", 3.0, 4),
        Task("3 in butt welds, fit-up and weld", 1.5, w["3 in butt weld"]),
        Task("4 in butt welds, fit-up and weld", 2.0, w["4 in butt weld"]),
        Task("6 in butt welds, fit-up and weld", 2.5, w["6 in butt weld"]),
        Task("6 x 4 in branch welds, cut, fit-up and weld", 3.0, w["6 x 4 in branch weld"]),
        Task("Bolt up flanged joints", 0.5, joints),
        Task("Set and align each pump package", 4.0, q["pump"]),
        Task("Set the air separator", 2.0, q["air_separator"]),
        Task("Hydrostatic test", 6.0, 1),
        Task("Surface preparation and painting", 12.0, 1),
    ]


@dataclass(frozen=True)
class Line:
    key: str
    item: Item
    qty: float

    def cost(self, which: int) -> float:
        """Extended cost in CAD; which = 0 low, 1 used, 2 high."""
        if self.item.price is None:
            return 0.0
        p = (self.item.price.low, self.item.price.mid, self.item.price.high)[which]
        return self.qty * p * USD_TO_CAD


@dataclass(frozen=True)
class Estimate:
    lines: list[Line]
    tasks: list[Task]

    @property
    def hours(self) -> float:
        return sum(t.hours_each * t.count for t in self.tasks)

    def materials(self, which: int) -> float:
        return sum(line.cost(which) for line in self.lines)

    def labour(self, which: int) -> float:
        factor = (1 - LABOUR_SPREAD, 1.0, 1 + LABOUR_SPREAD)[which]
        return self.hours * factor * SHOP_RATE_CAD[which]

    def subtotal(self, which: int) -> float:
        return self.materials(which) + self.labour(which)

    def total(self, which: int) -> float:
        return self.subtotal(which) * (1 + CONTINGENCY)


ORDER = ["pump", "air_separator", "check_4", "butterfly_4", "strainer_4", "flex_4", "pipe_6", "pipe_4", "flange_wn_6", "flange_blind_6",
         "flange_wn_4", "flange_wn_3", "branch_6x4", "elbow_4", "reducer_4x3", "bolts_6", "bolts_4", "bolts_3", "channel", "plate", "paint", "included"]


def estimate(skid: Skid | None = None) -> Estimate:
    skid = skid or Skid().build()
    q = quantities(skid)
    pump = dataclasses.replace(CATALOGUE["pump"], spec=f"{CATALOGUE['pump'].spec}; {motor_hp(skid.basis, skid.layout):g} hp motor, as calculated")
    lines = [Line(k, pump if k == "pump" else CATALOGUE[k], q[k]) for k in ORDER if q.get(k)]
    return Estimate(lines, tasks(q))


def fabricated_steel_kg(skid: Skid) -> float:
    """Frame, supports, lugs, pipe and flanges: the steel the fabricator buys and welds, weighed from the model."""
    kg = 0.0
    for name, group, shape in skid.parts:
        if (group == "frame" and "baseplate" not in name) or (group == "pipe" and "nozzle" not in name):
            kg += shape.volume * STEEL_KG_PER_MM3
    return kg


# Output ------------------------------------------------------------------------------------------------


def money(x: float) -> str:
    return f"${x:,.0f}"


def qty_text(line: Line) -> str:
    return f"{line.qty:g}" if line.item.unit == "each" else f"{line.qty:g} {line.item.unit}"


def parts_list_md(est: Estimate, steel_kg: float) -> str:
    rows = ["| # | Item | Size and specification | Quantity |", "| --- | --- | --- | --- |"]
    for i, line in enumerate(est.lines, 1):
        if line.key == "included":
            rows.append(f"| {i} | Motor, coupling guard and baseplate | {line.item.description} | {line.qty:g} parts |")
        else:
            rows.append(f"| {i} | {line.item.description} | {line.item.spec} | {qty_text(line)} |")
    return f"""# Parts list

Generated from the 3D model by `python -m skid.bom`. Do not edit by hand.

{chr(10).join(rows)}

- Pipe is the length measured on the model plus {round((PIPE_WASTE - 1) * 100)} % for cuts, rounded up to whole feet. Channel has 5 % added.
- Steel plate and tube is weighed from the model's lugs and pipe supports.
- Bolt sets count the bolted joints on the skid. The two field connections (system return into the air separator, and the discharge outlet) are bolted by the installer.
- Fabricated steel (frame, supports, lugs, pipe and flanges) weighs about {steel_kg:,.0f} kg, from the model.

## Not on this list

- Variable-speed drives: wall-mounted off the skid.
- Pressure gauges, thermometers, drain and vent valves: not yet on the model.
- Pipe insulation and vapour barrier, which chilled-water pipe needs against condensation.
- Wiring, controls and anchor bolts.
"""


def cost_md(est: Estimate) -> str:
    rows = ["| Item | Quantity | Unit price (US$) | Cost (CA$) | Low to high (CA$) | Source |", "| --- | --- | --- | --- | --- | --- |"]
    for line in est.lines:
        p = line.item.price
        if p is None:
            continue
        source = f"[{p.source}]({p.url})" if p.url else p.source
        unit = f"{p.mid:,.2f}" + ("" if line.item.unit == "each" else f" /{line.item.unit}")
        name = f"{line.item.description}, {line.item.spec}" if line.item.spec else line.item.description
        rows.append(f"| {name} | {qty_text(line)} | {unit} | {money(line.cost(1))} | "
                    f"{money(line.cost(0))} to {money(line.cost(2))} | {source} |")
    task_rows = ["| Task | Hours each | Count | Hours |", "| --- | --- | --- | --- |"]
    for t in est.tasks:
        task_rows.append(f"| {t.description} | {t.hours_each:g} | {t.count:g} | {t.hours_each * t.count:g} |")
    lo, mid, hi = (est.total(i) for i in range(3))
    return f"""# Cost estimate

Generated from the 3D model by `python -m skid.bom`. Do not edit by hand.

**About {money(round(mid, -2))} to build the skid in a shop, within a likely range of {money(round(lo, -2))} to {money(round(hi, -2))}** (Canadian dollars, before tax, December 2026).

This is a planning estimate (roughly a Class 4 estimate in AACE terms), not a quote. Prices are US retail listings found online in December 2026, converted at US$1 = CA${USD_TO_CAD:.2f}, an assumed rate. Contractors pay less than retail, and Canadian prices differ. Lines marked "assumption" have no source behind them.

## Summary

| | Low | Used | High |
| --- | --- | --- | --- |
| Materials and equipment | {money(est.materials(0))} | {money(est.materials(1))} | {money(est.materials(2))} |
| Shop labour | {money(est.labour(0))} | {money(est.labour(1))} | {money(est.labour(2))} |
| Subtotal | {money(est.subtotal(0))} | {money(est.subtotal(1))} | {money(est.subtotal(2))} |
| Contingency, {round(CONTINGENCY * 100)} % | {money(est.subtotal(0) * CONTINGENCY)} | {money(est.subtotal(1) * CONTINGENCY)} | {money(est.subtotal(2) * CONTINGENCY)} |
| **Total** | **{money(lo)}** | **{money(mid)}** | **{money(hi)}** |

The two pump packages are {est.lines[0].cost(1) / est.materials(1):.0%} of the materials. The figure to replace first is their price, with a distributor quote for the selected pump.

## Materials and equipment

{chr(10).join(rows)}

## Shop labour

{est.hours:g} hours at CA${SHOP_RATE_CAD[1]:.0f}/h (range CA${SHOP_RATE_CAD[0]:.0f} to CA${SHOP_RATE_CAD[2]:.0f}, with hours {round(LABOUR_SPREAD * 100)} % lower or higher). The rate is the [{SHOP_RATE_NOTE}]({SHOP_RATE_URL}). The hours per task are assumptions, not figures from an estimating manual; a fabricator's own records would replace them.

{chr(10).join(task_rows)}

## Not included

Variable-speed drives, gauges and thermometers, pipe insulation, wiring and controls, engineering and drawings, shipping to site, installation, commissioning and taxes.
"""


def write_csv(est: Estimate, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["key", "description", "specification", "quantity", "unit", "unit_price_usd", "cost_cad", "cost_cad_low", "cost_cad_high", "source", "url"])
        for line in est.lines:
            p = line.item.price
            out.writerow([line.key, line.item.description, line.item.spec, f"{line.qty:g}", line.item.unit, f"{p.mid:.2f}" if p else "",
                          f"{line.cost(1):.2f}", f"{line.cost(0):.2f}", f"{line.cost(2):.2f}", p.source if p else "included", p.url if p else ""])


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    skid = Skid().build()
    est = estimate(skid)
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "parts-list.md").write_text(parts_list_md(est, fabricated_steel_kg(skid)), encoding="utf-8")
    (root / "docs" / "cost-estimate.md").write_text(cost_md(est), encoding="utf-8")
    write_csv(est, root / "cad" / "parts-list.csv")
    print(f"{len(est.lines)} lines, {est.hours:g} shop hours; total CA$ {est.total(0):,.0f} / {est.total(1):,.0f} / {est.total(2):,.0f}")


if __name__ == "__main__":
    main()
