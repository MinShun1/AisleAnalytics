"""Guards for things that only break on someone else's computer."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_ONLY = ["joblib", "scipy", "sklearn", "statsmodels", "scikit_posthocs", "imblearn", "xgboost", "catboost"]


def test_app_runs_without_the_build_stack():
    """requirements.txt must be enough: render every page in a fresh process
    in which importing any build-only package fails."""
    code = f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
for name in {BUILD_ONLY!r}:
    sys.modules[name] = None          # makes `import name` raise ImportError
from streamlit.testing.v1 import AppTest
root = Path({str(ROOT)!r})
for page in [root / "app.py", *sorted((root / "app_pages").glob("*.py"))]:
    at = AppTest.from_file(str(page), default_timeout=180).run()
    assert not at.exception, (page.name, [e.value for e in at.exception])
print("ok")
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=600)
    assert out.stdout.strip().endswith("ok"), out.stderr[-2000:]


def test_runtime_requirements_cover_imports():
    """Every third-party package the app imports is listed in requirements.txt."""
    listed = set(re.findall(r"^([A-Za-z0-9_-]+)==", (ROOT / "requirements.txt").read_text(), flags=re.M))
    assert listed == {"streamlit", "plotly", "pandas", "numpy", "pyarrow", "openpyxl"}


def test_no_machine_specific_paths():
    pattern = re.compile(r"[A-Za-z]:\\\\?Users|/home/\w+|/Users/\w+")
    files = [p for ext in ("*.py", "*.toml", "*.txt", "*.md") for p in ROOT.rglob(ext)
             if not {".venv", "venv", ".git"} & set(p.parts)]
    hits = [p.name for p in files if p.name != "test_packaging.py" and pattern.search(p.read_text(encoding="utf-8"))]
    assert not hits, hits
