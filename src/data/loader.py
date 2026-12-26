"""Read the seven raw Kaggle CSVs.

The raw data is not part of the repository (its licence is unclear). Download
the dataset from Kaggle and put it in ``Data/1_Raw/`` as either

* the downloaded ``.zip`` archive, under any name, or
* the seven extracted ``.csv`` files (sub-folders are fine).

File names are matched loosely (case, spaces and punctuation are ignored), so
``P  L March 2021.csv``, ``P L March 2021.csv`` and ``P & L March 2021.csv``
are the same file.
"""
from __future__ import annotations

import re
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import KAGGLE_URL, RAW_DIR, RAW_FILES


class DatasetNotFoundError(FileNotFoundError):
    """Raised when the raw dataset is missing or incomplete."""


def _key(file_name: str) -> str:
    """'P  L March 2021.csv' -> 'plmarch2021csv' (case, spaces, punctuation ignored)."""
    return re.sub(r"[^a-z0-9]", "", Path(file_name).name.lower().replace("&", ""))


_WANTED = {_key(name): dataset for dataset, name in RAW_FILES.items()}


@dataclass(frozen=True)
class RawSource:
    """Where the seven CSVs were found: a zip archive or a folder."""
    path: Path
    members: dict        # dataset key -> member name (zip) or file path (folder)

    @property
    def is_zip(self) -> bool:
        return self.path.suffix.lower() == ".zip"


def _match(names) -> dict:
    found = {}
    for name in names:
        dataset = _WANTED.get(_key(name))
        if dataset and dataset not in found:
            found[dataset] = name
    return found


def find_raw_data(raw_dir: Path = RAW_DIR) -> tuple[RawSource | None, list[str]]:
    """Locate a complete copy of the raw data in ``raw_dir``.

    Returns ``(source, [])`` when one is found, else ``(None, problems)`` with
    user-facing messages."""
    if not raw_dir.exists():
        return None, [_missing_message(raw_dir)]
    best: dict = {}
    for archive in sorted(raw_dir.rglob("*.zip")):
        try:
            with zipfile.ZipFile(archive) as zf:
                found = _match(n for n in zf.namelist() if n.lower().endswith(".csv"))
        except zipfile.BadZipFile:
            continue
        if len(found) == len(RAW_FILES):
            return RawSource(archive, found), []
        best = max(best, found, key=len)
    found = _match(str(p) for p in raw_dir.rglob("*.csv"))
    if len(found) == len(RAW_FILES):
        return RawSource(raw_dir, found), []
    best = max(best, found, key=len)
    if not best:
        return None, [_missing_message(raw_dir)]
    missing = [RAW_FILES[d] for d in RAW_FILES if d not in best]
    return None, [f"Raw data in '{raw_dir.name}' is incomplete; missing: " + ", ".join(f"'{m}'" for m in missing)]


def _missing_message(raw_dir: Path) -> str:
    return (f"Raw dataset not found in 'Data/{raw_dir.name}/'. Download it from {KAGGLE_URL} and put the "
            "downloaded .zip (any name) or its seven CSV files there.")


def check_raw_data(raw_dir: Path = RAW_DIR) -> list[str]:
    """Problems with the raw data (an empty list means it is usable)."""
    return find_raw_data(raw_dir)[1]


def read_raw(raw_dir: Path = RAW_DIR) -> dict[str, pd.DataFrame]:
    """Load the seven raw CSVs exactly as the notebook did (``pd.read_csv``
    with default arguments), keyed by the notebook's dataset names."""
    source, problems = find_raw_data(raw_dir)
    if source is None:
        raise DatasetNotFoundError(" ".join(problems))
    dfs: dict[str, pd.DataFrame] = {}
    with warnings.catch_warnings():
        # Same DtypeWarning the notebook shows for the unlabelled 'Unnamed: 22'
        # column, which is dropped later.
        warnings.simplefilter("ignore", pd.errors.DtypeWarning)
        if source.is_zip:
            with zipfile.ZipFile(source.path) as zf:
                for dataset in RAW_FILES:
                    with zf.open(source.members[dataset]) as fh:
                        dfs[dataset] = pd.read_csv(fh)
        else:
            for dataset in RAW_FILES:
                dfs[dataset] = pd.read_csv(source.members[dataset])
    return dfs
