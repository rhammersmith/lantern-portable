#!/usr/bin/env python3
"""Build a GraphHopper routing graph from an OpenStreetMap .pbf with Lantern's routing profiles.

  python tools/build_routes.py REGION.osm.pbf OUT_GRAPH_DIR [--java java] [--jar graphhopper-web.jar] [--heap 6g]

Used by the packs workflow (Linux) and for local tests. On Windows, use build-routes.cmd in the drive folder, which
does the same with the bundled Java. The graph files are platform independent.
"""
import argparse, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("pbf"); ap.add_argument("graph")
ap.add_argument("--java", default="java"); ap.add_argument("--jar", default="graphhopper-web.jar")
ap.add_argument("--heap", default="6g"); ap.add_argument("--logs", default=tempfile.gettempdir())
a = ap.parse_args()
if os.path.exists(os.path.join(a.graph, "properties")):
    sys.exit(f"{a.graph} already has a graph; delete it to rebuild")
tmpl = open(os.path.join(HERE, "..", "runtime-config", "graphhopper.yml"), encoding="utf-8").read()
cfg = (tmpl.replace("@PBF@", os.path.abspath(a.pbf).replace("\\", "/")).replace("@GRAPH@", os.path.abspath(a.graph).replace("\\", "/"))
           .replace("@PORT@", "0").replace("@ADMINPORT@", "0").replace("@LOGS@", os.path.abspath(a.logs).replace("\\", "/")))
with tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False) as f:
    f.write(cfg); path = f.name
rc = subprocess.call([a.java, f"-Xmx{a.heap}", "-XX:+UseParallelGC", "-jar", a.jar, "import", path])
os.remove(path)
sys.exit(rc)
