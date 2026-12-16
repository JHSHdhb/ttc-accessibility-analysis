#!/usr/bin/env python3
"""Package source snapshots, or re-extract the Census subset from its national ZIP.

The normal analysis runs offline from the compact snapshots in data/inputs.
--project-dir is only needed to reconstruct those snapshots from the original
project archive. --census-zip independently re-extracts the two Census measures.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data/inputs"
CENSUS_SHA256 = "509a95ea47c3bb1b2bf956e66659c847e0fe34aa40d6ea78387f286c7f0223cb"


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_label_boxes():
    """Archive the Tableau annotations separately from the City's boundaries."""
    workbook = ROOT / "tableau/Twenty Years' Notice - Tableau Workbook.twbx"
    member = "Data/story/land.geojson"
    with zipfile.ZipFile(workbook) as archive:
        features = json.loads(archive.read(member))["features"]
    boxes = [f for f in features if f["properties"]["nb_name"].startswith("box|")]
    if len(boxes) != 48:
        raise ValueError(f"Expected 48 Tableau label boxes, found {len(boxes)}")
    labels = INPUTS / "tableau_label_boxes.geojson"
    labels.write_text(json.dumps({"type": "FeatureCollection", "features": boxes}) + "\n", encoding="utf-8")
    return {
        "source": workbook.relative_to(ROOT).as_posix(),
        "member": member,
        "workbook_sha256": sha256(workbook),
        "selection": "48 features with nb_name starting with 'box|', in workbook order. These are label backgrounds for story points 2 and 7.",
    }


def extract_census(path):
    """Select Toronto/York DAs and published total/65+ counts; keep suppression."""
    if sha256(path) != CENSUS_SHA256:
        raise ValueError("Census source checksum differs from the archived 2021 table")
    data = defaultdict(dict)
    with zipfile.ZipFile(path) as archive:
        with archive.open("98100023.csv") as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")):
                dguid = row["DGUID"]
                age = row["Age (in single years), average age and median age (128)"]
                if dguid.startswith(("2021S05123520", "2021S05123519")) and age in {
                    "Total - Age", "65 years and over"
                }:
                    if age in data[dguid]:
                        raise ValueError(f"Duplicate Census measure: {dguid} / {age}")
                    data[dguid][age] = row["Gender (3):Total - Gender[1]"]
    if len(data) != 4927:
        raise ValueError(f"Expected 4,927 DAs; found {len(data):,}")
    output = INPUTS / "census_age_toronto_york.json"
    if output.exists():
        if json.loads(output.read_text()) != data:
            raise ValueError("Re-extracted Census data differ from the committed snapshot")
    else:
        output.write_text(json.dumps(data), encoding="utf-8")
    print("Census extract verified: 4,927 DAs from the original national CSV")


def subset_gtfs(source, target):
    """Retain source rows for subway Lines 1, 2, 4; never use access flags."""
    with zipfile.ZipFile(source) as archive:
        def read(name):
            return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig"))

        routes = [r for r in read("routes.txt")
                  if r["route_type"] == "1" and r["route_short_name"] in {"1", "2", "4"}]
        route_ids = {r["route_id"] for r in routes}
        trips = [r for r in read("trips.txt") if r["route_id"] in route_ids]
        trip_ids = {r["trip_id"] for r in trips}
        times = [r for r in read("stop_times.txt") if r["trip_id"] in trip_ids]
        stop_ids = {r["stop_id"] for r in times}
        stops = [r for r in read("stops.txt") if r["stop_id"] in stop_ids]
    contents = {"routes.txt": routes, "trips.txt": trips, "stop_times.txt": times, "stops.txt": stops}
    with zipfile.ZipFile(target, "w") as archive:
        for name, rows in contents.items():
            text = io.StringIO(newline="")
            writer = csv.DictWriter(text, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 25, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.getvalue().encode("utf-8"))
    return {name: len(rows) for name, rows in contents.items()}


def package_project(project):
    raw = project / "tableau/data/climax_2025/raw"
    manifest = json.loads((raw / "download_manifest.json").read_text())
    expected = {item["file"]: item["sha256"] for item in manifest}
    for name in ["ttc_gtfs.zip", "da_boundaries_toronto_york.geojson"]:
        if sha256(raw / name) != expected[name]:
            raise ValueError(f"Original archive checksum mismatch: {name}")
    counts = subset_gtfs(raw / "ttc_gtfs.zip", INPUTS / "ttc_gtfs.zip")
    for source, name in [
        (raw / "da_boundaries_toronto_york.geojson", "da_boundaries_toronto_york.geojson.gz"),
        (project / "data_audit_2026-11-26/raw_sources/city_historical_140.geojson", "neighbourhoods_140.geojson.gz"),
    ]:
        (INPUTS / name).write_bytes(gzip.compress(source.read_bytes(), mtime=0))
    for name in ["census_age_toronto_york.json", "ttc_easier_access_dec2024.pdf", "download_manifest.json"]:
        shutil.copyfile(raw / name, INPUTS / name)
    city = next(x for x in json.loads((project / "data_audit_2026-11-26/fresh_downloads.json").read_text())
                if x["file"] == "city_historical_140.geojson")
    label_boxes = extract_label_boxes()
    provenance = {
        "snapshot_date": "2026-11-25",
        "gtfs_subset_rows": counts,
        "gtfs_note": "Filtered source rows for Lines 1/2/4; geometry only. Original feed SHA256 is in download_manifest.json.",
        "census_note": "Previously extracted published values, preserving suppression symbols. Re-extraction code and original national ZIP checksum are provided. The national ZIP is not bundled.",
        "census_original_sha256": CENSUS_SHA256,
        "city_basemap": city,
        "tableau_label_boxes": label_boxes,
        "files": {p.name: sha256(p) for p in sorted(INPUTS.iterdir()) if p.is_file() and p.name != "source_provenance.json"},
    }
    (INPUTS / "source_provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(json.dumps({"packaged_inputs": len(provenance["files"]), "gtfs_rows": counts}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, help="Original da3 project archive")
    parser.add_argument("--census-zip", type=Path, help="Downloaded Statistics Canada 98100023-eng.zip")
    args = parser.parse_args()
    if not (args.project_dir or args.census_zip):
        parser.error("Choose --project-dir or --census-zip; analysis itself needs neither")
    INPUTS.mkdir(parents=True, exist_ok=True)
    if args.project_dir:
        package_project(args.project_dir.resolve())
    if args.census_zip:
        extract_census(args.census_zip)


if __name__ == "__main__":
    main()
