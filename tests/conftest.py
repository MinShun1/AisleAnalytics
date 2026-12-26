import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.app_cache import DATASETS  # noqa: E402
from src.data.loader import check_raw_data, read_raw  # noqa: E402
from src.data.preprocessing import AnalysisData, build_analysis_data  # noqa: E402
from src.data.validation import load_reference  # noqa: E402
from src.models import artifacts as art  # noqa: E402


def processed_analysis_data() -> AnalysisData:
    """The analysis frames as stored in Data/2_Processed/ (no raw data needed)."""
    frames = {name: art.load_processed(name) for name in DATASETS}
    # The notebook's `amazon` variable kept Date as the raw '%m-%d-%y' string.
    source = frames["amazon"].assign(Date=frames["amazon"]["Date"].dt.strftime("%m-%d-%y"))
    return AnalysisData(amazon_source=source, **frames)


@pytest.fixture(scope="session")
def data() -> AnalysisData:
    """Built from the raw Kaggle data when it is in Data/1_Raw/, otherwise
    loaded from the processed files, if they have been built. Either way the
    same notebook reference values are checked."""
    if not check_raw_data():
        return build_analysis_data(read_raw())
    if not art.processed_available(DATASETS):
        pytest.skip("Neither the raw dataset nor the processed files are available.")
    return processed_analysis_data()


@pytest.fixture(scope="session")
def raw_data() -> AnalysisData:
    """Only for tests of the raw-data pipeline itself."""
    problems = check_raw_data()
    if problems:
        pytest.skip("Raw Kaggle data not in Data/1_Raw/ (not committed; see README → Rebuilding from the raw data).")
    return build_analysis_data(read_raw())


@pytest.fixture(scope="session")
def ref():
    return load_reference()
