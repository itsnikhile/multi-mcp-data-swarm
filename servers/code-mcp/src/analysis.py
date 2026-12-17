#!/usr/bin/env python3
"""
Analysis script for code-mcp.
Reads a JSON payload from stdin, runs pandas analysis, writes result to stdout.
Input:  { "payload": DataPayload, "analysis_type": "compare"|"trend"|"summary" }
Output: AnalysisSummary JSON
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

ANALYSIS_TYPES = {"compare", "trend", "summary"}

# A series counts as increasing/decreasing when its fitted slope is at least this
# fraction of its mean per year (0.5%/yr). Using a relative threshold keeps the
# label meaningful whether values are ~0.01 (rates) or ~1e13 (GDP in US$).
TREND_THRESHOLD = 0.005


class AnalysisError(ValueError):
    pass


def classify_trend(years: np.ndarray, values: np.ndarray) -> tuple[str, float]:
    """Return (trend label, slope as a fraction of the mean per year)."""
    if len(values) < 2 or len(np.unique(years)) < 2:
        return "stable", 0.0
    slope = float(np.polyfit(years.astype(float), values, 1)[0])
    scale = abs(float(values.mean()))
    rel = slope / scale if scale > 0 else 0.0
    if rel > TREND_THRESHOLD:
        return "increasing", rel
    if rel < -TREND_THRESHOLD:
        return "decreasing", rel
    return "stable", rel


def analyze(payload: dict, analysis_type: str) -> dict:
    if analysis_type not in ANALYSIS_TYPES:
        raise AnalysisError(f"analysis_type must be one of {sorted(ANALYSIS_TYPES)}")

    records = payload.get("data") or []
    indicator = payload.get("indicator", "unknown")

    df = pd.DataFrame(records, columns=["country", "year", "value"])
    df = df[df["value"].notna()].copy()
    if df.empty:
        raise AnalysisError(f"No non-null values to analyze for {indicator}")
    df["year"] = df["year"].astype(int)
    df["value"] = df["value"].astype(float)

    countries = sorted(df["country"].unique().tolist())
    year_range = [int(df["year"].min()), int(df["year"].max())]

    per_country: dict = {}
    for country in countries:
        cdf = df[df["country"] == country].sort_values("year")
        years = cdf["year"].to_numpy()
        values = cdf["value"].to_numpy()

        trend, rel_slope = classify_trend(years, values)
        first, last = float(values[0]), float(values[-1])
        pct_change = round((last - first) / abs(first) * 100, 2) if first != 0 else None

        per_country[country] = {
            "min": round(float(values.min()), 3),
            "max": round(float(values.max()), 3),
            "mean": round(float(values.mean()), 3),
            "trend": trend,
            "slope_pct_per_year": round(rel_slope * 100, 3),
            "peak_year": int(years[int(np.argmax(values))]),
            "first_year": int(years[0]),
            "last_year": int(years[-1]),
            "pct_change": pct_change,
            "points": int(len(values)),
        }

    top_country = max(per_country, key=lambda c: per_country[c]["mean"])

    notes = []
    if analysis_type == "compare":
        ranked = sorted(per_country.items(), key=lambda kv: kv[1]["mean"], reverse=True)
        notes.append(f"Highest average: {ranked[0][0]} ({ranked[0][1]['mean']})")
        notes.append(f"Lowest average: {ranked[-1][0]} ({ranked[-1][1]['mean']})")
    elif analysis_type == "trend":
        for country, s in per_country.items():
            change = f"{s['pct_change']:+.1f}%" if s["pct_change"] is not None else "n/a"
            notes.append(
                f"{country} is {s['trend']} ({change} from {s['first_year']} to "
                f"{s['last_year']}, peak {s['peak_year']})"
            )
    else:
        for country, s in per_country.items():
            notes.append(f"{country}: min={s['min']}, max={s['max']}, mean={s['mean']}")

    return {
        "indicator": indicator,
        "label": payload.get("label", indicator),
        "analysis_type": analysis_type,
        "countries": countries,
        "year_range": year_range,
        "per_country": per_country,
        "top_country": top_country,
        "notes": notes,
    }


def main() -> int:
    try:
        input_data = json.loads(sys.stdin.read())
        result = analyze(input_data["payload"], input_data["analysis_type"])
    except (AnalysisError, KeyError, json.JSONDecodeError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
