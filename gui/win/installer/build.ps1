param(
    [Parameter(Mandatory = $true)][string]$Work,      # a folder for the archives, the staged files and the installer; made if it is not there
    [string]$Iscc = "ISCC.exe",                       # Inno Setup's compiler
    [string]$Python = "python",                       # any Python 3.9 or newer with pip: it only packs pdfmd
    [string]$TypstFolder = "",                        # an unpacked Typst, for a trial build without its archive
    [switch]$Quick                                    # compresses less, for a trial build
)

# Builds ColophonSetup-VERSION.exe: Colophon, pdfmd with a Python of its own, Pandoc and Typst (README.md, "Installer").
# parts.json says which archives go in. One that is not in WORK\archives yet is fetched; each must have the SHA-256 written there.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = "Tls12"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = [IO.Path]::GetFullPath((Join-Path $here "..\..\.."))
$parts = Get-Content -LiteralPath (Join-Path $here "parts.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$Work = [IO.Path]::GetFullPath($Work)
$archives = Join-Path $Work "archives"
$stage = Join-Path $Work "stage"
$marker = Join-Path $Work ".colophon-installer"

if ((Test-Path -LiteralPath $Work) -and -not (Test-Path -LiteralPath $marker) -and (Get-ChildItem -LiteralPath $Work -Force)) {
    throw "Refusing to use ${Work}: it holds files and was not made by this script. Pick a new or empty folder."
}
New-Item -ItemType Directory -Force $archives | Out-Null
Set-Content -LiteralPath $marker -Value "made by gui\win\installer\build.ps1; its stage folder is emptied by every run" -Encoding ASCII
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }

function Invoke-Checked([string]$what, [scriptblock]$run) {
    & $run | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit status $LASTEXITCODE)." }
}
function Test-Sum([string]$file, [string]$sum) {
    $found = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    if ($found -ne $sum) { throw "$file has the SHA-256 $found, not the one in parts.json. It is not used." }
}
function Get-Part($part) {
    $file = Join-Path $archives (Split-Path $part.url -Leaf)
    if (-not (Test-Path -LiteralPath $file)) { Write-Host "Fetching $($part.url)"; Invoke-WebRequest $part.url -OutFile $file -UseBasicParsing }
    Test-Sum $file $part.sha256
    $file
}
function Expand-Part($part, [string]$name) {
    $folder = Join-Path $Work "unpacked\$name"
    if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force }
    Expand-Archive -LiteralPath (Get-Part $part) -DestinationPath $folder
    $folder
}
function Copy-Licence([string]$name, [string[]]$files) {
    $to = Join-Path $stage "licences\$name"
    New-Item -ItemType Directory -Force $to | Out-Null
    foreach ($file in $files) {
        if (-not (Test-Path -LiteralPath $file)) { throw "The licence $file is missing; the installer must not go out without it." }
        Copy-Item -LiteralPath $file $to
    }
}

# 1 The window, with the .NET it needs
Invoke-Checked "publish.ps1" { powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here "..\publish.ps1") -Output $stage }
Remove-Item -LiteralPath (Join-Path $stage ".colophon-publish")
$version = ((Get-Item (Join-Path $stage "colophon-win.exe")).VersionInfo.ProductVersion -split "[+]")[0]

# 2 Python, closed to every other Python of the PC: its ._pth file names all the folders it looks in
$pythonFrom = Expand-Part $parts.python "python"
$pythonTo = Join-Path $stage "python"
$site = Join-Path $pythonTo "site-packages"
Copy-Item -LiteralPath $pythonFrom $pythonTo -Recurse
$pth = @(Get-ChildItem -LiteralPath $pythonTo -Filter "python*._pth")
if ($pth.Count -ne 1) { throw "The Python archive has $($pth.Count) ._pth files, not one." }
$zip = [IO.Path]::GetFileNameWithoutExtension($pth[0].Name) + ".zip"
[IO.File]::WriteAllLines($pth[0].FullName, @($zip, ".", "site-packages"))

# 3 pdfmd and its one library. It is packed from an export of the last commit: in the checkout, setuptools would also pack modules
# that an earlier build left in its build folder.
$source = Join-Path $Work "source"
if (Test-Path -LiteralPath $source) { Remove-Item -LiteralPath $source -Recurse -Force }
Invoke-Checked "exporting pdfmd" { git -C $root archive --format=zip -o "$source.zip" HEAD }
Expand-Archive -LiteralPath "$source.zip" -DestinationPath $source -Force
if (git -C $root status --porcelain) { Write-Warning "The checkout has changes that are not committed; pdfmd is packed without them." }
$wheels = Join-Path $Work "wheels"
if (Test-Path -LiteralPath $wheels) { Remove-Item -LiteralPath $wheels -Recurse -Force }
$pinned = Join-Path $Work "pypdf.txt"
Set-Content -LiteralPath $pinned -Value "pypdf==$($parts.pypdf.version) --hash=sha256:$($parts.pypdf.sha256)" -Encoding ASCII
Invoke-Checked "packing pdfmd" { & $Python -m pip wheel --quiet --disable-pip-version-check --no-deps --wheel-dir $wheels $source }
Invoke-Checked "fetching pypdf" { & $Python -m pip download --quiet --disable-pip-version-check --no-deps --only-binary :all: --require-hashes --dest $wheels -r $pinned }
$packed = (Get-ChildItem -LiteralPath $wheels -Filter *.whl).FullName
Invoke-Checked "installing pdfmd" { & $Python -m pip install --quiet --disable-pip-version-check --no-deps --no-index --no-compile --target $site $packed }
$scripts = Join-Path $site "bin"      # programs that start the Python of this build PC
if (Test-Path -LiteralPath $scripts) { Remove-Item -LiteralPath $scripts -Recurse -Force }
Invoke-Checked "compiling pdfmd" { & (Join-Path $pythonTo "python.exe") -m compileall -q --invalidation-mode unchecked-hash $site }

# 4 Pandoc and Typst
$pandoc = (Get-ChildItem -LiteralPath (Expand-Part $parts.pandoc "pandoc") -Recurse -Filter pandoc.exe).DirectoryName
$typst = if ($TypstFolder) { Write-Host "TRIAL BUILD: Typst comes from $TypstFolder, not from its archive."; [IO.Path]::GetFullPath($TypstFolder) }
         else { (Get-ChildItem -LiteralPath (Expand-Part $parts.typst "typst") -Recurse -Filter typst.exe).DirectoryName }
foreach ($tool in @(@("pandoc", $pandoc), @("typst", $typst))) {
    New-Item -ItemType Directory -Force (Join-Path $stage "tools\$($tool[0])") | Out-Null
    Copy-Item -LiteralPath (Join-Path $tool[1] "$($tool[0]).exe") (Join-Path $stage "tools\$($tool[0])")
}

# 5 The licences
$dotnet = Split-Path (Get-Command dotnet).Source
$webview = Join-Path ((& dotnet nuget locals global-packages --list) -replace "^.*?global-packages:\s*", "") "microsoft.web.webview2"
$webview = (Get-ChildItem -LiteralPath $webview -Directory | Where-Object { (Get-Content (Join-Path $here "..\ColophonWin.csproj") -Raw) -match [regex]::Escape("Version=`"$($_.Name)`"") }).FullName
Copy-Licence "Colophon and pdfmd" @("LICENSE-MIT", "LICENSE-APACHE" | ForEach-Object { Join-Path $root $_ })
Copy-Licence "Pandoc" @((Join-Path $pandoc "COPYING.rtf"), (Join-Path $pandoc "COPYRIGHT.txt"))
Copy-Licence "Typst" @((Join-Path $typst "LICENSE"), (Join-Path $typst "NOTICE"))
Copy-Licence "Python" @(Join-Path $pythonFrom "LICENSE.txt")
Copy-Licence "pypdf" @((Get-ChildItem -LiteralPath $site -Recurse -File | Where-Object { $_.FullName -match "pypdf-.*dist-info.*LICENSE" }).FullName)
Copy-Licence "NET" @((Join-Path $dotnet "LICENSE.txt"), (Join-Path $dotnet "ThirdPartyNotices.txt"))
Copy-Licence "WebView2" @((Join-Path $webview "LICENSE.txt"), (Join-Path $webview "NOTICE.txt"))
$about = (Get-Content -LiteralPath (Join-Path $here "licences.txt") -Raw -Encoding UTF8)
foreach ($name in "python", "pypdf", "pandoc", "typst") { $about = $about.Replace("{$name}", $parts.$name.version) }
$about = $about.Replace("{pandoc-source}", $parts.pandoc.source).Replace("{typst-source}", $parts.typst.source)
[IO.File]::WriteAllText((Join-Path $stage "licences\README.txt"), $about)

# 6 The installer
$compression = if ($Quick) { "lzma2/fast" } else { "lzma2/max" }
Invoke-Checked "Inno Setup" { & $Iscc /Qp "/DStage=$stage" "/DVersion=$version" "/DCompression=$compression" "/O$(Join-Path $Work 'out')" (Join-Path $here "colophon.iss") }
$setup = Get-Item (Join-Path $Work "out\ColophonSetup-$version.exe")
Write-Host ("{0}`nInstalled: {1:N0} MB   Installer: {2:N1} MB   SHA-256: {3}" -f $setup.FullName,
    ((Get-ChildItem -LiteralPath $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), ($setup.Length / 1MB), (Get-FileHash $setup.FullName).Hash.ToLower())
