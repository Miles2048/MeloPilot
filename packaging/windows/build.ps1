$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot\..\.."
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Use 64-bit Windows on x64.' }
function Invoke-Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program failed ($LASTEXITCODE)" }
}
Invoke-Checked uv @('sync','--group','build','--frozen','--python','3.13')
$python = '.venv\Scripts\python.exe'
Invoke-Checked $python @('-m','unittest','discover')
Invoke-Checked $python @('probe.py')
Invoke-Checked $python @('regression.py','--preview')
Invoke-Checked $python @('-m','PyInstaller','--noconfirm','--onedir','--name','MeloPilot',
    '--specpath','build','--workpath','build/pyi','--distpath','dist',
    '--add-data',"$PWD/music_mcp/*.json:music_mcp",'--add-data',"$PWD/music_mcp/*.js:music_mcp",
    '--add-data',"$PWD/LICENSE:.",'--copy-metadata','mcp','--copy-metadata','playwright',
    '--exclude-module','tkinter','--exclude-module','pytest','server.py')
Invoke-Checked $python @('packaging/macos/licenses.py')
Get-ChildItem packaging/windows/*.cmd | ForEach-Object {
    $text = (Get-Content $_.FullName) -join "`r`n"
    [IO.File]::WriteAllText("$PWD\dist\MeloPilot\$($_.Name)", $text+"`r`n",[Text.Encoding]::ASCII)
}
Copy-Item README.md,README_CN.md dist/MeloPilot/
$version = (& $python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
$archive = "MeloPilot-$version-Windows-x64.zip"
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory("$PWD\dist\MeloPilot","$PWD\dist\$archive",[IO.Compression.CompressionLevel]::Optimal,$true)
$folder = Join-Path $env:TEMP ("MeloPilot test " + [guid]::NewGuid())
Expand-Archive "dist/$archive" $folder
Invoke-Checked $python @('packaging/macos/check_bundle.py',"$folder\MeloPilot\MeloPilot.exe")
$hash = (Get-FileHash "dist/$archive" -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $archive" | Set-Content "dist/$archive.sha256" -Encoding ascii
