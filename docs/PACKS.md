# Data packs (routes, places, addresses)

Packs are zip files published as assets on the `packs-california` release, each with a JSON manifest:

```json
{"id": "routes-california", "built": "2026-12-07",
 "files": [{"url": "https://github.com/rhammersmith/lantern-portable/releases/download/packs-california/routes-california.zip.001",
            "dest": "downloads/routes-california.zip.001", "size": 1992294400, "sha256": "..."}],
 "unzip": {"to": "maps", "name": "routes-california.zip"}}
```

The in-app downloader reads the manifest URL from `addons.json`. It downloads each part with resume, checks the size and SHA-256 of each part, joins split parts, unzips the result into `data\maps` (refusing unsafe paths), and restarts the routes service. Packs bigger than 1.9 GB are split, because GitHub release assets must stay under 2 GiB.

## Building them

Run **Actions → "Build California packs" → Run workflow**. It runs on `ubuntu-latest` and:

1. downloads the Geofabrik `california-latest.osm.pbf` (MD5 checked) and the pinned GraphHopper 11.1 jar (SHA-256 checked);
2. builds the graph with Lantern's profiles (`runtime-config/graphhopper.yml`, the same as Lantern's `config.yml`) using `tools/build_routes.py`, then checks a Salinas → Monterey route;
3. builds `places.db` with Lantern's `build_places.py` (osmium + SQLite FTS5);
4. builds `addresses.db` with Lantern's `build_address_index.py` from OpenStreetMap address tags;
5. zips everything with an ODbL notice and uploads it with `tools/make_pack.py` + `gh release upload`.

The graph format doesn't depend on the platform, so a graph built on Linux works with the Windows app as long as the GraphHopper version (11.1) matches.

## Adding government address sources

Lantern's Pi build also merges government address files with clearly free licenses (USDOT NAD r24 CC0, Orange County CC0, San Mateo public domain, Napa PDDL, San Francisco PDDL, San Diego PDDL, LA County open terms, Sacramento and Nevada County CC BY 4.0, Santa Clara city PDDL and Santa Cruz County). See `upstream/docs/ADDRESSES.md` for each source and license. To include them, fetch each one into the TSV layout with `upstream/routing/nad_extract.py`, `county_fetch.py` or `arcgis_fetch.py`, then pass them as `NAME=FILE.tsv` arguments to `build_address_index.py`; earlier sources win duplicates. Keep the CC BY attributions in the pack notice. Skip anything share-alike or without a clear license. The NAD download is several GB, so build that variant on a machine with plenty of disk rather than a GitHub runner.
