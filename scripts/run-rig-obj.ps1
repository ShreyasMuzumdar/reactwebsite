# Rig a robot prepared from a Fusion OBJ export (cad\<Name>\<Name>.blend), the same way as BlackBox:
# upright + export fixes (scripts\fix_<Name>.py), colours, wheels, mechanisms (scripts\mech_<Name>.py),
# then Draco-compress into public\models\<Name>.glb.  Usage: run-rig-obj.ps1 <Name>
param([Parameter(Mandatory = $true)][string]$Name)
$proj = Split-Path $PSScriptRoot -Parent
$out = "$env:TEMP\robots\wheels_$Name"
New-Item -ItemType Directory $out -Force | Out-Null
Remove-Item "$out\report.json", "$out\error.txt" -ErrorAction SilentlyContinue
$script = ("$proj\scripts\rig_wheels.py").Replace('\', '/'); $err = ("$out\error.txt").Replace('\', '/')
$expr = "import traceback`ntry:`n    exec(compile(open('$script', encoding='utf-8').read(), '$script', 'exec'), {'__name__':'__main__'})`nexcept BaseException:`n    open('$err','w', encoding='utf-8').write(traceback.format_exc())"
Start-Process -FilePath "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" -ArgumentList @('--background', '--factory-startup', '--python-expr', "`"$expr`"", '--', "`"$proj\cad\$Name\$Name.blend`"", "`"$out\$Name.rig.glb`"", "`"$out`"") -WindowStyle Hidden -Wait
if (Test-Path "$out\error.txt") { Get-Content "$out\error.txt" -Raw; exit 1 }
$env:NODE_OPTIONS = "--max-old-space-size=12288"
npx -y @gltf-transform/cli@4 optimize "$out\$Name.rig.glb" "$proj\public\models\$Name.glb" --compress draco --simplify true --simplify-ratio 0 --simplify-error 0.002 --texture-compress false --flatten false --join false --palette false --instance false 2>&1 | Out-Null
"{0}.glb: {1:N2} MB" -f $Name, ((Get-Item "$proj\public\models\$Name.glb").Length / 1MB)