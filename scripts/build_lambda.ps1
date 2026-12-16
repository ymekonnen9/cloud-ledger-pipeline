[CmdletBinding()]
param(
  [string]$PythonImage = "public.ecr.aws/lambda/python:3.12",
  [string]$SourceDir = "src/ledger",
  [string]$RequirementsFile = "requirements.txt",
  [string]$OutputZip = "infra/modules/compute/build/ledger_lambda.zip",
  [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$srcPath = Join-Path $repoRoot $SourceDir
$reqPath = Join-Path $repoRoot $RequirementsFile
$zipPath = Join-Path $repoRoot $OutputZip

if (-not (Test-Path -Path $srcPath -PathType Container)) {
  throw "Source directory not found: $srcPath"
}
if (-not (Test-Path -Path $reqPath -PathType Leaf)) {
  throw "Requirements file not found: $reqPath"
}

if ((Test-Path -Path $zipPath -PathType Leaf) -and (-not $Force)) {
  Write-Host "Lambda package already exists at $zipPath (use -Force to rebuild)."
  exit 0
}

$zipParent = Split-Path -Path $zipPath -Parent
if (-not (Test-Path -Path $zipParent -PathType Container)) {
  New-Item -ItemType Directory -Path $zipParent -Force | Out-Null
}

$stagingRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("lambda_pkg_" + [System.Guid]::NewGuid().ToString("N"))
$sitePackages = Join-Path $stagingRoot "pkg"
$packagePayload = Join-Path $stagingRoot "bundle"
New-Item -ItemType Directory -Path $sitePackages -Force | Out-Null
New-Item -ItemType Directory -Path $packagePayload -Force | Out-Null

try {
  Write-Host "Installing Linux dependencies from $RequirementsFile using $PythonImage..."
  docker run --rm `
    --platform linux/amd64 `
    --entrypoint /var/lang/bin/python3 `
    -v "${reqPath}:/tmp/requirements.txt:ro" `
    -v "${sitePackages}:/out" `
    $PythonImage `
    -m pip install --no-cache-dir --upgrade -r /tmp/requirements.txt -t /out

  if ($LASTEXITCODE -ne 0) {
    throw "Docker pip install failed with exit code $LASTEXITCODE."
  }

  Write-Host "Staging dependencies and ledger application source..."
  Copy-Item -Path (Join-Path $sitePackages "*") -Destination $packagePayload -Recurse -Force
  $ledgerDest = Join-Path $packagePayload "ledger"
  New-Item -ItemType Directory -Path $ledgerDest -Force | Out-Null
  Copy-Item -Path (Join-Path $srcPath "*") -Destination $ledgerDest -Recurse -Force

  if (Test-Path -Path $zipPath -PathType Leaf) {
    Remove-Item -Path $zipPath -Force
  }

  Write-Host "Creating deployment archive at $zipPath..."
  Compress-Archive -Path (Join-Path $packagePayload "*") -DestinationPath $zipPath -CompressionLevel Optimal
  Write-Host "Build complete: $zipPath"
}
finally {
  if (Test-Path -Path $stagingRoot) {
    Remove-Item -Path $stagingRoot -Recurse -Force -ErrorAction SilentlyContinue
  }
}