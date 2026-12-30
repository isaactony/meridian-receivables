"""The report reads only fields that exist, and its visuals fit their page."""
import pytest

from model.build import LINKS, TABLES
from model.measures import M
from report import specs
from report.build import files

FILES = {k: v for k, v in files("model").items() if isinstance(v, dict)}
VISUALS = {v["name"]: v for k, v in FILES.items() if k.endswith("/visual.json")}
PAGES = {v["name"]: v for k, v in FILES.items() if k.endswith("/page.json")}


def page_of(name):
    return name.split("_")[0]


def fields(x):
    if isinstance(x, dict):
        for kind in ("Column", "Measure"):
            if kind in x and "Property" in x[kind]:
                source = x[kind]["Expression"]["SourceRef"]
                if "Entity" in source:
                    yield kind, source["Entity"], x[kind]["Property"]
        for v in x.values():
            yield from fields(v)
    elif isinstance(x, list):
        for v in x:
            yield from fields(v)


@pytest.mark.parametrize("name", [*VISUALS, *PAGES])
def test_fields_exist(name):
    for kind, table, field in fields(VISUALS.get(name) or PAGES[name]):
        assert field in M if kind == "Measure" else field in TABLES[table][1], (table, field)


@pytest.mark.parametrize("name", VISUALS)
def test_columns_come_from_linked_tables(name):
    """Two tables that only share a dimension are cross joined: every dispute would be repeated for every invoice of the customer."""
    used = {t for kind, t, _ in fields(VISUALS[name]["visual"].get("query", {})) if kind == "Column"}
    assert not used or any(all(t == main or (main, t) in {(a, c) for a, _, c, _ in LINKS} for t in used) for main in TABLES), used


@pytest.mark.parametrize("name", VISUALS)
def test_measure_filters_keep_whole_customers(name):
    """A filter on a measure works on each row of the visual. With ages in the rows, a filter on Overdue would drop the small ages of a large debt."""
    split = {t for kind, t, _ in fields(VISUALS[name]["visual"].get("query", {})) if kind == "Column"} - {"Customer"}
    tested = {f for x in VISUALS[name].get("filterConfig", {}).get("filters", []) for kind, _, f in fields(x) if kind == "Measure"}
    assert not (tested and split) or tested <= {"Overdue at any age"}, (tested, split)


@pytest.mark.parametrize("name", VISUALS)
def test_alt_text(name):
    text = VISUALS[name]["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]["expr"]
    assert "Measure" in text or len(text["Literal"]["Value"].strip("'")) > 3


@pytest.mark.parametrize("page", PAGES)
def test_visuals_fit_and_do_not_overlap(page):
    boxes = [(n, v["position"]) for n, v in VISUALS.items() if page_of(n) == page]
    for i, (n, a) in enumerate(boxes):
        assert a["x"] >= 0 and a["x"] + a["width"] <= PAGES[page]["width"] and a["y"] + a["height"] <= PAGES[page]["height"], n
        for m, b in boxes[i + 1:]:
            assert a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"], (n, m)


def test_phone_layouts_do_not_overlap():
    for page in ("overview", "calls"):
        boxes = [v["position"] for k, v in FILES.items() if k.endswith("/mobile.json") and f"/{page}/" in k]
        assert len(boxes) >= 4
        for i, a in enumerate(boxes):
            assert a["x"] + a["width"] <= 324
            for b in boxes[i + 1:]:
                assert a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]


@pytest.mark.parametrize("name", [n for n, v in VISUALS.items() if v["visual"]["visualType"] == "tableEx"])
def test_columns_fit_their_table(name):
    v = VISUALS[name]
    assert sum(float(w["properties"]["value"]["expr"]["Literal"]["Value"].rstrip("D")) for w in v["visual"]["objects"]["columnWidth"]) <= v["position"]["width"]


def test_the_slicers_offer_exactly_what_exists():
    from report.build import SEGMENTS as KINDS
    from report.build import TEAMS
    from sim.world import CONTROLLERS, SEGMENTS
    assert KINDS == sorted(SEGMENTS) and TEAMS == sorted(set(CONTROLLERS.values()))


def heights(part):
    """Every vertical scale in a chart."""
    if isinstance(part, dict):
        yield from ([part["y"].get("scale", {})] if isinstance(part.get("y"), dict) else [])
    for p in part.values() if isinstance(part, dict) else part if isinstance(part, list) else []:
        yield from heights(p)


@pytest.mark.parametrize("name", ["ageing", "days", "cash", "replay", "story"])
def test_nothing_is_cut_off_by_a_fixed_axis(name):
    """One team or one customer can lie far away from the company as a whole."""
    assert not [x for x in heights(getattr(specs, name)()) if x.get("clamp") or isinstance(x.get("domain"), list)]


def test_every_call_has_room_for_its_name_on_a_phone():
    height = next(v for k, v in FILES.items() if k.endswith("calls_late/mobile.json"))["position"]["height"]
    assert (height - 110) / 14 >= 34
