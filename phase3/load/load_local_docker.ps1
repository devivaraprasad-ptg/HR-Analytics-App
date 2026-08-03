# Local Neo4j pilot load via Docker (Windows). Requires Docker Desktop.
# Usage:
#   .\phase3\load\load_local_docker.ps1
#   .\phase3\load\load_local_docker.ps1 -Scale pilot -Password "your-secret"
#   $env:NEO4J_PASSWORD = "your-secret"; .\phase3\load\load_local_docker.ps1

param(
    [string]$Scale = "pilot",
    [string]$Password = $(if ($env:NEO4J_PASSWORD) { $env:NEO4J_PASSWORD } else { "hr-poc-local" }),
    [string]$Image = $(if ($env:NEO4J_IMAGE) { $env:NEO4J_IMAGE } else { "neo4j:5.26-community" })
)

$ErrorActionPreference = "Continue"

$ContainerName = "hr-neo4j-$Scale"
$VolumeName = "hr_neo4j_${Scale}_data"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$ImportDir = Join-Path $RepoRoot "data/gold_import/scale=$Scale"
$NodesDir = Join-Path $ImportDir "nodes"
$RelsDir = Join-Path $ImportDir "rels"
$Constraints = Join-Path $RepoRoot "phase3/load/constraints.cypher"

if (-not (Test-Path $NodesDir)) {
    Write-Error "Missing $NodesDir. Run: python -m phase3.jobs.run_export_pilot --tier 1"
    exit 1
}

Write-Host "==> Stopping/removing existing container $ContainerName (if any)"
# docker rm writes to stderr when the container is absent; ignore that on first run.
cmd /c "docker rm -f $ContainerName >nul 2>&1"

$nodeArgs = @()
Get-ChildItem -Path $NodesDir -Filter "*.csv" -ErrorAction SilentlyContinue | ForEach-Object {
    $label = [System.IO.Path]::GetFileNameWithoutExtension($_.Name)
    $nodeArgs += "--nodes=$label=/import/nodes/$($_.Name)"
}

$relArgs = @()
if (Test-Path $RelsDir) {
    Get-ChildItem -Path $RelsDir -Filter "*.csv" -ErrorAction SilentlyContinue | ForEach-Object {
        $label = [System.IO.Path]::GetFileNameWithoutExtension($_.Name)
        $relArgs += "--relationships=$label=/import/rels/$($_.Name)"
    }
}

if ($nodeArgs.Count -eq 0) {
    Write-Error "No node CSV files in $NodesDir"
    exit 1
}

Write-Host "==> Offline import into Docker volume $VolumeName"
cmd /c "docker volume rm $VolumeName >nul 2>&1"
docker volume create $VolumeName | Out-Null
if ($LASTEXITCODE -ne 0) { throw "docker volume create failed" }

$importCmd = @(
    "run", "--rm",
    "-v", "${ImportDir}:/import:ro",
    "-v", "${VolumeName}:/data",
    $Image,
    "neo4j-admin", "database", "import", "full", "neo4j"
) + $nodeArgs + $relArgs + @("--overwrite-destination=true")

docker @importCmd
if ($LASTEXITCODE -ne 0) { throw "neo4j-admin import failed" }

Write-Host "==> Starting Neo4j on bolt://localhost:7687 (browser http://localhost:7474)"
docker run -d `
    --name $ContainerName `
    -p 7474:7474 -p 7687:7687 `
    -e "NEO4J_AUTH=neo4j/$Password" `
    -v "${VolumeName}:/data" `
    $Image
if ($LASTEXITCODE -ne 0) { throw "Failed to start Neo4j container" }

Write-Host "==> Waiting for Neo4j to accept connections..."
$ready = $false
for ($i = 1; $i -le 60; $i++) {
    docker exec $ContainerName cypher-shell -u neo4j -p $Password "RETURN 1" 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Neo4j ready after $i attempts"
        $ready = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $ready) {
    docker logs $ContainerName | Select-Object -Last 30
    throw "Neo4j did not become ready in time"
}

if (Test-Path $Constraints) {
    Write-Host "==> Applying constraints"
    Get-Content $Constraints -Raw | docker exec -i $ContainerName cypher-shell -u neo4j -p $Password
}

Write-Host ""
Write-Host "Done. Point Phase 5 at this instance:"
Write-Host "  Copy phase5\.env.example -> phase5\.env and set:"
Write-Host "    NEO4J_URI=bolt://localhost:7687"
Write-Host "    NEO4J_USER=neo4j"
Write-Host "    NEO4J_PASSWORD=$Password"
Write-Host "  Then: python -m phase5.start_api"
Write-Host "  Validate: python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1"
