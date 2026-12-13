<#
.SYNOPSIS
    Uploads the card fraud CSV files (Kaggle: kartik2112/fraud-detection) to the Unity Catalog
    landing volume: /Volumes/finance_lake/landing/raw_files/card_fraud/CCTX/

.DESCRIPTION
    - Expects fraudTrain.csv and fraudTest.csv in -SourceDir (the extracted Kaggle archive).
    - Fails fast if a file is missing, so the Bronze reconciliation never sees a partial dataset.
    - Re-running is safe: files are overwritten, and Auto Loader only ingests files it has not seen.

.PREREQUISITES
    Databricks CLI installed and authenticated:
        winget install Databricks.DatabricksCLI
        databricks auth login --host https://<your-workspace>.cloud.databricks.com

.EXAMPLE
    .\scripts\upload_to_volume.ps1 -SourceDir "C:\Users\<you>\Documents\Projetos\Dataset Finance\card_fraud"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$SourceDir,

    [string]$VolumePath = "dbfs:/Volumes/finance_lake/landing/raw_files",

    [string]$Profile = "DEFAULT"
)

$ErrorActionPreference = "Stop"

# domain / table code -> source files (keep in sync with src/common/config.py: SOURCE_FILES)
$datasets = @(
    @{ Domain = "card_fraud"; Code = "CCTX"; Files = @("fraudTrain.csv", "fraudTest.csv") }
)

$uploaded = 0
$bytes = 0

foreach ($ds in $datasets) {
    $missing = $ds.Files | Where-Object { -not (Test-Path (Join-Path $SourceDir $_)) }
    if ($missing) { throw "Missing file(s) in ${SourceDir}: $($missing -join ', ')" }

    # `fs cp` does not create parent folders in a volume: create the table folder first
    $folder = "$VolumePath/$($ds.Domain)/$($ds.Code)"
    databricks fs mkdir $folder --profile $Profile
    if ($LASTEXITCODE -ne 0) { throw "Could not create folder: $folder" }

    foreach ($name in $ds.Files) {
        $file = Get-Item (Join-Path $SourceDir $name)
        $target = "$folder/$name"
        Write-Host ("UPLOAD {0,-16} {1,8:N1} MB -> {2}" -f $name, ($file.Length / 1MB), $target)

        databricks fs cp "$($file.FullName)" "$target" --overwrite --profile $Profile
        if ($LASTEXITCODE -ne 0) { throw "Upload failed: $name" }

        $uploaded++
        $bytes += $file.Length
    }
}

Write-Host ("`nDone: {0} files, {1:N2} GB uploaded." -f $uploaded, ($bytes / 1GB)) -ForegroundColor Green
