# Mars 5 Ultra pipeline installer for Windows 10/11.
#
#   irm https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.ps1 | iex
#
# Or from a checkout:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
#
# Per-user install; no administrator. The repository is public; set MARS5_REPO_URL only to use a
# fork/mirror, or run from a checkout.

$ErrorActionPreference = "Stop"

$RepoUrl = if ($env:MARS5_REPO_URL) { $env:MARS5_REPO_URL } else { "https://github.com/BBridgeers/mars5-ultra-pipeline.git" }
$Mars5Home = if ($env:MARS5_HOME) { $env:MARS5_HOME } else { Join-Path $env:LOCALAPPDATA "mars5" }
$Arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
$ArchKey = if ($Arch -eq "Arm64") { "aarch64" } else { "x86_64" }

if ($ArchKey -eq "aarch64") {
  $EncrustAsset = "encrust-windows-aarch64.zip"
  $EncrustSha = "ce23535f28c64c6a7090293cc6b880c7c7874183fa04eab3c09ec9ccfa9ae9f7"
  $UvAsset = "UVtools_win-arm64_v7.2.0.zip"
  $UvSha = "0f458cfd790c35f014326b37f14c446d5a4aedf2241748e63b8dbde6b2239baf"
} else {
  $EncrustAsset = "encrust-windows-x86_64.zip"
  $EncrustSha = "a3913b801720f0ac72530f4b7c08ce50e88148494899f2de2a9ccd0f8cb0fbb6"
  $UvAsset = "UVtools_win-x64_v7.2.0.zip"
  $UvSha = "a706a0bc3e56f47f55b2b5b9ae246f36960a86fe43b715ccb22bb03dafccb64e"
}

function Say($message) { Write-Host "`n==> $message" }
function Die($message) { Write-Error "ERROR: $message"; exit 2 }

function Get-Python {
  if ($env:MARS5_PYTHON) { return $env:MARS5_PYTHON }
  foreach ($candidate in @("py", "python", "python3")) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) {
      if ($candidate -eq "py") { return "py" }
      return $cmd.Source
    }
  }
  Die "Python 3.11+ was not found. Install it from python.org, then rerun."
}

function Assert-Sha($path, $expected) {
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLowerInvariant()
  if ($actual -ne $expected) { Die "checksum mismatch for $(Split-Path -Leaf $path): got $actual expected $expected" }
}

function Download($url, $out, $sha) {
  Say "Download $(Split-Path -Leaf $out)"
  Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $out
  Assert-Sha $out $sha
}

$Python = Get-Python
if ($Python -eq "py") { $pyExe = "py"; $pyArgs = @("-3") } else { $pyExe = $Python; $pyArgs = @() }
& $pyExe @pyArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
if ($LASTEXITCODE -ne 0) { Die "Python 3.11 or newer is required." }

Say "Installing Mars 5 Ultra pipeline into $Mars5Home"
New-Item -ItemType Directory -Force -Path @(
  (Join-Path $Mars5Home "tools\encrust"),
  (Join-Path $Mars5Home "tools\uvtools"),
  (Join-Path $Mars5Home "profiles"),
  (Join-Path $Mars5Home "workspace"),
  (Join-Path $Mars5Home "bin")
) | Out-Null

if ((Test-Path ".\pyproject.toml") -and (Test-Path ".\mars5")) {
  $Src = (Get-Location).Path
  Say "Using checkout: $Src"
} else {
  $Src = Join-Path $Mars5Home "src"
  if (Test-Path (Join-Path $Src ".git")) {
    & git -C $Src pull --ff-only
  } else {
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) { Die "git is required to fetch the repository." }
    if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
    & git clone --depth 1 $RepoUrl $Src
  }
  if ($LASTEXITCODE -ne 0) { Die "git clone failed." }
}

Say "Creating Python environment"
$Venv = Join-Path $Mars5Home "venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
  & $pyExe @pyArgs -m venv $Venv
  if ($LASTEXITCODE -ne 0) { Die "venv creation failed." }
}
& $VenvPython -m pip install --upgrade pip wheel | Out-Null
& $VenvPython -m pip install $Src
if ($LASTEXITCODE -ne 0) { Die "pip install failed." }

$Tmp = Join-Path $env:TEMP ("mars5-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
try {
  Say "Installing pinned tools"
  Download "https://github.com/vvvlladimir/Encrust/releases/download/v0.9.0/$EncrustAsset" (Join-Path $Tmp $EncrustAsset) $EncrustSha
  Expand-Archive -Path (Join-Path $Tmp $EncrustAsset) -DestinationPath (Join-Path $Mars5Home "tools\encrust") -Force
  $EncrustBin = Get-ChildItem -Path (Join-Path $Mars5Home "tools\encrust") -Recurse -Filter "encrust.exe" | Select-Object -First 1
  if (-not $EncrustBin) { Die "Encrust executable not found." }

  Download "https://github.com/sn4k3/UVtools/releases/download/v7.2.0/$UvAsset" (Join-Path $Tmp $UvAsset) $UvSha
  Expand-Archive -Path (Join-Path $Tmp $UvAsset) -DestinationPath (Join-Path $Mars5Home "tools\uvtools") -Force
  $UvBin = Get-ChildItem -Path (Join-Path $Mars5Home "tools\uvtools") -Recurse -Filter "UVtoolsCmd.exe" | Select-Object -First 1
  if (-not $UvBin) { Die "UVtoolsCmd executable not found." }
} finally {
  Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}

Copy-Item -Force (Join-Path $Src "profiles\bench_resin.toml") (Join-Path $Mars5Home "profiles\bench_resin.toml")
$env:MARS5_HOME = $Mars5Home
& $VenvPython -c "from mars5.resins import ensure_config; from mars5.paths import find_tool; ensure_config(); print('encrust:', find_tool('encrust')); print('uvtools:', find_tool('uvtools'))"

$Hermes = Get-Command hermes -ErrorAction SilentlyContinue
if ($Hermes) {
  $HermesSkills = if ($env:HERMES_HOME) { Join-Path $env:HERMES_HOME "skills" } else { Join-Path $HOME ".hermes\skills" }
  New-Item -ItemType Directory -Force -Path $HermesSkills | Out-Null
  $SkillTarget = Join-Path $HermesSkills "mars5-ultra-pipeline"
  if (Test-Path $SkillTarget) { Remove-Item -Recurse -Force $SkillTarget }
  Copy-Item -Recurse (Join-Path $Src "skills\mars5-ultra-pipeline") $SkillTarget
  Say "Hermes skill installed in $SkillTarget"
}

Say "Installed"
Write-Host @"
  MARS5_HOME=$Mars5Home
  Add to PATH:  $Mars5Home\venv\Scripts
  Intake GUI:   mars5-intake
  Resin list:   mars5-resin list
  Run job:      mars5-run model.stl --object "..." --resin <name>

Mars 5 Ultra only. No printer contact. Not physically validated.
"@
