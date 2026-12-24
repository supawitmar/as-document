# One-step setup: download the program from GitHub, extract it, then run install.ps1.
# Run on a new computer (Win+R, paste, Enter):
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/supawitmar/as-document/main/get.ps1 | iex"
# Running it again updates the program; local files (settings.json, converted.json,
# doctypes/*/data/translations.json) are kept.
# This file is intentionally ASCII-only so it runs correctly however it is downloaded.
param(
    [string]$Repo = "supawitmar/as-document",
    [string]$Branch = "main",
    [string]$Dest = (Join-Path ([Environment]::GetFolderPath("MyDocuments")) "as-document"),
    [string]$ZipPath = ""          # for testing: use a local zip instead of downloading
)
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

Write-Host ""
Write-Host "=== Document formatting system (BT.31 and more) - download and install ===" -ForegroundColor Cyan
Write-Host "Install folder: $Dest"
Write-Host ""

$work = Join-Path $env:TEMP ("as-document-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $work -Force | Out-Null
try {
    $zip = Join-Path $work "src.zip"
    if ($ZipPath) {
        Copy-Item -LiteralPath $ZipPath -Destination $zip
    } else {
        # Install only a RELEASED version (git tag v<version>), never unreleased work on main:
        # ask the GitHub API for the tags, or read the release list from version.json when the API is not reachable.
        # No released version found = stop (nothing is installed from unreleased work).
        $url = ""
        try {
            $tags = @(Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/tags?per_page=100" -UseBasicParsing | ForEach-Object { $_ } |
                      Where-Object { $_.name -match '^v\d+(\.\d+){1,3}$' } | Sort-Object { [version]$_.name.Substring(1) } -Descending)
            if ($tags.Count) { $url = "https://github.com/$Repo/archive/refs/tags/$($tags[0].name).zip" }
        } catch {}
        if (-not $url) {
            try {
                $vj = Invoke-RestMethod -Uri "https://raw.githubusercontent.com/$Repo/$Branch/version.json" -UseBasicParsing
                foreach ($c in @($vj.changes)) {
                    if (-not $c.version) { continue }
                    $try = "https://github.com/$Repo/archive/refs/tags/v$($c.version).zip"
                    try { Invoke-WebRequest -Uri $try -Method Head -UseBasicParsing | Out-Null; $url = $try; break } catch {}
                }
            } catch {}
        }
        if (-not $url) { throw "could not find a released version on GitHub" }
        Write-Host "1) Downloading $url"
        Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
    }
    Write-Host "2) Extracting"
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $work "x") -Force
    $src = Get-ChildItem -LiteralPath (Join-Path $work "x") -Directory | Select-Object -First 1
    if (-not $src -or -not (Test-Path (Join-Path $src.FullName "install.ps1"))) { throw "install.ps1 not found in the downloaded files" }

    Write-Host "3) Copying to $Dest"
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
    # Existing install: let the program's updater copy the files, so data this computer learned or edited
    # (doctypes/*/data/*.json) is merged instead of overwritten. Falls back to a plain copy (new install / no Python).
    $merged = $false
    if (Test-Path (Join-Path $Dest "app.py")) {
        foreach ($cand in @(@("py", "-3"), @("python"))) {
            try {
                $exe = $cand[0]; $extra = @($cand | Select-Object -Skip 1)
                Push-Location $src.FullName
                & $exe @extra -m core.update --tree $src.FullName --dest $Dest
                $ok = ($LASTEXITCODE -eq 0)
                Pop-Location
                if ($ok) { $merged = $true; break }
            } catch { Pop-Location }
        }
    }
    if (-not $merged) {
        # The archive never contains the per-computer files (they are in .gitignore), so copying over keeps them.
        Get-ChildItem -LiteralPath $src.FullName -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $Dest -Recurse -Force
        }
    }
    Get-ChildItem -LiteralPath $Dest -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
} catch {
    Write-Host ""
    Write-Host "Download/extract failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Check the internet connection, or download the ZIP manually: https://github.com/$Repo" -ForegroundColor Yellow
    Read-Host "Press Enter to close"
    exit 1
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "4) Running the installer"
Write-Host ""
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest "install.ps1")
