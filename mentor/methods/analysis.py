"""Safe local dataset loading, column inference, descriptives, and p-value formatting."""

from __future__ import annotations

import csv
import io
import math
import zipfile
from dataclasses import dataclass

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from scipy import stats


class AnalysisError(ValueError):
    """Safe, translatable analysis error; params never contain uploaded cell contents."""

    def __init__(self, message_key: str, params: dict[str, str] | None = None):
        self.message_key = message_key
        self.params = params or {}
        super().__init__(message_key)


@dataclass(frozen=True)
class Descriptive:
    n: int
    mean: float
    sd: float
    median: float
    iqr: float
    minimum: float
    maximum: float


def _clean_frame(frame: pd.DataFrame, max_rows: int, max_columns: int) -> pd.DataFrame:
    if frame.empty:
        raise AnalysisError("methods.data_empty")
    if len(frame) > max_rows or len(frame.columns) > max_columns:
        raise AnalysisError("methods.data_too_large")
    names: list[str] = []
    used: set[str] = set()
    for index, raw in enumerate(frame.columns, 1):
        base = str(raw).strip() or f"column_{index}"
        name = base
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        names.append(name)
        used.add(name)
    frame.columns = names
    return frame.replace(r"^\s*$", np.nan, regex=True).replace({"NA": np.nan, "NaN": np.nan, "nan": np.nan})


def load_csv(
    data: bytes, max_bytes: int = 10_000_000, max_rows: int = 50_000, max_columns: int = 100
) -> pd.DataFrame:
    if not data or len(data) > max_bytes:
        raise AnalysisError("methods.data_too_large" if data else "methods.data_empty")
    text = None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise AnalysisError("methods.csv_encoding")
    try:
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
            delimiter = dialect.delimiter
        except csv.Error:
            # Sniffer needs more than one column; a consistent single-column CSV is valid.
            delimiter = ","
        frame = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=object, keep_default_na=True)
    except (csv.Error, pd.errors.ParserError, UnicodeError, ValueError) as exc:
        raise AnalysisError("methods.csv_invalid") from exc
    return _clean_frame(frame, max_rows, max_columns)


def load_xlsx(
    data: bytes,
    max_bytes: int = 10_000_000,
    max_unzipped_bytes: int = 60_000_000,
    max_rows: int = 50_000,
    max_columns: int = 100,
) -> pd.DataFrame:
    if not data or len(data) > max_bytes:
        raise AnalysisError("methods.data_too_large" if data else "methods.data_empty")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > max_unzipped_bytes:
                raise AnalysisError("methods.xlsx_too_large")
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = workbook.worksheets[0]
        if sheet.max_row and sheet.max_row > max_rows + 1:
            raise AnalysisError("methods.data_too_large")
        if sheet.max_column and sheet.max_column > max_columns:
            raise AnalysisError("methods.data_too_large")
        iterator = sheet.iter_rows(values_only=True)
        headers = next(iterator, None)
        if not headers:
            raise AnalysisError("methods.data_empty")
        if len(headers) > max_columns:
            raise AnalysisError("methods.data_too_large")
        rows = []
        for row_number, row in enumerate(iterator, start=1):
            if row_number > max_rows or len(row) > max_columns:
                raise AnalysisError("methods.data_too_large")
            rows.append(row)
        frame = pd.DataFrame(rows, columns=[str(x or "") for x in headers])
    except AnalysisError:
        raise
    except Exception as exc:
        raise AnalysisError("methods.xlsx_invalid") from exc
    return _clean_frame(frame, max_rows, max_columns)


def infer_column_type(series: pd.Series, name: str = "") -> str:
    values = series.dropna()
    if values.empty:
        return "categorical"
    numeric = pd.to_numeric(values, errors="coerce")
    looks_numeric = numeric.notna().mean() >= 0.9
    if (
        name.lower() == "id"
        or name.lower().endswith("_id")
        or (
            values.astype(str).nunique() == len(values)
            and not looks_numeric
            and not pd.api.types.is_numeric_dtype(values)
        )
    ):
        return "id"
    if numeric.notna().mean() >= 0.9:
        numbers = numeric.dropna()
        distinct = numbers.nunique()
        if (
            distinct <= 7
            and np.allclose(numbers, np.round(numbers))
            and numbers.min() >= 1
            and numbers.max() <= 7
        ):
            return "likert"
        return "numeric"
    return "categorical"


def missing_report(frame: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "column": col,
                "missing": int(frame[col].isna().sum()),
                "percent": 100 * frame[col].isna().mean(),
            }
            for col in frame.columns
        ]
    )


def describe_numeric(series: pd.Series) -> Descriptive:
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if len(values) < 2 or values.nunique() < 2:
        raise AnalysisError("methods.constant_or_small")
    return Descriptive(
        len(values),
        float(values.mean()),
        float(values.std(ddof=1)),
        float(values.median()),
        float(values.quantile(0.75) - values.quantile(0.25)),
        float(values.min()),
        float(values.max()),
    )


def format_p(p: float) -> str:
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError("p must be between 0 and 1")
    if p < 0.001:
        return "< .001"
    return f"{p:.3f}".lstrip("0")


def check_group_assumptions(
    frame: pd.DataFrame, outcome: str, group: str, shapiro_max_n: int = 5_000
) -> list[dict[str, object]]:
    """Return normality diagnostics attached to the group they describe."""
    if outcome not in frame or group not in frame:
        raise AnalysisError("methods.wrong_column")
    cleaned = frame[[outcome, group]].copy()
    cleaned[outcome] = pd.to_numeric(cleaned[outcome], errors="coerce")
    cleaned = cleaned.dropna(subset=[group])
    diagnostics = []
    for level in pd.unique(cleaned[group]):
        sample = cleaned.loc[cleaned[group] == level, outcome].dropna().to_numpy(float)
        note = ""
        p_value = None
        if len(sample) < 3 or len(sample) > shapiro_max_n or (len(sample) and np.var(sample) == 0):
            note = "unavailable"
        elif len(sample):
            p_value = float(stats.shapiro(sample).pvalue)
            if not math.isfinite(p_value):
                p_value = None
                note = "unavailable"
        diagnostics.append({"group": level, "n": len(sample), "shapiro_p": p_value, "note": note})
    return diagnostics


def check_group_levene(frame: pd.DataFrame, outcome: str, group: str) -> float | None:
    """Return a median-centred Levene p-value when at least two usable groups exist."""
    if outcome not in frame or group not in frame:
        raise AnalysisError("methods.wrong_column")
    cleaned = frame[[outcome, group]].copy()
    cleaned[outcome] = pd.to_numeric(cleaned[outcome], errors="coerce")
    cleaned = cleaned.dropna()
    samples = [
        cleaned.loc[cleaned[group] == label, outcome].to_numpy(float)
        for label in pd.unique(cleaned[group])
    ]
    if len(samples) < 2 or any(len(sample) < 2 for sample in samples):
        return None
    value = float(stats.levene(*samples, center="median").pvalue)
    return value if math.isfinite(value) else None
