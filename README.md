# Aisle Analytics

**Amazon E-Commerce Intelligence Platform** · *Every Transaction Tells a Story.*

An interactive business-intelligence dashboard for an Indian apparel seller. It covers Amazon.in sales, international wholesale, inventory and pricing, and is laid out like the management office of a large store: seven numbered departments, each with its own aisle sign.

![Store Operations, the executive overview](docs/screenshots/1-executive-overview.png)

**Contents:** [Project overview](#project-overview) · [Key features](#key-features) · [Tech stack](#tech-stack) · [Project structure](#project-structure) · [Installation and setup](#installation-and-setup) · [How to run](#how-to-run) · [Configuration](#configuration) · [Methodology notes](#methodology-notes) · [Important notes](#important-notes)

> **Before you start:** the dataset is not part of this repository. Download it once from Kaggle, with a free account, as described in step 4 of [Installation and setup](#installation-and-setup). No API key is needed.

## Project overview

The seller's data sits in seven separate exports with different formats, spellings and gaps. Simple questions, such as *are we growing?* or *where do orders go wrong?*, take manual work and are easy to answer wrongly. Aisle Analytics brings the exports into one dashboard with shared filters, fair period comparisons and visible data quality.

It began as a reproduction of an exploratory [Jupyter notebook](notebooks/amazon-sales-report.ipynb). That analysis, with its hypothesis tests and machine-learning experiments, is kept, checked against the notebook's own outputs, and shown as supporting evidence.

**What the data shows** (no filters; Amazon.in 31 Mar – 29 Jun 2022, wholesale Jun 2021 – May 2022)

- **₹78.6M gross and ₹70.3M net order value** across 120,378 Amazon orders.
- **14.3% of orders are cancelled.** Merchant-fulfilled orders cancel more often than Amazon-fulfilled ones (17.5% against 12.9%). The difference is statistically significant, but the association is negligible (Cramér's V = 0.06).
- **6.7% of tracked shipments are returned.** Returns are recorded only for Merchant-fulfilled orders, so a rate over all shipped orders would be misleadingly low.
- **Revenue is concentrated.** Set and Kurta make 77% of net value, and 27.8% of SKUs generate 80% of it.
- **Cancellations are hard to predict.** The models reach a ROC-AUC of only 0.52–0.57, and the dashboard says so.

## Key features

| Aisle | Department | What it covers |
|---|---|---|
| 1 | [**Store Operations**](docs/screenshots/1-executive-overview.png) | Headline KPIs, sales trend, order outcomes, automated insights |
| 2 | [**Sales Floor**](docs/screenshots/2-sales-performance.png) | Trend explorer, weekday profile, state and city drill-down, channels and segments |
| 3 | [**Product Department**](docs/screenshots/3-product-intelligence.png) | Category focus, size curves, style leaderboard, SKU Pareto curve, stock against demand |
| 4 | [**Service Desk**](docs/screenshots/4-orders-cancellations.png) | Cancellation and return drivers, χ² and Kruskal-Wallis tests, cancellation-prediction experiments |
| 5 | [**Customer Insights**](docs/screenshots/5-wholesale-customers.png) | Wholesale customers, concentration, K-Means segments, one-step-ahead forecasting |
| 6 | [**Back Office**](docs/screenshots/6-finance-operations.png) | Receipts and expenses, warehouse tariffs, pricing reference |
| 7 | [**Quality Control**](docs/screenshots/7-data-quality.png) | Data-quality checks, comparison with the notebook, KPI glossary, data dictionary |

- **Shared filters** on the four Amazon pages: period, category, outcome, fulfilment, state, size, channel and more. They persist from page to page.
- **Fair comparisons.** Periods are compared by daily averages over complete days only.
- **Drill-down** from a state to its cities, from a category to its styles, and from a style or customer to its details.
- **Exports:** an Excel report of the current selection, CSV for the order lines and tables, and PNG for every chart.
- **Uncertainty is shown.** Segment rates carry 95% confidence intervals and a minimum volume.

<details>
<summary><b>More screenshots</b> (click to expand)</summary>

**Period comparison:** May 2022 against April
![Store Operations, May 2022](docs/screenshots/0-overview-may-comparison.png)

**Sales Floor**
![Sales Floor](docs/screenshots/2-sales-performance.png)

**Product Department**
![Product Department](docs/screenshots/3-product-intelligence.png)

**Service Desk**
![Service Desk](docs/screenshots/4-orders-cancellations.png)

**Drill-downs:** the cities of a state (left), and one style in detail (right)

<img src="docs/screenshots/drill-down-state.png" width="32%" alt="Cities of the selected state"> <img src="docs/screenshots/drill-down-style.png" width="62%" alt="Key figures, weekly trend and size mix of the selected style">

</details>

## Tech stack

| Area | Tools |
|---|---|
| App | Python 3.12, Streamlit 1.67 |
| Data | pandas 2.2, NumPy 2.0, PyArrow (Parquet) |
| Charts and export | Plotly 7.1, openpyxl (Excel) |
| Statistics, offline only | SciPy, statsmodels, scikit-posthocs |
| Machine learning, offline only | scikit-learn, imbalanced-learn, XGBoost, CatBoost |
| Quality | pytest, Ruff |

The dashboard needs only the six packages in `requirements.txt`. The statistics and model results were computed offline and are stored as Parquet and JSON files, so the app never trains a model.

## Project structure

```text
AisleAnalytics/
├── app.py                    Entry point
├── app_pages/                One file per page
├── src/
│   ├── config.py             Paths, constants and mappings
│   ├── data/                 Loading, cleaning, dashboard views, validation
│   ├── analysis/             KPI engine, insights, statistics
│   ├── models/               Offline ML experiments, reading and writing results
│   ├── visualization/        Theme, charts, filters, page components
│   └── utils/                Formatting, CSV and Excel export
├── assets/                   Logo and stylesheet
├── Data/
│   ├── 1_Raw/                Put the downloaded dataset here
│   └── 2_Processed/          Cleaned data, created on your computer by the build script
├── artifacts/results/        Statistics and model results; most are created by the build script
├── scripts/build_artifacts.py  Fills the two folders above from the raw data
├── notebooks/                The original analysis
├── tests/                    Test suite; reference_values.json is also read by the app
├── docs/                     Design system and screenshots
├── .streamlit/config.toml    Theme and server settings
├── requirements.txt          To run the dashboard
├── requirements-build.txt    To rebuild the results
└── requirements-dev.txt      To run the tests
```

## Installation and setup

**You need** Windows 10 or 11, Git and [Python 3.12](https://www.python.org/downloads/) with the `py` launcher, which the standard installer includes. The pinned package versions were chosen for Python 3.12.

**1. Get the project:**

```powershell
git clone https://github.com/MinShun1/AisleAnalytics.git
cd AisleAnalytics
```

**2. Create a virtual environment:**

```powershell
py -3.12 -m venv .venv
```

The commands below call the environment's own Python, `.venv\Scripts\python.exe`, directly. You do not need to activate the environment, so PowerShell's script policy cannot block you, and no other Python on your computer is used by mistake.

**3. Install the dependencies:**

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**4. Get the dataset.** This repository does not redistribute it, so download it from its source:

1. Download the [E-Commerce Sales Dataset from Kaggle](https://www.kaggle.com/datasets/thedevastator/unlock-profits-with-e-commerce-sales-data). A free account is required. The original contributor is **ANil**. The original data.world source page is no longer accessible.
2. Put the downloaded zip, or its seven CSV files, in `Data/1_Raw/`. The [instructions there](Data/1_Raw/README.md) list the file names.

## How to run

In the project folder:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open **<http://localhost:8501>** in your browser. The browser does not open by itself, because the app runs in headless mode. Press `Ctrl+C` in PowerShell to stop the app.

The app cleans the raw files itself, so the first page takes a few seconds longer after each start. The statistical tests and most model results appear once you have [built them](#rebuilding-from-the-raw-data).

| Problem | Solution |
|---|---|
| `py` is not recognised | Install Python 3.12 from python.org and keep "py launcher" selected |
| Port 8501 is busy | Run `.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502` and open <http://localhost:8502> |
| A different app opens | Another Streamlit app is still running on the same port, and Streamlit does not always warn about it. Stop the other app with `Ctrl+C`, or use another port as above |
| `No matching distribution found for streamlit==1.67.0` | The command used an older Python. This version needs Python 3.11 or later: run the command exactly as shown, starting with `.\.venv\Scripts\python.exe` |
| `No module named streamlit` | The dependencies are not in `.venv` yet. Repeat step 3 of the installation |
| `Failed to fetch dynamically imported module` | The browser still holds the page of another Streamlit app that used the same address. Press `Ctrl+F5`. If it comes back, make sure you start the app with the command above |
| *Filename too long* or `WinError 206` | Move the project to a short path, such as `C:\dev\AisleAnalytics` |
| `CERTIFICATE_VERIFY_FAILED` from pip | An antivirus or proxy inspects HTTPS. Pass its certificate with `--cert <file>` |
| "Data not available" | The dataset is not in `Data/1_Raw/` yet, or a file is missing. See step 4 of the installation |
| "Statistical results are not available" | The results have not been built yet. See [Rebuilding from the raw data](#rebuilding-from-the-raw-data) |

### Tests

The tests also need the statistics and ML packages, which take about 1.4 GB:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

Expected result: 67 passed, after the build described below. Without the dataset, 33 tests pass and 34 are skipped. With the dataset but without the build, one test fails, because it compares the cleaning code with the stored files. The results with the dataset were measured on input files reconstructed from the cleaned data, not on the original Kaggle download.

### Rebuilding from the raw data

This repeats the cleaning, the statistical tests and the ML experiments. It fills `Data/2_Processed/` and `artifacts/results/`, which the app then reads. The results that list single orders, customers or products are not in the repository, so the sections that show them stay empty until you do this.

With the dataset in `Data/1_Raw/`, install `requirements-dev.txt` as shown above, then run:

```powershell
.\.venv\Scripts\python.exe scripts\build_artifacts.py
```

The script takes a few minutes and ends with a comparison against the notebook's outputs. Add `--skip-models` to build only the cleaned data and the statistical tests, or `--save-models` to also save the fitted models (about 240 MB), which the dashboard never uses.

### Activating the environment (optional)

If you prefer to work in an activated environment, run `.\.venv\Scripts\Activate.ps1`. If PowerShell says that running scripts is disabled, run `Set-ExecutionPolicy -Scope Process Bypass` first. It applies only to that window. Then start the app with `python -m streamlit run app.py`.

## Configuration

**No API key, password or environment variable is needed.**

| Setting | Where |
|---|---|
| Theme colours, fonts and server | [`.streamlit/config.toml`](.streamlit/config.toml) |
| Paths, order-outcome mapping, state names, minimum volume | [`src/config.py`](src/config.py) |
| Design rules | [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) |

All paths are relative to the project folder, so it runs from any location.

## Methodology notes

| KPI | Definition |
|---|---|
| Gross order value | Sum of Amount over all order lines, including cancelled and returned ones |
| Net order value | Sum of Amount over lines that are not cancelled, returned, lost or damaged |
| Average order value | Net order value ÷ orders not cancelled, returned or lost |
| Cancellation rate | Cancelled orders ÷ all orders |
| Return rate | Returned orders ÷ orders with delivery tracking, which only Merchant-fulfilled orders have |

- **Two data layers.** `src/data/preprocessing.py` repeats the notebook's cleaning exactly, so its results can be checked against the notebook. `src/data/views.py` builds the tidier view that the dashboard shows.
- **Checked against the notebook.** Of 207 values printed by the original notebook, 180 match exactly. The others come from XGBoost, CatBoost, SMOTE and the forecasting optimisers. None changes a conclusion. The full comparison is on the Quality Control page.
- **Insights are fixed rules** applied to the current selection, not generated text.

The complete glossary, data dictionary and assumptions are on the Quality Control page of the app.

## Important notes

### Limitations

- Net order value is not accounting revenue or profit. The data has no fees, taxes or costs.
- Thirteen weeks of Amazon data are too few for a seasonality analysis, and the wholesale forecast rests on 11 monthly points.
- Stock is a single snapshot of unknown date, so days of cover are exploratory.
- The cancellation models are weak and not ready for production.

### Data, credits and licence

| | |
|---|---|
| Dataset | **E-Commerce Sales Dataset**, seven CSV files |
| Original author | **ANil** (`data.world/anilsharma87`). The original data.world source page is no longer accessible |
| Published on Kaggle by | **The Devastator**, [Unlock Profits with E-Commerce Sales Data](https://www.kaggle.com/datasets/thedevastator/unlock-profits-with-e-commerce-sales-data) |
| Licence | Listed as *"Other (specified in description)"*. The description asks users to credit the authors and gives no redistribution terms |

- **The dataset is not redistributed here,** because the licence does not clearly allow it. The cleaned data, the results that list single orders, customers or products, and the notebook outputs that show source rows are left out for the same reason. You create them on your own computer.
- **The published notebook leaves out customer names, order IDs and source rows.** Outputs that listed single orders, products, prices, stock records, expenses or tariffs are removed or shortened, and each place is marked. The notes no longer repeat such rows, except the pending amount and the final total used in the expense reconciliation. In summary tables, customer names, design codes and other identifiers are replaced by numbers or neutral labels, and one cell finds its example customer by a rule instead of by name. The calculations, all charts and the aggregate results are unchanged. The code that prints the rows is still there, so they appear when you run the notebook with the dataset. The published code gave the same results as the original notebook on input files reconstructed from the cleaned data. That comparison has not been repeated on the original Kaggle download.
- **No licence has been chosen for the code yet,** so this repository does not grant permission to reuse it.
- This is an independent portfolio project. It is not affiliated with or endorsed by Amazon.
