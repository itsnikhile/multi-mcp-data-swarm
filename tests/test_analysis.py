import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "analysis", ROOT / "servers" / "code-mcp" / "src" / "analysis.py"
)
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)


def payload(series: dict[str, list[tuple[int, float | None]]], indicator="X.TEST"):
    data = [
        {"country": c, "year": y, "value": v} for c, pts in series.items() for y, v in pts
    ]
    return {"indicator": indicator, "label": "Test", "data": data}


def linear(start, step, years=range(2000, 2011)):
    return [(y, start + step * i) for i, y in enumerate(years)]


def test_trend_is_scale_invariant():
    # Same relative growth at wildly different scales must get the same label.
    small = payload({"A": linear(0.01, 0.001)})
    huge = payload({"A": linear(1e13, 1e12)})
    assert analysis.analyze(small, "trend")["per_country"]["A"]["trend"] == "increasing"
    assert analysis.analyze(huge, "trend")["per_country"]["A"]["trend"] == "increasing"


def test_flat_large_series_is_stable():
    # The old absolute 0.05 threshold called this "increasing" (slope ~1e8/yr on 1e13).
    p = payload({"A": linear(1e13, 1e8)})
    assert analysis.analyze(p, "trend")["per_country"]["A"]["trend"] == "stable"


def test_decreasing_and_pct_change():
    p = payload({"USA": linear(20.0, -0.5)})
    s = analysis.analyze(p, "trend")["per_country"]["USA"]
    assert s["trend"] == "decreasing"
    assert s["first_year"] == 2000 and s["last_year"] == 2010
    assert s["pct_change"] == pytest.approx(-25.0)


def test_slope_uses_real_years_with_gaps():
    # Values fall on a line in *years*; with a gap, index-based fitting would skew it.
    pts = [(2000, 10.0), (2001, 11.0), (2010, 20.0)]
    s = analysis.analyze(payload({"A": pts}), "trend")["per_country"]["A"]
    assert s["slope_pct_per_year"] == pytest.approx(1 / (41 / 3) * 100, rel=1e-3)


def test_nulls_dropped_and_peak_year():
    p = payload({"A": [(2000, None), (2001, 5.0), (2002, 9.0), (2003, 7.0)]})
    s = analysis.analyze(p, "summary")["per_country"]["A"]
    assert s["points"] == 3 and s["peak_year"] == 2002


def test_compare_notes_and_top_country():
    p = payload({"A": linear(1.0, 0.0), "B": linear(5.0, 0.0)})
    out = analysis.analyze(p, "compare")
    assert out["top_country"] == "B"
    assert out["notes"][0].startswith("Highest average: B")
    assert out["notes"][1].startswith("Lowest average: A")


def test_all_null_raises_clear_error():
    with pytest.raises(analysis.AnalysisError, match="No non-null values"):
        analysis.analyze(payload({"A": [(2000, None)]}), "summary")


def test_invalid_analysis_type():
    with pytest.raises(analysis.AnalysisError):
        analysis.analyze(payload({"A": linear(1, 1)}), "forecast")
