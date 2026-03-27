#!/usr/bin/env python3
"""
Analysis script for code-mcp.
Reads a JSON payload from stdin, runs pandas analysis, writes result to stdout.
Input:  { "payload": DataPayload, "analysis_type": "compare"|"trend"|"summary" }
Output: AnalysisSummary JSON
"""
import sys
import json
import pandas as pd
import numpy as np


def analyze(payload: dict, analysis_type: str) -> dict:
    records = payload["data"]
    indicator = payload["indicator"]

    df = pd.DataFrame(records)
    df = df[df["value"].notnull()].copy()
    df["year"] = df["year"].astype(int)
    df["value"] = df["value"].astype(float)

    countries = sorted(df["country"].unique().tolist())
    year_range = [int(df["year"].min()), int(df["year"].max())]

    per_country: dict = {}
    for country in countries:
        cdf = df[df["country"] == country].sort_values("year")
        values = cdf["value"].values

        if len(values) > 1:
            slope = float(np.polyfit(range(len(values)), values, 1)[0])
            if slope > 0.05:
                trend = "increasing"
            elif slope < -0.05:
                trend = "decreasing"
            else:
                trend = "stable"
        else:
            trend = "stable"

        peak_idx = int(np.argmax(values))
        peak_year = int(cdf.iloc[peak_idx]["year"])

        per_country[country] = {
            "min": round(float(values.min()), 3),
            "max": round(float(values.max()), 3),
            "mean": round(float(values.mean()), 3),
            "trend": trend,
            "peak_year": peak_year,
        }

    top_country = max(per_country.keys(), key=lambda c: per_country[c]["mean"])

    notes = []
    if analysis_type == "compare":
        sorted_by_mean = sorted(
            per_country.items(), key=lambda x: x[1]["mean"], reverse=True
        )
        notes.append(
            f"Highest average: {sorted_by_mean[0][0]} ({sorted_by_mean[0][1]['mean']})"
        )
        notes.append(
            f"Lowest average: {sorted_by_mean[-1][0]} ({sorted_by_mean[-1][1]['mean']})"
        )
    elif analysis_type == "trend":
        for country, stats in per_country.items():
            notes.append(
                f"{country} trend is {stats['trend']} (peak: {stats['peak_year']})"
            )
    else:  # summary
        for country, stats in per_country.items():
            notes.append(
                f"{country}: min={stats['min']}, max={stats['max']}, mean={stats['mean']}"
            )

    return {
        "indicator": indicator,
        "countries": countries,
        "year_range": year_range,
        "per_country": per_country,
        "top_country": top_country,
        "notes": notes,
    }


if __name__ == "__main__":
    raw = sys.stdin.read()
    input_data = json.loads(raw)
    result = analyze(input_data["payload"], input_data["analysis_type"])
    print(json.dumps(result))
