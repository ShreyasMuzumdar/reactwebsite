# Convert one robot's .usdz into a compressed, web-ready .glb in public/models.
# Usage: powershell -File scripts/convert-robot.ps1 <RobotName> [simplifyError]
param(
  [Parameter(Mandatory = $true)][string]$Name,
  [string]$SimplifyError = "0.004"
)
$ErrorActionPreference = "Stop"
$proj    = Split-Path $PSScriptRoot -Parent
$src     = Join-Path (Split-Path $proj -Parent) "robot-ar-models\originals\$Name.usdz"   # the AR files live in their own project
$work    = Join-Path $env:TEMP "robots"
$raw     = Join-Path $work "$Name.raw.glb"
$report  = Join-Path $work "$Name.json"
$final   = Join-Path $proj "public\models\$Name.glb"
$blender = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\blender-launcher.exe"

New-Item -ItemType Directory -Force $work, (Split-Path $final) | Out-Null
Remove-Item $raw, $report -ErrorAction SilentlyContinue
Remove-Item Env:MAX_PART_TRIS -ErrorAction SilentlyContinue

# 1. USDZ -> raw GLB (Blender, background mode)
& $blender --background --factory-startup --python (Join-Path $PSScriptRoot "usdz_to_glb.py") -- $src $raw $report | Out-Null
$t = 0; while (-not (Test-Path $report) -and $t -lt 600) { Start-Sleep 3; $t += 3 }
if (-not (Test-Path $report)) { throw "Blender did not finish converting $Name" }
$r = Get-Content $report | ConvertFrom-Json

# 2. Raw GLB -> optimized GLB (dedupe, instancing, simplify, meshopt compression)
$env:NODE_OPTIONS = "--max-old-space-size=8192"
npx -y @gltf-transform/cli@4 optimize $raw $final --compress meshopt --simplify true `
  --simplify-ratio 0.02 --simplify-error $SimplifyError --texture-compress false 2>&1 | Out-Null

$mb = [math]::Round((Get-Item $final).Length / 1MB, 2)
"{0}: {1:N0} parts, {2:N0} triangles, raw {3} MB -> final {4} MB" -f $Name, $r.meshes, $r.total_triangles, $r.raw_glb_mb, $mb
