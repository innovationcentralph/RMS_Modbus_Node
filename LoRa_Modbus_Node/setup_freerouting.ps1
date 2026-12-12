# One-time, zero-admin portable setup for FreeRouting on Windows (Temurin Java 21 JRE + freerouting.jar).
#   powershell -ExecutionPolicy Bypass -File setup_freerouting.ps1 [-InstallDir "C:\tools\freerouting"]
param(
  [string]$InstallDir = "C:\tools\freerouting",
  [string]$Version = "v1.9.0"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Download-Fast([string]$Url, [string]$OutFile) {
  if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
    & curl.exe -fL --retry 3 -o $OutFile $Url
    if ($LASTEXITCODE -ne 0) { throw "curl.exe download failed ($LASTEXITCODE): $Url" }
  } else {
    Invoke-WebRequest -Uri $Url -OutFile $OutFile -UseBasicParsing
  }
}

function Find-Java {
  $c = Get-Command java -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  foreach ($root in @((Join-Path $InstallDir "jre"), "C:\Program Files\Eclipse Adoptium", "C:\Program Files\Java", "C:\Program Files\Microsoft")) {
    if (Test-Path $root) {
      $hit = Get-ChildItem -Path $root -Filter "java.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($hit) { return $hit.FullName }
    }
  }
  return $null
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

$java = Find-Java
if (-not $java) {
  Write-Host "Downloading portable Eclipse Temurin 21 JRE (no admin/UAC required)..."
  $jreZip = Join-Path $InstallDir "jre21.zip"
  $jreDir = Join-Path $InstallDir "jre"
  $jreUrl = "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jre/hotspot/normal/eclipse?project=jdk"
  Download-Fast $jreUrl $jreZip
  if (Test-Path $jreDir) { Remove-Item $jreDir -Recurse -Force }
  New-Item -ItemType Directory -Force -Path $jreDir | Out-Null
  if (Get-Command tar.exe -ErrorAction SilentlyContinue) {
    & tar.exe -xf $jreZip -C $jreDir
  } else {
    Expand-Archive -Path $jreZip -DestinationPath $jreDir -Force
  }
  Remove-Item $jreZip -Force
  $java = Find-Java
}
if (-not $java) {
  Write-Error "Java still not found after portable JRE extract."
  exit 1
}
Write-Host "Using Java: $java"
& $java -version

$dest = Join-Path $InstallDir "freerouting.jar"
$relUrl = if ($Version -eq "latest") {
  "https://api.github.com/repos/freerouting/freerouting/releases/latest"
} else {
  "https://api.github.com/repos/freerouting/freerouting/releases/tags/$Version"
}
Write-Host "Fetching FreeRouting ($Version) from GitHub..."
$rel = Invoke-RestMethod -Uri $relUrl -Headers @{"User-Agent"="hw-product-dev"}
$jarAsset = $rel.assets | Where-Object { $_.name -match '\.jar$' -and $_.name -notmatch 'sources|javadoc' } | Select-Object -First 1
if (-not $jarAsset) {
  Write-Error "Could not locate .jar asset in FreeRouting release $($rel.tag_name)."
  exit 1
}
Write-Host "Downloading $($jarAsset.name) ($($rel.tag_name)) -> $dest"
Download-Fast $jarAsset.browser_download_url $dest
Write-Host "Done! FreeRouting ready at $dest"
