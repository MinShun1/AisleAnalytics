# Raw data (not included)

The raw Kaggle files are **not** part of this repository: the dataset's licence does not clearly allow
redistribution. The dashboard needs them, so download them once:

1. Download **E-Commerce Sales Dataset** (Kaggle slug *unlock-profits-with-e-commerce-sales-data*):
   <https://www.kaggle.com/datasets/thedevastator/unlock-profits-with-e-commerce-sales-data>
   (a free Kaggle account is needed). Original author: **ANil**
   (`data.world/anilsharma87`). The original data.world source page is no longer accessible.
2. Put **either** the downloaded `.zip` (any name, e.g. `archive.zip`) **or** its seven extracted CSV files in
   this folder:

   ```text
   Data/1_Raw/archive.zip                      <- the download as is
   ```
   or
   ```text
   Data/1_Raw/Amazon Sale Report.csv
   Data/1_Raw/Cloud Warehouse Compersion Chart.csv
   Data/1_Raw/Expense IIGF.csv
   Data/1_Raw/International sale Report.csv
   Data/1_Raw/May-2022.csv
   Data/1_Raw/P  L March 2021.csv
   Data/1_Raw/Sale Report.csv
   ```

   Names are matched loosely, so differences in case, spacing or the `&` in the P&L file do not matter.

The app then reads these files directly. `python scripts/build_artifacts.py` also stores the cleaned data in
`../2_Processed/` and the statistics and model results in `../../artifacts/results/`.

Everything in this folder except this README is ignored by git, so the raw data cannot be committed by accident.
