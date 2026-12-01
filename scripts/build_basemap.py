#!/usr/bin/env python3
"""Rebuild the exact land.geojson embedded in the final Tableau workbook.

The City's historical 140 neighbourhood polygons are a visual background only.
Population analysis uses separate Statistics Canada DA polygons. The original
workbook's blank nb_name field is preserved for exact compatibility.
"""
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with gzip.open(ROOT / "data/inputs/neighbourhoods_140.geojson.gz", "rt", encoding="utf-8") as source:
        collection = json.load(source)
    assert len(collection["features"]) == 140
    features = [
        {"type": "Feature", "properties": {"nb_link": "map", "nb_name": ""}, "geometry": f["geometry"]}
        for f in collection["features"]
    ]
    output = ROOT / "data/processed/land.geojson"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    print("Rebuilt land.geojson: 140 unchanged source geometries")


if __name__ == "__main__":
    main()
