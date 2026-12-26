"""Exports: spreadsheet-safe CSV and a multi-sheet Excel report.

Text cells that start with ``=``, ``+``, ``-``, ``@``, tab or carriage return
are prefixed with an apostrophe so spreadsheet software shows them as text
instead of evaluating them as formulas ("CSV injection"). Numeric columns
are never modified.
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import Mapping

import pandas as pd

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _neutralise(value):
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def sanitize_for_export(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of ``df`` with formula-like text cells neutralised."""
    out = df.copy()
    for col in out.columns:
        s = out[col]
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            out[col] = s.map(_neutralise)
    return out


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    # UTF-8 with BOM so Excel opens ₹ and other non-ASCII text correctly.
    return sanitize_for_export(df).to_csv(index=False).encode("utf-8-sig")


def excel_report(sheets: Mapping[str, pd.DataFrame], summary: Mapping[str, object],
                 title: str = "E-Commerce Analytics report") -> bytes:
    """Workbook with a 'Summary' sheet (title, generation time, filters and
    KPIs as key/value rows) followed by one sheet per table."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        rows = [("Report", title), ("Generated", datetime.now().strftime("%Y-%m-%d %H:%M"))]
        rows += [(str(k), "" if v is None else str(v)) for k, v in summary.items()]
        pd.DataFrame(rows, columns=["Item", "Value"]).to_excel(xw, sheet_name="Summary", index=False)
        for name, frame in sheets.items():
            safe_name = name[:31]
            data = sanitize_for_export(frame)
            for col in data.select_dtypes(include=["datetimetz"]).columns:
                data[col] = data[col].dt.tz_localize(None)
            data.to_excel(xw, sheet_name=safe_name, index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for column in ws.columns:
                width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
                ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 60)
    return buf.getvalue()
