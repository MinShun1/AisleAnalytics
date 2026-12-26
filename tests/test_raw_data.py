"""The raw Kaggle data is not committed. These tests cover finding it in
Data/1_Raw/ (always run, on tiny stand-in files) and the full raw → processed
pipeline (runs only after the dataset has been downloaded, and needs the files
that scripts/build_artifacts.py stores in Data/2_Processed/)."""
import io
import zipfile

import pandas as pd
import pytest

from src.config import RAW_FILES
from src.data import loader
from src.data.app_cache import DATASETS
from src.models import artifacts as art

# File names as they appear in the Kaggle download (one with the ampersand
# variant the Kaggle page shows) — the loader must accept all of them.
KAGGLE_NAMES = ["Amazon Sale Report.csv", "Cloud Warehouse Compersion Chart.csv", "Expense IIGF.csv",
                "International sale Report.csv", "May-2022.csv", "P & L March 2021.csv", "Sale Report.csv"]


def _write_zip(path, names):
    with zipfile.ZipFile(path, "w") as zf:
        for name in names:
            zf.writestr(f"archive/{name}", "a,b\n1,2\n")


def test_finds_a_zip_under_any_name(tmp_path):
    _write_zip(tmp_path / "archive.zip", KAGGLE_NAMES)
    source, problems = loader.find_raw_data(tmp_path)
    assert not problems and source.is_zip and set(source.members) == set(RAW_FILES)
    frames = loader.read_raw(tmp_path)
    assert set(frames) == set(RAW_FILES) and all(len(df) == 1 for df in frames.values())


def test_finds_extracted_csv_files_in_subfolders(tmp_path):
    folder = tmp_path / "unlock-profits"
    folder.mkdir()
    for name in KAGGLE_NAMES:
        (folder / name.replace("&", " ")).write_text("a,b\n1,2\n", encoding="utf-8")
    source, problems = loader.find_raw_data(tmp_path)
    assert not problems and not source.is_zip


def test_reports_what_is_missing(tmp_path):
    assert "Download it from" in loader.check_raw_data(tmp_path)[0]          # empty folder
    _write_zip(tmp_path / "partial.zip", KAGGLE_NAMES[:5])
    message = loader.check_raw_data(tmp_path)[0]
    assert "incomplete" in message and "Sale Report.csv" in message
    with pytest.raises(loader.DatasetNotFoundError):
        loader.read_raw(tmp_path)


def test_raw_pipeline_reproduces_the_committed_processed_files(raw_data):
    """After downloading the dataset: the cleaning code turns it into exactly
    the processed files that scripts/build_artifacts.py stored."""
    frames = raw_data.as_dict()
    for name in DATASETS:
        buffer = io.BytesIO()
        art._parquet_safe(frames[name]).to_parquet(buffer, index=False)   # same path as save_processed()
        rebuilt = pd.read_parquet(io.BytesIO(buffer.getvalue()))
        pd.testing.assert_frame_equal(rebuilt, art.load_processed(name), obj=name)
