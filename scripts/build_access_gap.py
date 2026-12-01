#!/usr/bin/env python3
"""Reproducible 2021 Census DA / 2025-01-01 TTC access-gap analysis.

Run with Python 3 + numpy, shapely, pyproj. Uses archived source extracts in
data/inputs and writes data/processed. No current GTFS accessibility flags are used.
Adapted from the analysis script that generated the final Tableau input.
"""
import csv
import gzip
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from pyproj import Geod, Transformer
from shapely.geometry import shape
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/processed'
RAW = ROOT / 'data/inputs'
STATUS_URL = 'https://cdn.ttc.ca/-/media/Project/TTC/DevProto/Documents/Home/Public-Meetings/Board/2024/December-3/5_EA_Phase_III_Project_Status_Update_December_2024.pdf'
AGE_URL = 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810002301'
LATE = {'High Park', 'Greenwood', 'Rosedale', 'Christie', 'Summerhill', 'College',
        'Lawrence', 'Museum', 'Spadina', 'King', 'Islington', 'Warden', 'Old Mill'}
ALIASES = {'TMU': 'Dundas', 'Cedarvale': 'Eglinton West', 'Bloor': 'Bloor-Yonge', 'Yonge': 'Bloor-Yonge'}


def write_csv(name, rows):
    with (OUT / name).open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def norm(s):
    s = s.replace('’', "'").replace('.', '').replace('–', '-').strip()
    return ALIASES.get(s, s)


def station_sites():
    z = zipfile.ZipFile(RAW / 'ttc_gtfs.zip')
    reader = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), encoding='utf-8-sig'))
    route_lines = {r['route_id']: r['route_short_name'] for r in reader('routes.txt')
                   if r['route_type'] == '1' and r['route_short_name'] in {'1', '2', '4'}}
    trips = {r['trip_id']: route_lines[r['route_id']] for r in reader('trips.txt') if r['route_id'] in route_lines}
    stop_lines = defaultdict(set)
    for r in reader('stop_times.txt'):
        if r['trip_id'] in trips:
            stop_lines[r['stop_id']].add(trips[r['trip_id']])
    groups = defaultdict(list)
    for r in reader('stops.txt'):
        if r['stop_id'] not in stop_lines:
            continue
        match = re.match(r'^(.*?)(?: Station)? - .*Platform.*$', r['stop_name'])
        assert match, r
        name = norm(match[1])
        if name == 'Spadina':
            assert len(stop_lines[r['stop_id']]) == 1
            site = name + ' (Line ' + next(iter(stop_lines[r['stop_id']])) + ')'
        else:
            site = name
        groups[site].append((r, stop_lines[r['stop_id']]))
    rows = []
    for site, stops in sorted(groups.items()):
        name = 'Spadina' if site.startswith('Spadina (') else site
        accessible = name not in LATE or site == 'Spadina (Line 2)'
        rows.append(dict(site=site, station=name, lines='/'.join(sorted(set.union(*(s[1] for s in stops)))),
                         longitude=float(np.mean([float(s[0]['stop_lon']) for s in stops])),
                         latitude=float(np.mean([float(s[0]['stop_lat']) for s in stops])),
                         elevator_access_2025_01_01=int(accessible),
                         fully_accessible_station_2025_01_01=int(name not in LATE),
                         platform_stop_ids=';'.join(s[0]['stop_id'] for s in stops),
                         coordinate_method='Mean of subway platform coordinates; Spadina split by line',
                         status_source=STATUS_URL,
                         status_note='Existing Line 2 elevators; Line 1 elevators opened 2026-09-29' if name == 'Spadina' else ''))
    assert len(rows) == 71 and len({r['station'] for r in rows}) == 70
    assert sum(r['elevator_access_2025_01_01'] for r in rows) == 58
    assert sum(r['fully_accessible_station_2025_01_01'] for r in rows) == 57
    write_csv('station_sites_jan2025.csv', rows)
    return rows


def census():
    cache = RAW / 'census_age_toronto_york.json'
    if not cache.exists():
        raise FileNotFoundError('Missing Census extract. Run prepare_inputs.py --census-zip PATH.')
    return json.loads(cache.read_text())


def ranks(x):
    order = np.argsort(x)
    result = np.empty(len(x), dtype=float)
    i = 0
    while i < len(x):
        j = i + 1
        while j < len(x) and x[order[j]] == x[order[i]]:
            j += 1
        result[order[i:j]] = (i + j - 1) / 2
        i = j
    return result


def metrics(rows, threshold, distance='elevator_distance_m'):
    cohort = [r for r in rows if r['nearest_subway_m'] <= threshold]
    total = sum(r['population_65_plus'] for r in cohort)
    covered = sum(r['population_65_plus'] for r in cohort if r[distance] <= threshold)
    gap_people = sum(r['population_65_plus'] for r in cohort if r[distance] - r['nearest_subway_m'] > 1e-6)
    return dict(threshold_m=threshold, da_count=len(cohort), population_65_plus=total,
                population_all_ages=sum(r['population_total_age'] for r in cohort),
                covered_65_plus=covered, coverage_pct=covered / total * 100,
                extra_distance_65_plus=gap_people, extra_distance_da_count=sum(r[distance] - r['nearest_subway_m'] > 1e-6 for r in cohort))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sites = station_sites()
    ages = census()
    with gzip.open(RAW / 'da_boundaries_toronto_york.geojson.gz', 'rt', encoding='utf-8') as source:
        geo = json.load(source)
    assert not geo.get('exceededTransferLimit')
    assert len(geo['features']) == len(ages) == 4927
    assert {f['properties']['DGUID'] for f in geo['features']} == set(ages), 'Census/boundary key mismatch'
    assert len({f['properties']['DAUID'] for f in geo['features']}) == len(geo['features'])
    geod = Geod(ellps='WGS84')
    to_utm = Transformer.from_crs(4326, 32617, always_xy=True).transform
    to_wgs = Transformer.from_crs(32617, 4326, always_xy=True).transform
    lons = np.array([s['longitude'] for s in sites])
    lats = np.array([s['latitude'] for s in sites])
    accessible = np.array([s['elevator_access_2025_01_01'] for s in sites], dtype=bool)
    fully = np.array([s['fully_accessible_station_2025_01_01'] for s in sites], dtype=bool)
    rows, excluded = [], []
    for f in geo['features']:
        props = f['properties']
        a = ages[props['DGUID']]
        try:
            population, older = int(a['Total - Age']), int(a['65 years and over'])
        except (ValueError, KeyError):
            excluded.append(dict(DAUID=props['DAUID'], reason='Age count unavailable/suppressed', published=a))
            continue
        if population <= 0:
            excluded.append(dict(DAUID=props['DAUID'], reason='Non-positive total age population', published=a))
            continue
        geom = transform(to_utm, shape(f['geometry']))
        assert geom.is_valid
        point = geom.centroid
        method = 'Area centroid (UTM 17N)'
        if not geom.covers(point):
            point = geom.representative_point()
            method = 'Interior point (centroid outside DA)'
        lon, lat = to_wgs(point.x, point.y)
        ds = np.asarray(geod.inv(np.full(len(sites), lon), np.full(len(sites), lat), lons, lats)[2])
        i, j, k = int(ds.argmin()), int(np.where(accessible, ds, np.inf).argmin()), int(np.where(fully, ds, np.inf).argmin())
        gap = float(ds[j] - ds[i])
        assert gap >= -1e-6
        rows.append(dict(DAUID=props['DAUID'], DGUID=props['DGUID'],
                         municipality='Toronto' if props['DAUID'].startswith('3520') else 'York Region',
                         population_total_age=population, population_65_plus=older,
                         share_65_plus=older / population, representative_lon=lon, representative_lat=lat,
                         representative_method=method, land_area_sq_km=props['LANDAREA'],
                         nearest_subway=sites[i]['site'], nearest_subway_m=float(ds[i]),
                         nearest_elevator_station=sites[j]['site'], elevator_distance_m=float(ds[j]),
                         access_gap_m=max(0, gap), full_station_elevator_distance_m=float(ds[k]),
                         within_800m=int(ds[i] <= 800), elevator_within_800m=int(ds[j] <= 800),
                         case_number='', case_label='', status_date='2025-01-01', census_year=2021))
    assert len({r['DAUID'] for r in rows}) == len(rows)
    included = [r for r in rows if r['within_800m']]
    m = metrics(rows, 800)
    cohort_share = m['population_65_plus'] / m['population_all_ages']
    # Three illustrative DAs, chosen reproducibly: above the cohort-wide age share,
    # at least 500 m added distance; largest older population, distinct nearest stations.
    candidates = sorted([r for r in included if r['share_65_plus'] >= cohort_share and r['access_gap_m'] >= 500],
                        key=lambda r: (-r['population_65_plus'], -r['access_gap_m'], r['DAUID']))
    cases, used = [], set()
    for r in candidates:
        if r['nearest_subway'] in used:
            continue
        used.add(r['nearest_subway'])
        r['case_number'] = str(len(cases) + 1)
        r['case_label'] = r['case_number'] + '  ' + r['nearest_subway'] + ' area'
        cases.append(r)
        if len(cases) == 3:
            break
    assert len(cases) == 3
    write_csv('da_access_gap_all.csv', rows)
    write_csv('da_access_gap_800m.csv', included)
    write_csv('highlighted_cases.csv', cases)
    x = np.array([r['share_65_plus'] for r in included])
    y = np.array([r['access_gap_m'] for r in included])
    manifest = json.loads((RAW / 'download_manifest.json').read_text())
    for p in [RAW / 'ttc_easier_access_dec2024.pdf']:
        manifest.append(dict(file=p.name, url=STATUS_URL, bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    input_provenance = json.loads((RAW / 'source_provenance.json').read_text())
    summary = dict(baseline=m, sensitivity=[metrics(rows, t) for t in (500, 800, 1000)],
                   input_provenance=input_provenance,
                   fully_accessible_station_sensitivity=metrics(rows, 800, 'full_station_elevator_distance_m'),
                   population_weighted_age_share=cohort_share,
                   pearson_r=float(np.corrcoef(x, y)[0, 1]), spearman_rho=float(np.corrcoef(ranks(x), ranks(y))[0, 1]),
                   max_gap_m=float(y.max()), max_age_share=float(x.max()),
                   older_population_zero_da_count=sum(r['population_65_plus'] == 0 for r in included),
                   geographic_da_count=len(geo['features']), valid_population_da_count=len(rows), excluded=excluded,
                   cases=cases, sources=manifest,
                   methods=dict(population='Published 2021 Census Table 98-10-0023-01: Total - Gender, Total - Age and 65 years and over. 100% data; random rounding in published counts.',
                                point='Centroid of the 2021 digital DA polygon in EPSG:32617; interior point if centroid is outside. Computed area representative point, NOT a population-weighted or official GAF representative point.',
                                distances='WGS84 ellipsoidal straight-line geodesic metres to platform-average station proxies; not entrances or walking/rolling routes.',
                                station_geometry='Current public TTC GTFS used ONLY for coordinates on Lines 1/2/4. January 2025 station names restored. Spadina represented by two line-specific sites; all other interchanges counted once.',
                                status='December 3, 2024 TTC report pp1-2 and Appendix A p12; January 30, 2025 ACAT minutes confirm High Park is next. Spadina Line 2 accessible since 1997; Line 1 opened September 29, 2026. 57 fully accessible stations plus existing Spadina Line 2.',
                                cohort='Toronto and York Region 2021 DAs whose representative point is within 800 m of any subway site. Each DA counted once. All its age-65+ population assigned to that point; no areal population interpolation.',
                                coverage='Sum(age65+) where nearest elevator-equipped site <=800 m / sum(age65+) where nearest any subway site <=800 m.',
                                extra_distance='Sum(age65+) among included DAs with d_elevator > d_any (numerical tolerance 1e-6 m). Does not imply every resident needs step-free access or uses the subway.',
                                cases='Among included DAs with age65+ share at least cohort-wide share and gap >=500 m: largest age65+ populations, one per nearest station; top three.',
                                limitations='Ecological spatial estimate with 2021 residents and January 2025 infrastructure. Ignores elevator outages, accessible buses, trip destinations, route connectivity, street obstacles, slopes, entrance position and within-DA population distribution. Age is not disability status. Associations are descriptive, not causal.',
                                census_source=AGE_URL,
                                spadina_sources=['https://cdn.ttc.ca/-/media/Project/TTC/DevProto/Documents/Home/Public-Meetings/Board/2010/February-17/Reports/Accessible_Transit_S.pdf', 'https://www.ttc.ca/about-the-ttc/projects-and-plans/Spadina'],
                                january_verification='https://www.ttc.ca/All-public-meetings/advisory-committee-on-accessible-transit---acat/2025/Meeting-415-January-30'))
    (OUT / 'analysis_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ['baseline', 'sensitivity', 'pearson_r', 'spearman_rho']}, indent=2))


if __name__ == '__main__':
    main()
