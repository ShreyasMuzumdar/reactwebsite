# Build a robot page model from a URDF: URDF + STLs -> rigged GLB -> Draco-compressed public\models\<Name>.glb
# Usage: powershell -ExecutionPolicy Bypass -File scripts\run-urdf-robot.ps1 -Name WatneyMKVII -Urdf "<path to robot.urdf>"
# Joint names / types come from scripts\maps\<Name>_urdf.json. Re-run whenever the URDF changes.
param(
  [Parameter(Mandatory = $true)][string]$Name,
  [Parameter(Mandatory = $true)][string]$Urdf
)
$ErrorActionPreference = 'Stop'
$proj = Split-Path $PSScriptRoot -Parent
$work = Join-Path $env:TEMP "robots\urdf_$Name"
New-Item -ItemType Directory -Force $work | Out-Null
$raw = Join-Path $work "$Name.raw.glb"
$final = Join-Path $proj "public\models\$Name.glb"
$map = Join-Path $PSScriptRoot "maps\${Name}_urdf.json"

Push-Location $proj
try {
  $env:NODE_OPTIONS = "--max-old-space-size=8192"
  node (Join-Path $PSScriptRoot 'urdf_to_glb.mjs') $Urdf $raw $map
  if ($LASTEXITCODE -ne 0) { throw "urdf_to_glb failed" }
  # same flags as the other robots: keep the joint hierarchy (no flatten / join / instance / palette),
  # Draco (the site bundles the decoder in public\draco), light simplification
  npx -y @gltf-transform/cli@4 optimize $raw $final --compress draco --simplify true --simplify-ratio 0 `
    --simplify-error 0.0015 --texture-compress false --flatten false --join false --palette false --instance false
  if ($LASTEXITCODE -ne 0) { throw "gltf-transform optimize failed" }
} finally { Pop-Location }
"{0}.glb: {1:N2} MB" -f $Name, ((Get-Item $final).Length / 1MB)
