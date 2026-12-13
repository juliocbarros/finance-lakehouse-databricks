# Data upload

The raw data is **not** stored in this repository (size + Kaggle licensing).

## 1. Download

Download the dataset from Kaggle (free account required):
[Credit Card Transactions Fraud Detection Dataset](https://www.kaggle.com/datasets/kartik2112/fraud-detection)

Extract the archive into a local folder outside the repository, for example:

```
Dataset Finance/
└── card_fraud/
    ├── fraudTrain.csv   # ~1.30M rows
    └── fraudTest.csv    # ~0.56M rows
```

## 2. Create the Unity Catalog objects

Run the notebook [`src/00_setup/01_create_catalog_schemas_volume.sql`](../src/00_setup/01_create_catalog_schemas_volume.sql).

## 3. Install and authenticate the Databricks CLI (Windows)

```powershell
winget install Databricks.DatabricksCLI
databricks auth login --host https://<your-workspace>.cloud.databricks.com
```

## 4. Upload the files

[`scripts/upload_to_volume.ps1`](../scripts/upload_to_volume.ps1) checks that both files exist and copies them to
the domain folder of the landing volume:

```powershell
.\scripts\upload_to_volume.ps1 -SourceDir "<path>\Dataset Finance\card_fraud"
```

Resulting layout:

```
/Volumes/finance_lake/landing/raw_files/
└── card_fraud/
    └── CCTX/
        ├── fraudTrain.csv
        └── fraudTest.csv
```

> Alternative without the CLI: in the Databricks UI, open **Catalog → finance_lake → landing → raw_files**,
> create the folders `card_fraud/CCTX` and use **Upload to this volume**.

Why both files go to the same folder: see [`decisions.md`](decisions.md) (ADR-002).
