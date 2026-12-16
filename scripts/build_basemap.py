#!/usr/bin/env python3
"""Rebuild the exact land.geojson embedded in the final Tableau workbook.

The City's 140 neighbourhoods and the workbook's 48 label boxes are for display.
Population analysis uses separate Statistics Canada DA polygons.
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
    boxes = json.loads((ROOT / "data/inputs/tableau_label_boxes.geojson").read_text(encoding="utf-8"))
    assert len(boxes["features"]) == 48
    features.extend(boxes["features"])
    output = ROOT / "data/processed/land.geojson"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    print("Rebuilt land.geojson: 140 neighbourhoods and 48 Tableau label boxes")


if __name__ == "__main__":
    main()
