#!/bin/bash
# Build a routing graph on this Mac with the bundled Java and GraphHopper (see README, "Routes").
#   ./build-routes.command ~/Downloads/california-latest.osm.pbf            -> data/maps/graph-california
#   ./build-routes.command ~/Downloads/oregon-latest.osm.pbf oregon 8g      -> data/maps/graph-oregon (and Lantern uses it)
# California needs about 6 GB of free RAM for Java and 20-60 minutes. Quit Lantern first.
set -euo pipefail
if [[ $# -lt 1 ]]; then
  echo "Usage: build-routes.command REGION.osm.pbf [name] [java-heap]" >&2
  exit 1
fi
PBF=$1
NAME=${2:-california}
HEAP=${3:-6g}
if [[ ! $NAME =~ ^[a-z0-9_-]+$ ]]; then
  echo "Name must be lower-case letters, digits, - or _" >&2
  exit 1
fi
PBF_DIR=$(cd "$(dirname "$PBF")" && pwd)
PBF_FULL="$PBF_DIR/$(basename "$PBF")"
HERE=$(cd "$(dirname "$0")" && pwd)
BASE=$HERE
cd "$BASE"
GRAPH="data/maps/graph-$NAME"
if [[ -f "$GRAPH/properties" ]]; then
  echo "$GRAPH already exists. Delete that folder to rebuild it." >&2
  exit 1
fi
mkdir -p data/maps data/tmp logs
TMPL=""
for cand in \
  "$BASE/Lantern.app/Contents/Resources/runtime-config/graphhopper.yml" \
  "$BASE/Lantern.app/Contents/Frameworks/runtime-config/graphhopper.yml" \
  "$BASE/runtime-config/graphhopper.yml" \
  "$BASE/app/runtime-config/graphhopper.yml"
do
  if [[ -f $cand ]]; then TMPL=$cand; break; fi
done
if [[ -z $TMPL ]]; then
  echo "graphhopper.yml is missing from Lantern.app." >&2
  exit 1
fi
JAVA=""
for cand in \
  "$BASE/runtime/macos-arm64/jre/bin/java" \
  "$BASE/runtime/macos-arm64/jre/Contents/Home/bin/java" \
  "$BASE/runtime/jre/bin/java"
do
  if [[ -x $cand ]]; then JAVA=$cand; break; fi
done
if [[ -z $JAVA ]]; then
  echo "Bundled Java is missing from runtime/macos-arm64/jre." >&2
  exit 1
fi
JAR="$BASE/runtime/graphhopper/graphhopper-web.jar"
if [[ ! -f $JAR ]]; then
  echo "graphhopper-web.jar is missing from runtime/graphhopper." >&2
  exit 1
fi
# Template values are paths and ports; keep the replacement literal.
awk -v pbf="$PBF_FULL" -v graph="$GRAPH" '
  {
    gsub(/@PBF@/, pbf);
    gsub(/@GRAPH@/, graph);
    gsub(/@PORT@/, "0");
    gsub(/@ADMINPORT@/, "0");
    gsub(/@LOGS@/, "logs");
    print
  }
' "$TMPL" > data/maps/graphhopper-import.yml
echo "Building $GRAPH from $PBF_FULL (Java heap $HEAP). This can take a long time..."
"$JAVA" "-Xmx$HEAP" "-XX:+UseParallelGC" "-Djava.io.tmpdir=data/tmp" -jar "$JAR" import "data/maps/graphhopper-import.yml"
if [[ $NAME != california ]]; then
  PY=$(command -v python3 || command -v python || true)
  if [[ -n $PY ]]; then
    "$PY" - "$NAME" <<'PY'
import json, os, sys
name = sys.argv[1]
path = "data/settings.json"
s = {}
if os.path.exists(path):
    s = json.load(open(path, encoding="utf-8-sig"))
s["graph"] = f"maps/graph-{name}"
with open(path, "w", encoding="utf-8") as f:
    json.dump(s, f, indent=1)
PY
  else
    printf '%s\n' "{\"graph\": \"maps/graph-$NAME\"}" > data/settings.json
  fi
fi
echo "Done. Start Lantern.app and open Routes."
