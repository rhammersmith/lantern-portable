# Build a routing graph on this computer with the bundled Java and GraphHopper (see README, "Routes").
#   build-routes.cmd C:\Downloads\california-latest.osm.pbf            -> data\maps\graph-california
#   build-routes.cmd C:\Downloads\oregon-latest.osm.pbf oregon 8g      -> data\maps\graph-oregon (and Lantern uses it)
# California needs about 6 GB of free RAM for Java and 20-60 minutes. Quit Lantern first.
param([Parameter(Mandatory = $true)][string]$Pbf, [string]$Name = "california", [string]$Heap = "6g")
$ErrorActionPreference = "Stop"
$pbfFull = (Resolve-Path $Pbf).Path -replace '\\', '/'     # resolve before changing directory
$here = Split-Path -Parent $MyInvocation.MyCommand.Path      # <drive folder>\app\tools
$base = Split-Path -Parent (Split-Path -Parent $here)
Set-Location $base
if ($Name -notmatch '^[a-z0-9_-]+$') { throw "Name must be lower-case letters, digits, - or _" }
$graph = "data/maps/graph-$Name"
if (Test-Path "$graph/properties") { throw "$graph already exists. Delete that folder to rebuild it." }
New-Item -ItemType Directory -Force "data/maps", "data/tmp", "logs" | Out-Null
$tmpl = Get-Content "app/runtime-config/graphhopper.yml" -Raw
$cfg = $tmpl.Replace('@PBF@', $pbfFull).Replace('@GRAPH@', $graph).Replace('@PORT@', '0').Replace('@ADMINPORT@', '0').Replace('@LOGS@', 'logs')
Set-Content -Path "data/maps/graphhopper-import.yml" -Value $cfg -Encoding ascii
Write-Host "Building $graph from $pbfFull (Java heap $Heap). This can take a long time..."
& "runtime/jre/bin/java.exe" "-Xmx$Heap" "-XX:+UseParallelGC" "-Djava.io.tmpdir=data/tmp" -jar "runtime/graphhopper/graphhopper-web.jar" import "data/maps/graphhopper-import.yml"
if ($LASTEXITCODE -ne 0) { throw "GraphHopper import failed (exit code $LASTEXITCODE). See the messages above." }
if ($Name -ne "california") {
  $s = @{}
  if (Test-Path "data/settings.json") { (Get-Content "data/settings.json" -Raw | ConvertFrom-Json).psobject.Properties | ForEach-Object { $s[$_.Name] = $_.Value } }
  $s["graph"] = "maps/graph-$Name"
  [IO.File]::WriteAllText((Join-Path $base "data/settings.json"), ($s | ConvertTo-Json))   # UTF-8 without BOM
}
Write-Host "Done. Start Lantern.exe and open Routes."
