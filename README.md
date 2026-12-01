# Twenty Years' Notice

**Reproducible spatial analysis behind a Tableau story about Toronto subway accessibility.**

How much farther was the nearest elevator-equipped subway station than the nearest subway station on January 1, 2025? This project combines 2021 Census age counts, dissemination-area (DA) boundaries, TTC station coordinates, and historical accessibility records to estimate that gap for older residents.

[Open the final Tableau workbook](tableau/Twenty_Years_Notice_story_Final.twbx) · [Read the calculation code](scripts/build_access_gap.py) · [View verification results](reports/validation.json)

**Python · Shapely · pyproj · NumPy · Tableau**

The analysis identifies **804 DAs** within 800 metres of a subway station, containing **107,910 residents aged 65+**. Of those residents, **98,555 (91.3%)** live in DAs whose representative point is also within 800 metres of an elevator-equipped station. **19,190** live in DAs with a positive distance gap. The last two measures overlap: a longer distance can still be within 800 metres.

**The deadline:** 57 of 70 stations had full step-free access on January 1, 2025. Red rings identify the 13 that did not.

![Tableau map of January 2025 subway accessibility, with 13 stations highlighted](docs/images/01-deadline-map.jpg)

**Trip access:** the later project snapshot shows 66 accessible stations and 89% of ordered station pairs with accessible endpoints. The interactive map lets readers choose a starting station; the screenshot shows Bloor-Yonge.

![Tableau interactive station map showing step-free trip access from Bloor-Yonge](docs/images/02-trip-access-map.jpg)

These are archived Tableau captures of the map dashboards retained in the final workbook. Their dashboard definitions and map data match the final file; the final story's saved zoom, starting station, and some annotations differ. [Screenshot provenance](docs/images/README.md).

## Reproduce the analysis

Tested with Python 3.12.14. The bundled, compact source snapshots allow the analysis to run offline after dependencies are installed.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build_access_gap.py
python scripts/build_basemap.py
python scripts/verify_outputs.py
```

The verifier checks input checksums, exclusions, station definitions, distance calculations, and headline totals. It compares every field of the recomputed 800 m CSV with the CSV embedded in the final `.twbx`, allowing a numerical tolerance of 0.000001 m for distance values. The rebuilt GeoJSON matches the workbook byte for byte. See the machine-readable [validation report](reports/validation.json).

## Method

1. **Prepare Census data.** Select Toronto and York Region DAs and the published total-age and age-65+ counts. Join the 4,927 source areas by DGUID; exclude 14 with unavailable age counts or non-positive total population. Published zero counts remain valid observations.
2. **Build station sites.** Filter archived TTC GTFS records to subway Lines 1, 2, and 4. Normalise station names and average platform coordinates. Represent Spadina separately by line because only its Line 2 platforms were accessible at the analysis date: 70 stations, 71 sites, 58 elevator-equipped sites. Historical status comes from TTC reports, not current GTFS accessibility flags.
3. **Calculate distance.** Project DA polygons to EPSG:32617, calculate their area centroids, and use an interior point when a centroid lies outside its polygon. Transform the point back to WGS84 and calculate ellipsoidal geodesic distances to every station site. The access gap is `distance_to_nearest_elevator_site − distance_to_nearest_subway_site`.
4. **Aggregate and check sensitivity.** Select DAs within each distance threshold, count each DA once, and weight coverage by its published age-65+ population. Export Tableau-ready CSVs, exclusions, descriptive correlations, and summaries.

| Distance threshold | Included DAs | Residents aged 65+ | Coverage by an elevator-equipped site |
| --- | ---: | ---: | ---: |
| 500 m | 459 | 67,645 | 84.4% |
| 800 m | 804 | 107,910 | 91.3% |
| 1,000 m | 1,023 | 131,480 | 93.5% |

Each row has its own threshold-defined cohort. These are descriptive sensitivity results, not confidence intervals. The 800 m cohort's Pearson correlation between older-population share and added distance is approximately **0.062**; this analysis does not establish systematic age-based deprioritisation.

## Code and outputs

| File | Purpose |
| --- | --- |
| [`prepare_inputs.py`](scripts/prepare_inputs.py) | Filter archived GTFS records; optionally re-extract Census measures from the original national CSV ZIP |
| [`build_access_gap.py`](scripts/build_access_gap.py) | Clean Census values, construct representative points, calculate distances, and aggregate results |
| [`build_basemap.py`](scripts/build_basemap.py) | Preserve 140 City neighbourhood geometries and prepare Tableau join properties |
| [`verify_outputs.py`](scripts/verify_outputs.py) | Check source integrity and compare outputs with the final workbook |
| [`data/processed/`](data/processed/) | Full valid-DA table, 800 m cohort, station sites, highlighted cases, analysis summary, and GeoJSON |
| [`data/inputs/source_provenance.json`](data/inputs/source_provenance.json) | Snapshot descriptions, source links, row counts, and file checksums |

The published code rebuilds the population-access analysis and the map background. Other narrative drawing tables remain embedded in the final workbook; they are not regenerated by these commands. The City neighbourhood background is separate from the Statistics Canada DA polygons used in the population calculation.

## Sources and archive

- [Statistics Canada, 2021 Census Table 98-10-0023-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810002301): published age counts, including confidentiality rounding.
- [Statistics Canada, 2021 digital DA boundaries](https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Digital_boundary_files/MapServer/12): Toronto and York Region polygons.
- [City of Toronto, TTC routes and schedules](https://open.toronto.ca/dataset/ttc-routes-and-schedules/): archived GTFS coordinates. The repository includes filtered source rows from the November 25, 2026 project snapshot, used as coordinate proxies for the January 2025 analysis.
- [TTC, December 2024 Easier Access progress report](https://cdn.ttc.ca/-/media/Project/TTC/DevProto/Documents/Home/Public-Meetings/Board/2024/December-3/5_EA_Phase_III_Project_Status_Update_December_2024.pdf): historical accessibility status; archived PDF included.
- [City of Toronto, neighbourhood boundaries](https://open.toronto.ca/dataset/neighbourhoods/): historical 140-neighbourhood map background.

Original download URLs and SHA-256 checksums are retained in [`download_manifest.json`](data/inputs/download_manifest.json). The repository bundles the previously filtered Census values rather than the approximately 60 MB national ZIP. To independently recreate and compare that extract, download the [original Statistics Canada CSV ZIP](https://www150.statcan.gc.ca/n1/tbl/csv/98100023-eng.zip), then run:

```bash
python scripts/prepare_inputs.py --census-zip /path/to/98100023-eng.zip
```

The current verification used the bundled Census extract. It did not re-download the national ZIP. The original full GTFS feed is also omitted; its filtered subway rows and original checksum are retained. Refreshing a live feed would change the snapshot and is not part of reproducing this historical result. Source data remain subject to their providers' terms and attribution requirements.

## Interpretation

The 800 m cutoff is a study choice applied to straight-line distances. This is not a street-network routing analysis or a population allocation based on buffer intersections. Each DA's entire age-65+ count is assigned to one area-based representative point; that point is not a population-weighted centroid. Platform averages are not station entrances. The analysis combines 2021 residents with January 2025 accessibility status and later coordinate proxies, and excludes elevator outages, slopes, street barriers, buses, destinations, and individual travel needs. Age is not disability status. The final Tableau story also contains a later station-status snapshot; it must not be confused with the January 2025 Census-access analysis.
