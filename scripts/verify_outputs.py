#!/usr/bin/env python3
"""Check source integrity, analysis invariants, and the final workbook's data.

Numeric comparisons tolerate floating point differences across PROJ/GEOS builds.
The report also records byte-level equality, a stricter check in the tested setup.
This script reads outputs and writes reports/validation.json; it does not fix data.
"""
import csv
import gzip
import hashlib
import io
import json
import math
import platform
import zipfile
from pathlib import Path

import numpy
import pyproj
import shapely

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/processed"
INPUTS = ROOT / "data/inputs"
NUMERIC = {
    "share_65_plus", "representative_lon", "representative_lat", "land_area_sq_km",
    "nearest_subway_m", "elevator_distance_m", "access_gap_m", "full_station_elevator_distance_m",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    checks = []

    def check(name, passed, **details):
        checks.append({"check": name, "passed": bool(passed), **details})
        print(f"{'PASS' if passed else 'FAIL'} {name}")

    provenance = json.loads((INPUTS / "source_provenance.json").read_text())
    mismatches = [name for name, expected in provenance["files"].items()
                  if not (INPUTS / name).exists() or sha256((INPUTS / name).read_bytes()) != expected]
    check("Archived input checksums", not mismatches, mismatches=mismatches)

    all_rows = read_csv(OUT / "da_access_gap_all.csv")
    cohort = read_csv(OUT / "da_access_gap_800m.csv")
    sites = read_csv(OUT / "station_sites_jan2025.csv")
    summary = json.loads((OUT / "analysis_summary.json").read_text())
    with gzip.open(INPUTS / "da_boundaries_toronto_york.geojson.gz", "rt") as stream:
        source_ids = {f["properties"]["DAUID"] for f in json.load(stream)["features"]}
    valid_ids = {r["DAUID"] for r in all_rows}
    excluded_ids = {r["DAUID"] for r in summary["excluded"]}
    check("4,927 source DAs accounted for", len(all_rows) == len(valid_ids) == 4913
          and len(excluded_ids) == 14 and not valid_ids & excluded_ids
          and valid_ids | excluded_ids == source_ids)
    check("804 unique DAs selected by the 800 m threshold", len(cohort) == 804
          and {r["DAUID"] for r in cohort} == {r["DAUID"] for r in all_rows if float(r["nearest_subway_m"]) <= 800})
    check("71 station sites, 70 stations, 58 elevator sites", len(sites) == 71
          and len({s["station"] for s in sites}) == 70
          and sum(int(s["elevator_access_2025_01_01"]) for s in sites) == 58)
    check("Spadina's two lines have different historical accessibility", {
        r["site"]: int(r["elevator_access_2025_01_01"]) for r in sites if r["station"] == "Spadina"
    } == {"Spadina (Line 1)": 0, "Spadina (Line 2)": 1})
    check("Distances and threshold flags are internally consistent", all(
        float(r["elevator_distance_m"]) >= float(r["nearest_subway_m"]) - 1e-6
        and math.isclose(float(r["access_gap_m"]), float(r["elevator_distance_m"]) - float(r["nearest_subway_m"]), abs_tol=1e-6)
        and int(r["within_800m"]) == int(float(r["nearest_subway_m"]) <= 800)
        and int(r["elevator_within_800m"]) == int(float(r["elevator_distance_m"]) <= 800)
        for r in all_rows))
    older = sum(int(r["population_65_plus"]) for r in cohort)
    covered = sum(int(r["population_65_plus"]) for r in cohort if float(r["elevator_distance_m"]) <= 800)
    gap = sum(int(r["population_65_plus"]) for r in cohort if float(r["access_gap_m"]) > 1e-6)
    check("Headline results: 107,910 older residents; 98,555 covered; 19,190 with a distance gap",
          (older, covered, gap) == (107910, 98555, 19190)
          and math.isclose(summary["baseline"]["coverage_pct"], covered / older * 100, abs_tol=1e-9))
    check("Published zero remains an observed zero", sum(int(r["population_65_plus"]) == 0 for r in cohort) == 1)

    label_source = provenance["tableau_label_boxes"]
    workbook = ROOT / label_source["source"]
    workbook_sha256 = sha256(workbook.read_bytes())
    check("Tableau workbook matches the recorded label source", workbook_sha256 == label_source["workbook_sha256"])
    with zipfile.ZipFile(workbook) as archive:
        check("Final Tableau package ZIP integrity", archive.testzip() is None)
        embedded = archive.read("Data/climax_2025/da_access_gap_800m.csv")
        reference = list(csv.DictReader(io.StringIO(embedded.decode("utf-8"), newline="")))
        expected = {r["DAUID"]: r for r in reference}
        mismatches = []
        for row in cohort:
            other = expected.get(row["DAUID"], {})
            for key, value in row.items():
                if key in NUMERIC and key in other:
                    same = math.isclose(float(value), float(other[key]), rel_tol=1e-12, abs_tol=1e-6)
                else:
                    same = value == other.get(key)
                if not same:
                    mismatches.append({"DAUID": row["DAUID"], "column": key})
        check("Recomputed CSV matches every field of the final workbook input",
              len(expected) == len(reference) == len(cohort) and not mismatches
              and set(reference[0]) == set(cohort[0]), mismatches=mismatches[:20],
              byte_identical=embedded == (OUT / "da_access_gap_800m.csv").read_bytes())
        cases = read_csv(OUT / "highlighted_cases.csv")
        highlighted = sorted((r for r in cohort if r["case_number"]), key=lambda r: r["case_number"])
        check("Three highlighted areas match story point 6 in rank order",
              len(cases) == 3 and cases == highlighted
              and [r["DAUID"] for r in cases] == [r["DAUID"] for r in summary["cases"]]
              and all(expected.get(r["DAUID"], {}).get("case_number") == str(i)
                      for i, r in enumerate(cases, 1)),
              dauids=[r["DAUID"] for r in cases])
        land = archive.read(label_source["member"])
        generated_land = (OUT / "land.geojson").read_bytes()
        features = json.loads(land)["features"]
        boxes = sum(f["properties"]["nb_name"].startswith("box|") for f in features)
        check("Rebuilt basemap matches the final workbook", json.loads(land) == json.loads(generated_land)
              and len(features) - boxes == 140 and boxes == 48, byte_identical=land == generated_land,
              feature_count=len(features), neighbourhoods=len(features) - boxes, label_boxes=boxes)

    report = {
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "workbook": workbook.relative_to(ROOT).as_posix(),
        "workbook_sha256": workbook_sha256,
        "environment": {"python": platform.python_version(), "numpy": numpy.__version__,
                        "shapely": shapely.__version__, "pyproj": pyproj.__version__},
        "verification_scope": "Recomputed the 800 m cohort from bundled sources and compared it with the packaged Tableau data. The basemap includes archived Tableau label boxes. Downloading the national Census ZIP is optional.",
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/validation.json").write_text(json.dumps(report, indent=2) + "\n")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
