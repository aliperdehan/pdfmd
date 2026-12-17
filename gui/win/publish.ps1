param(
    [string]$Configuration = "Release",
    [string]$Output = ""
)

# Builds the self-contained win-x64 folder (see README.md). The output folder is emptied first, but only when it is the
# default gui\win\publish folder or one this script made before (it leaves a .colophon-publish marker); any other folder
# that holds files is refused, so a wrong -Output cannot wipe a real folder.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$project = Join-Path $root "ColophonWin.csproj"
if (-not (Test-Path -LiteralPath $project)) { throw "ColophonWin.csproj not found beside this script." }

$default = [System.IO.Path]::GetFullPath((Join-Path $root "publish")).TrimEnd('\')
if ([string]::IsNullOrWhiteSpace($Output)) { $Output = $default }
$Output = [System.IO.Path]::GetFullPath($Output).TrimEnd('\')
$marker = Join-Path $Output ".colophon-publish"

$held = @()
if (Test-Path -LiteralPath $Output) {
    $held = @(Get-ChildItem -LiteralPath $Output -Force)
    $mine = ($Output -ieq $default) -or (Test-Path -LiteralPath $marker)
    if ($held.Count -gt 0 -and -not $mine) {
        throw "Refusing to empty ${Output}: it holds files and is neither the default publish folder nor one this script made. Pick a new or empty folder."
    }
}
if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw "dotnet was not found on PATH. Install the .NET 10 SDK, or run this from a shell that has it."
}
$held | Remove-Item -Recurse -Force

& dotnet publish $project -c $Configuration -r win-x64 --self-contained true `
    -p:PublishSingleFile=false -o $Output
if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed (exit status $LASTEXITCODE); nothing was packaged." }
if (-not (Test-Path -LiteralPath (Join-Path $Output "colophon-win.exe"))) {
    throw "dotnet publish finished but ${Output} has no colophon-win.exe."
}
Set-Content -LiteralPath $marker -Value "made by gui\win\publish.ps1; it may be emptied by the next run" -Encoding ASCII

$size = (Get-ChildItem -LiteralPath $Output -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host ("Published to {0}" -f $Output)
Write-Host ("Size: {0:N1} MB" -f ($size / 1MB))
