# Watney MKVIII (2026 rover) for the portfolio. MKVIII is built from MKVII (same chassis), so this first builds the
# website copy of MKVII with the website-only details (cameras, batteries, ZED stand-in), then runs build_mkviii.py on it
# (new swerve + new arm) into a temporary website copy of MKVIII, and converts that to public\models\WatneyMKVIII.glb.
# The rover-urdf-viewer ROS packages are never touched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\build-watney-mkviii.ps1
param(
  [string]$Viewer = "$env:USERPROFILE\Documents\Visual Studio Code Projects\rover-urdf-viewer",
  [string]$OldParts = "$env:USERPROFILE\Downloads\Old Rover files",
  [string]$NewParts = "$env:USERPROFILE\Downloads\new rover files\STL export",
  [string]$Cad = "$env:LOCALAPPDATA\rover-cad",                          # CAD converted by tools\facet_step.py (swerve, arm)
  [string]$CadPython = "$env:LOCALAPPDATA\rover-cad\venv\Scripts\python.exe"   # build_mkviii.py needs numpy
)
$ErrorActionPreference = 'Stop'
$tmp = Join-Path $env:TEMP 'watney_web'
$env:ROVER_WEB_DETAILS = '1'
try {
  py (Join-Path $Viewer 'tools\build_2025.py') $OldParts $NewParts (Join-Path $tmp 'rover_2025_description')
  if ($LASTEXITCODE -ne 0) { throw 'build_2025.py failed' }
  & $CadPython (Join-Path $Viewer 'tools\build_mkviii.py') (Join-Path $tmp 'rover_2025_description') $Cad (Join-Path $tmp 'watney_mkviii_description')
  if ($LASTEXITCODE -ne 0) { throw 'build_mkviii.py failed' }
  py (Join-Path $PSScriptRoot 'add_arm_rod.py') (Join-Path $Viewer 'tools') (Join-Path $tmp 'watney_mkviii_description\urdf\watney_mkviii.urdf')
  if ($LASTEXITCODE -ne 0) { throw 'add_arm_rod.py failed' }
} finally { Remove-Item Env:ROVER_WEB_DETAILS -ErrorAction SilentlyContinue }
& (Join-Path $PSScriptRoot 'run-urdf-robot.ps1') -Name WatneyMKVIII -Urdf (Join-Path $tmp 'watney_mkviii_description\urdf\watney_mkviii.urdf')
