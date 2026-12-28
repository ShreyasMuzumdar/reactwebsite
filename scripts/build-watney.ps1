# Watney MKVII for the portfolio: build the 2025 rover URDF WITH the website-only details (all the cameras) into a
# temporary copy, then convert that copy to public\models\WatneyMKVII.glb with run-urdf-robot.ps1 (which also swaps in
# the ZED 2i meshes from cad\WatneyMKVII). The rover-urdf-viewer ROS package itself is never touched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\build-watney.ps1
param(
  [string]$Viewer = "$env:USERPROFILE\Documents\Visual Studio Code Projects\rover-urdf-viewer",
  [string]$OldParts = "$env:USERPROFILE\Downloads\Old Rover files",
  [string]$NewParts = "$env:USERPROFILE\Downloads\new rover files\STL export"
)
$ErrorActionPreference = 'Stop'
$tmp = Join-Path $env:TEMP 'watney_web\rover_2025_description'
$env:ROVER_WEB_DETAILS = '1'
try {
  py (Join-Path $Viewer 'tools\build_2025.py') $OldParts $NewParts $tmp
  if ($LASTEXITCODE -ne 0) { throw 'build_2025.py failed' }
} finally { Remove-Item Env:ROVER_WEB_DETAILS -ErrorAction SilentlyContinue }
& (Join-Path $PSScriptRoot 'run-urdf-robot.ps1') -Name WatneyMKVII -Urdf (Join-Path $tmp 'urdf\rover_2025.urdf')
