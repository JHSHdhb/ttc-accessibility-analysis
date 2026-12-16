# Twenty Years' Notice

**How Toronto's subway missed Ontario's 2025 accessibility deadline, and who waited longest**

On January 1, 2025, **57 of 70 TTC subway stations** had full step-free access. The seven-part Tableau story follows a trip from Bloor-Yonge to Old Mill, traces the rollout of elevators and asks how much farther the nearest elevator was for older residents living near the subway.

**[Read the story (7-page PDF)](docs/images/Tableau_Story_1-7.pdf)** · [Download the slides (PPTX)](docs/images/INF451%20DA3%20-%20Twenty%20Years%27%20Notice%20-%20Slides.pptx?raw=true) · [Download the Tableau workbook (TWBX)](tableau/Twenty%20Years%27%20Notice%20-%20Tableau%20Workbook.twbx?raw=true)

Open **Twenty Years' Notice** in Tableau to choose a year on page 2, compare stations by line on page 5 or pick a starting station on page 7. The [page previews](docs/images/) and PDF show the seven story pages from slides 2–8. The PowerPoint also includes a title slide.

## How far was the nearest elevator?

Page 6 combines 2021 Census counts with station access on January 1, 2025. The analysis covers **804 dissemination areas (DAs)** whose representative points were within 800 metres of a subway station. They were home to **107,910 residents aged 65+**.

- **98,555 (91.3%)** lived in areas within 800 metres of a station with elevators.
- **19,190** lived in areas where the nearest station with elevators was farther away than the nearest subway station. These groups overlap because the farther station can still be within 800 metres.

[![Page 6 shows the extra straight-line distance to an elevator by the share of residents aged 65+. The three red circles mark areas near Islington and Warden.](docs/images/06-the-access-gap.png)](docs/images/06-the-access-gap.png)

The [three highlighted areas](data/processed/highlighted_cases.csv) have the most residents aged 65+ among DAs with a distance gap over 500 metres. Two share the same nearest station.

| Census DA | Residents aged 65+ | Nearest station | Nearest station with elevators | Extra distance |
| --- | ---: | --- | --- | ---: |
| 35204101 | 1,180 | Islington | Kipling | 592 m |
| 35203521 | 655 | Warden | Victoria Park | 1,429 m |
| 35204668 | 485 | Islington | Royal York | 910 m |

[Read the calculation code](scripts/build_access_gap.py) · [View verification results](reports/validation.json)

## Reproduce the analysis

Tested with Python 3.12.16. The bundled source snapshots let you run the analysis offline after installing the dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build_access_gap.py
python scripts/build_basemap.py
python scripts/verify_outputs.py
```

The verifier checks source checksums, exclusions, station definitions, distances, totals and the three highlighted areas. It compares every field of the 800 m CSV with the packaged Tableau data, allowing a tolerance of 0.000001 m for distances. The rebuilt GeoJSON matches the workbook byte for byte. The [validation report](reports/validation.json) records the workbook name, SHA-256 checksum and results.

## Method

1. **Prepare Census data.** Join 4,927 Toronto and York Region DAs to published Census age counts by DGUID. Exclude 14 areas with unavailable counts or non-positive total population. Keep published zero counts for residents aged 65+.
2. **Build station sites.** Filter archived TTC GTFS records to subway Lines 1, 2 and 4. Normalise station names and average platform coordinates. Use TTC reports to establish historical accessibility. Only Spadina's Line 2 platforms had elevator access on the study date, so its two lines count as separate sites. This gives 71 sites across 70 stations, with elevators at 58 sites.
3. **Calculate distance.** Project DA polygons to EPSG:32617, calculate their area centroids, and use an interior point when a centroid lies outside its polygon. Transform the point back to WGS84 and calculate ellipsoidal geodesic distances to every station site. The access gap is `distance_to_nearest_elevator_site − distance_to_nearest_subway_site`.
4. **Aggregate and check sensitivity.** Select DAs within each distance threshold, count each DA once, and weight coverage by its published age-65+ population. Export Tableau-ready CSVs, exclusions, descriptive correlations, and summaries.

| Distance threshold | Included DAs | Residents aged 65+ | Coverage by an elevator-equipped site |
| --- | ---: | ---: | ---: |
| 500 m | 459 | 67,645 | 84.4% |
| 800 m | 804 | 107,910 | 91.3% |
| 1,000 m | 1,023 | 131,480 | 93.5% |

Each cutoff changes which areas enter the calculation. Within the 800 m cohort, the share of residents aged 65+ and the extra distance to an elevator had a weak correlation (Pearson's **r = 0.062**). This analysis cannot establish how the TTC prioritised stations.

## Code and outputs

| File | Purpose |
| --- | --- |
| [`prepare_inputs.py`](scripts/prepare_inputs.py) | Package archived sources and Tableau label boxes, or re-extract Census measures from the national CSV ZIP |
| [`build_access_gap.py`](scripts/build_access_gap.py) | Clean Census values, construct representative points, calculate distances, and aggregate results |
| [`build_basemap.py`](scripts/build_basemap.py) | Combine 140 City neighbourhood geometries with 48 [Tableau label boxes](data/inputs/tableau_label_boxes.geojson) |
| [`verify_outputs.py`](scripts/verify_outputs.py) | Check source integrity and compare outputs with the final workbook |
| [`data/processed/`](data/processed/) | Full valid-DA table, 800 m cohort, station sites, highlighted cases, analysis summary, and GeoJSON |
| [`data/inputs/source_provenance.json`](data/inputs/source_provenance.json) | Snapshot descriptions, source links, row counts, and file checksums |

The scripts rebuild the population analysis and the map background. The background includes 48 label boxes extracted from the workbook for pages 2 and 7. Only Statistics Canada DA polygons enter the population calculations. The workbook also contains the station map, rollout and wait-time tables used on the other pages.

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

The 800 m cutoff measures straight-line distance. Each DA's entire age-65+ count is assigned to one area-based point, and station locations use average platform coordinates. Actual walking or rolling distances depend on entrances, slopes and street barriers. The estimates also exclude elevator outages, bus connections, destinations and individual travel needs. Age alone cannot establish who needs step-free access.

Page 7 uses the **November 25, 2026** snapshot, when 66 of 70 stations had full step-free access. Its 89% figure gives the share of distinct station pairs with elevators at both ends. Each pair has equal weight regardless of ridership. The population analysis on page 6 uses **January 1, 2025** throughout.
