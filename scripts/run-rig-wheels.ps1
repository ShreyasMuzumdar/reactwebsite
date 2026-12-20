param([string]$Name)
$proj="C:\Users\Shreyas-PC\Documents\Visual Studio Code Projects\reactwebsite"
$out="$env:TEMP\robots\wheels_$Name"; Remove-Item $out -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory $out | Out-Null
$script=($proj+'\scripts\rig_wheels.py').Replace('\','/'); $err=("$out\error.txt").Replace('\','/')
$expr="import traceback,sys`ntry:`n    exec(compile(open('$script', encoding='utf-8').read(), '$script', 'exec'), {'__name__':'__main__'})`nexcept BaseException:`n    open('$err','w', encoding='utf-8').write(traceback.format_exc())"
Start-Process -FilePath "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe" -ArgumentList @('--background','--factory-startup','--python-expr',"`"$expr`"",'--',"`"$proj\public\files\$Name.usdz`"","`"$out\$Name.rig.glb`"","`"$out`"") -WindowStyle Hidden