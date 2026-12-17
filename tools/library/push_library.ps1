# Build a replacement library from an explicitly selected local folder.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Ebooks,
    [switch]$BuildOnly,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
$Top = (Resolve-Path "$PSScriptRoot/../..").Path
$Source = (Resolve-Path -LiteralPath $Ebooks).Path
$Out = Join-Path $Top 'library'
$Work = Join-Path $Top ('library_work/' + [guid]::NewGuid().ToString('N'))
$Converter = Join-Path $PSScriptRoot 'build_library.py'
$Python = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }
$Calibre = if ($env:CALIBRE_DIR) { $env:CALIBRE_DIR } else { 'C:\Program Files\Calibre2' }
foreach ($tool in 'ebook-meta.exe','ebook-convert.exe') {
    if (!(Test-Path -LiteralPath "$Calibre/$tool")) { throw "Cannot find $tool. Set CALIBRE_DIR to your Calibre folder." }
}
& $Python -I -c "import PIL"
if ($LASTEXITCODE) { throw 'Install Pillow with py -m pip install Pillow.' }
& $Python -I $Converter convert $Source $Work
if ($LASTEXITCODE) { throw 'Conversion failed. Nothing was sent.' }
& $Python -I $Converter pack $Work $Out
if ($LASTEXITCODE) { throw 'Packing failed. Nothing was sent.' }
$Catalog = [IO.File]::ReadAllBytes("$Out/catalog.bin")
$Count = [BitConverter]::ToUInt32($Catalog,12)
if (!$Count) { throw 'No readable books. Check Genre/Author/Title folders and library/skipped.txt. Nothing was sent.' }
Write-Host "Built $Count books in $Out"
if ($BuildOnly) { return }
$Pkg = if ($Preview) { 'com.aveycole.readingroom.preview' } else { 'com.aveycole.readingroom' }
$Dest = "/sdcard/Android/data/$Pkg/files/library"
function Invoke-Device {
    & adb @args
    if ($LASTEXITCODE) { throw "ADB failed during $args" }
}
$installed = Invoke-Device shell pm path $Pkg
if (!$installed) { throw "Install $Pkg before importing." }
Invoke-Device shell mkdir -p $Dest
$Files = 'texts.bin','covers.bin','catalog.bin'
foreach ($file in $Files) {
    Invoke-Device push "$Out/$file" "$Dest/$file.new"
}
Invoke-Device shell am force-stop $Pkg
foreach ($file in $Files) {
    Invoke-Device shell mv "$Dest/$file.new" "$Dest/$file"
}
Write-Host "Library updated. Reopen Reading Room on the headset."

