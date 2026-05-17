from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import HuberRegressor, LinearRegression
from sklearn.metrics import accuracy_score, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import PolynomialFeatures


class FilterRule(BaseModel):
    column: str
    operator: str
    value: str | float | int | bool | None = None


class ProfileRequest(BaseModel):
    file_path: str = Field(..., description="Absolute path to the uploaded dataset.")
    original_file_name: str | None = None


class AnalysisRequest(BaseModel):
    file_path: str
    x_column: str
    y_column: str | None = None
    chart_type: str = "scatter"
    aggregation: str = "none"
    include_regression: bool = False
    analysis_mode: str = "visual"
    regression_type: str = "linear"
    regression_degree: int = 2
    feature_columns: list[str] = Field(default_factory=list)
    size_column: str | None = None
    cluster_count: int = 3
    forecast_periods: int = 6
    ml_task: str = "auto"
    imputation_strategy: str = "drop"
    filters: list[FilterRule] = Field(default_factory=list)


app = FastAPI(title="SteepSight Analytics", version="1.0.0")

PALETTE_PRIMARY = "#C05800"
PALETTE_COOL = "#713600"
PALETTE_BLUSH = "#8E5A21"
PALETTE_ROSE = "#38240D"
PALETTE_TEXT = "#38240D"
PALETTE_SURFACE = "#FFFDF1"
PALETTE_PLOT = "#FFFDF7"
PALETTE_AREA = "rgba(253, 251, 212, 0.58)"
PALETTE_ACCENT = "rgba(253, 251, 212, 0.9)"
SERIES_COLORS = [PALETTE_PRIMARY, PALETTE_BLUSH, PALETTE_COOL, PALETTE_ROSE]
MAX_RENDER_ROWS = 10_000


def series_color(index: int) -> str:
    return SERIES_COLORS[index % len(SERIES_COLORS)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/datasets/profile")
def profile_dataset(request: ProfileRequest) -> dict[str, Any]:
    dataframe = load_dataframe(request.file_path)
    return build_profile(dataframe, request.original_file_name or Path(request.file_path).name)


@app.post("/datasets/analyze")
def analyze_dataset(request: AnalysisRequest) -> dict[str, Any]:
    dataframe = load_dataframe(request.file_path)
    filtered = apply_filters(dataframe, request.filters)
    analysis_mode = request.analysis_mode.lower()
    ensure_columns_exist(filtered, [request.x_column, request.y_column, request.size_column], required=False)
    ensure_columns_exist(filtered, request.feature_columns, required=False)

    advanced: dict[str, Any] = {"mode": analysis_mode}
    regression = None
    correlation = None
    traces: list[dict[str, Any]]
    layout: dict[str, Any]
    frame: pd.DataFrame
    narrative: str

    if analysis_mode == "visual":
        traces, layout, frame, narrative = build_chart(
            filtered,
            request.chart_type.lower(),
            request.x_column,
            request.y_column,
            request.aggregation.lower(),
            request.size_column,
            request.feature_columns,
        )

        if request.include_regression and request.y_column:
            regression = build_requested_regression(
                filtered,
                frame,
                request.x_column,
                request.y_column,
                request.regression_type.lower(),
                request.regression_degree,
                request.feature_columns,
                request.imputation_strategy,
            )
            correlation = regression["correlation"] if regression and "correlation" in regression else None
            if regression is not None and regression.get("trace") is not None:
                if regression.get("comparison_trace") is not None:
                    traces.append(regression["comparison_trace"])
                traces.append(regression["trace"])
                regression.pop("trace")
                regression.pop("comparison_trace", None)
            advanced["regression_type"] = request.regression_type.lower()
    elif analysis_mode == "clustering":
        cluster_result = build_clustering(filtered, request)
        traces, layout, frame, narrative = cluster_result["traces"], cluster_result["layout"], cluster_result["frame"], cluster_result["title"]
        advanced["clustering"] = cluster_result["details"]
    elif analysis_mode == "forecasting":
        forecast_result = build_forecast(filtered, request.x_column, request.y_column, request.forecast_periods)
        traces, layout, frame, narrative = forecast_result["traces"], forecast_result["layout"], forecast_result["frame"], forecast_result["title"]
        advanced["forecasting"] = forecast_result["details"]
    elif analysis_mode == "ml":
        ml_result = build_machine_learning_result(
            filtered,
            request.y_column,
            request.feature_columns,
            request.ml_task.lower(),
            request.imputation_strategy,
        )
        traces, layout, frame, narrative = ml_result["traces"], ml_result["layout"], ml_result["frame"], ml_result["title"]
        advanced["ml"] = ml_result["details"]
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported analysis mode '{request.analysis_mode}'.")

    x_summary = summarize_numeric_series(frame[request.x_column], request.x_column) if request.x_column in frame.columns else None
    y_summary = summarize_numeric_series(frame[request.y_column], request.y_column) if request.y_column and request.y_column in frame.columns else None

    insights = build_insights(
        chart_type=request.chart_type.lower(),
        analysis_mode=analysis_mode,
        x_column=request.x_column,
        y_column=request.y_column,
        filtered_rows=len(filtered),
        rendered_rows=len(frame),
        aggregation=request.aggregation.lower(),
        regression=regression,
        correlation=correlation,
        advanced=advanced,
    )

    return {
        "filtered_row_count": int(len(filtered)),
        "rendered_row_count": int(len(frame)),
        "dropped_row_count": int(len(filtered) - len(frame)),
        "chart_title": narrative,
        "traces": traces,
        "layout": layout,
        "correlation": correlation,
        "x_summary": x_summary,
        "y_summary": y_summary,
        "regression": regression,
        "advanced": advanced,
        "report": build_report(request, frame, filtered, narrative, regression, advanced),
        "insights": insights,
    }


def load_dataframe(file_path: str) -> pd.DataFrame:
    path = Path(file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Dataset '{file_path}' does not exist.")

    parquet_path = path.with_suffix(".parquet")
    source_mtime = path.stat().st_mtime
    if parquet_path.exists() and parquet_path.stat().st_mtime >= source_mtime:
        try:
            dataframe = pd.read_parquet(parquet_path)
            dataframe.columns = [str(column).strip() for column in dataframe.columns]
            return dataframe
        except Exception:
            # Fall through to source re-read and parquet regeneration.
            pass

    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            dataframe = pd.read_csv(path)
        elif suffix == ".xlsx":
            dataframe = pd.read_excel(path, engine="openpyxl")
        elif suffix == ".xls":
            dataframe = pd.read_excel(path, engine="xlrd")
        else:
            raise HTTPException(status_code=400, detail="Unsupported file type. Use CSV, XLS, or XLSX.")
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Unable to read dataset: {exc}") from exc

    dataframe.columns = [str(column).strip() for column in dataframe.columns]

    try:
        dataframe.to_parquet(parquet_path, index=False)
    except Exception:
        # Parquet cache is a best-effort optimization.
        pass

    return dataframe


def build_profile(dataframe: pd.DataFrame, dataset_name: str) -> dict[str, Any]:
    columns: list[dict[str, Any]] = []
    numeric_columns: list[str] = []
    categorical_columns: list[str] = []
    datetime_columns: list[str] = []

    for name in dataframe.columns:
        series = dataframe[name]
        kind = detect_column_kind(series)
        if kind == "numeric":
            numeric_columns.append(name)
        elif kind == "datetime":
            datetime_columns.append(name)
        else:
            categorical_columns.append(name)

        column_profile: dict[str, Any] = {
            "name": name,
            "kind": kind,
            "null_count": int(series.isna().sum()),
            "non_null_count": int(series.notna().sum()),
            "unique_count": int(series.nunique(dropna=True)),
            "sample_values": make_sample_values(series),
        }

        if kind == "numeric":
            numeric = pd.to_numeric(series, errors="coerce").dropna()
            if not numeric.empty:
                column_profile["min"] = float(numeric.min())
                column_profile["max"] = float(numeric.max())
                column_profile["mean"] = float(numeric.mean())

        columns.append(column_profile)

    preview_rows = encode_rows(dataframe.head(8))

    insights = [
        f"{dataset_name} contains {len(dataframe):,} rows across {len(dataframe.columns)} columns.",
        f"{len(numeric_columns)} numeric columns are ready for regression or correlation.",
    ]

    if categorical_columns:
        insights.append(f"{categorical_columns[0]} could work well as a grouping dimension.")

    suggested_x = numeric_columns + categorical_columns + datetime_columns
    suggested_y = numeric_columns

    return {
        "dataset_name": dataset_name,
        "row_count": int(len(dataframe)),
        "columns": columns,
        "preview_rows": preview_rows,
        "suggested_x_columns": suggested_x,
        "suggested_y_columns": suggested_y,
        "insights": insights,
    }


def detect_column_kind(series: pd.Series) -> str:
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    non_null = series.dropna()
    if non_null.empty:
        return "categorical"

    parsed_dates = pd.to_datetime(non_null, errors="coerce")
    if parsed_dates.notna().mean() > 0.9:
        return "datetime"

    parsed_numbers = pd.to_numeric(non_null, errors="coerce")
    if parsed_numbers.notna().mean() > 0.9:
        return "numeric"

    return "categorical"


def make_sample_values(series: pd.Series) -> list[str]:
    samples = series.dropna().astype(str).drop_duplicates().head(5).tolist()
    return [value[:40] for value in samples]


def encode_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for _, row in frame.iterrows():
        encoded: dict[str, Any] = {}
        for column, value in row.items():
            encoded[column] = encode_value(value)
        records.append(encoded)
    return records


def encode_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, (np.integer, np.floating)):
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def apply_filters(dataframe: pd.DataFrame, filters: list[FilterRule]) -> pd.DataFrame:
    result = dataframe.copy()
    for rule in filters:
        if rule.column not in result.columns:
            continue

        series = result[rule.column]
        operator = rule.operator.lower()

        if operator == "contains":
            result = result[series.astype(str).str.contains(str(rule.value), case=False, na=False)]
            continue

        if operator in {"eq", "neq"}:
            mask = series.astype(str).str.lower() == str(rule.value).lower()
            result = result[mask if operator == "eq" else ~mask]
            continue

        numeric_series = pd.to_numeric(series, errors="coerce")
        numeric_value = pd.to_numeric(pd.Series([rule.value]), errors="coerce").iloc[0]
        if pd.isna(numeric_value):
            continue

        if operator == "gt":
            result = result[numeric_series > numeric_value]
        elif operator == "gte":
            result = result[numeric_series >= numeric_value]
        elif operator == "lt":
            result = result[numeric_series < numeric_value]
        elif operator == "lte":
            result = result[numeric_series <= numeric_value]

    return result


def ensure_columns_exist(dataframe: pd.DataFrame, columns: list[str | None], required: bool) -> None:
    for column in columns:
        if not column:
            if required:
                raise HTTPException(status_code=400, detail="A required column is missing from the request.")
            continue
        if column not in dataframe.columns:
            raise HTTPException(status_code=400, detail=f"Column '{column}' was not found.")


def default_layout(x_title: str = "", y_title: str = "") -> dict[str, Any]:
    return {
        "x_title": x_title,
        "y_title": y_title,
        "theme": {"paper_color": PALETTE_SURFACE, "plot_color": PALETTE_PLOT},
    }


def normalize_imputation_strategy(strategy: str | None) -> str:
    normalized = (strategy or "drop").strip().lower()
    aliases = {
        "drop_missing": "drop",
        "fill_mean": "mean",
        "fill_zero": "zero",
        "fill_median": "median",
    }
    normalized = aliases.get(normalized, normalized)
    return normalized if normalized in {"drop", "mean", "median", "zero"} else "drop"


def downsample_frame(frame: pd.DataFrame, limit: int = MAX_RENDER_ROWS, preserve_order: bool = False) -> pd.DataFrame:
    if len(frame) <= limit:
        return frame
    if preserve_order:
        index = np.linspace(0, len(frame) - 1, num=limit, dtype=int)
        return frame.iloc[index].copy()
    return frame.sample(n=limit, random_state=42).sort_index().copy()


def impute_numeric_values(frame: pd.DataFrame, strategy: str) -> pd.DataFrame:
    numeric_frame = frame.apply(pd.to_numeric, errors="coerce")
    resolved = normalize_imputation_strategy(strategy)
    if resolved == "drop":
        return numeric_frame.dropna()
    if numeric_frame.empty:
        return numeric_frame
    if resolved == "zero":
        imputer = SimpleImputer(strategy="constant", fill_value=0.0, keep_empty_features=True)
    else:
        sklearn_strategy = "median" if resolved == "median" else "mean"
        imputer = SimpleImputer(strategy=sklearn_strategy, keep_empty_features=True)
    imputed = imputer.fit_transform(numeric_frame)
    imputed_frame = pd.DataFrame(imputed, columns=numeric_frame.columns, index=numeric_frame.index)
    return imputed_frame.dropna()


def build_numeric_regression_frame(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    imputation_strategy: str,
) -> pd.DataFrame:
    numeric_x = pd.to_numeric(frame[x_column], errors="coerce")
    numeric_y = pd.to_numeric(frame[y_column], errors="coerce")
    regression_frame = pd.DataFrame({x_column: numeric_x, y_column: numeric_y})
    resolved = normalize_imputation_strategy(imputation_strategy)
    if resolved == "drop":
        return regression_frame.dropna()
    regression_frame = regression_frame[regression_frame[y_column].notna()]
    if regression_frame.empty:
        return regression_frame
    imputed_x = impute_numeric_values(regression_frame[[x_column]], resolved)
    if imputed_x.empty:
        return regression_frame.iloc[0:0]
    merged = regression_frame.loc[imputed_x.index].copy()
    merged[x_column] = imputed_x[x_column]
    return merged.dropna()


def build_chart(
    dataframe: pd.DataFrame,
    chart_type: str,
    x_column: str,
    y_column: str | None,
    aggregation: str,
    size_column: str | None,
    feature_columns: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any], pd.DataFrame, str]:
    frame = downsample_frame(dataframe.copy(), preserve_order=chart_type in {"line", "area"})

    if chart_type == "histogram":
        numeric_x = pd.to_numeric(frame[x_column], errors="coerce").dropna()
        histogram_frame = pd.DataFrame({x_column: numeric_x})
        traces = [
            {
                "type": "histogram",
                "name": f"{x_column} distribution",
                "x": [encode_value(value) for value in histogram_frame[x_column].tolist()],
                "marker": {"color": PALETTE_PRIMARY},
                "opacity": 0.85,
            }
        ]
        return traces, default_layout(x_column, "Frequency"), histogram_frame, f"Distribution of {x_column}"

    if chart_type == "heatmap":
        numeric_columns = [column for column in (feature_columns or frame.columns.tolist()) if detect_column_kind(frame[column]) == "numeric"]
        if len(numeric_columns) < 2:
            raise HTTPException(status_code=400, detail="Heatmap needs at least two numeric columns.")
        selected = numeric_columns[:10]
        corr = frame[selected].apply(pd.to_numeric, errors="coerce").corr().fillna(0)
        traces = [{
            "type": "heatmap",
            "name": "Correlation heatmap",
            "x": selected,
            "y": selected,
            "z": corr.round(4).values.tolist(),
            "colorscale": [
                [0.0, PALETTE_COOL],
                [0.5, PALETTE_PRIMARY],
                [1.0, PALETTE_BLUSH],
            ],
        }]
        return traces, default_layout("Features", "Features"), corr.reset_index(drop=False), "Correlation heatmap"

    if chart_type == "pie":
        grouped = build_grouped_values(frame, x_column, y_column, aggregation)
        value_column = grouped.columns[-1]
        traces = [{
            "type": "pie",
            "name": f"{value_column} share",
            "labels": [encode_value(value) for value in grouped[x_column].tolist()],
            "values": [encode_value(value) for value in grouped[value_column].tolist()],
            "hole": 0.28,
            "marker": {"colors": [series_color(index) for index in range(len(grouped))]},
        }]
        return traces, default_layout(x_column, value_column), grouped, f"Share of {value_column} by {x_column}"

    if chart_type == "bar":
        grouped = build_grouped_values(frame, x_column, y_column, aggregation)
        y_name = grouped.columns[-1]
        traces = [
            {
                "type": "bar",
                "name": y_name,
                "x": [encode_value(value) for value in grouped[x_column].tolist()],
                "y": [encode_value(value) for value in grouped[y_name].tolist()],
                "marker": {"color": PALETTE_BLUSH},
            }
        ]
        return traces, default_layout(x_column, y_name), grouped, f"{y_name} by {x_column}"

    if y_column is None:
        raise HTTPException(status_code=400, detail="This chart requires both X and Y columns.")

    numeric_y = pd.to_numeric(frame[y_column], errors="coerce")
    working = pd.DataFrame({x_column: frame[x_column], y_column: numeric_y}).dropna(subset=[y_column])

    if chart_type == "bubble":
        if not size_column:
            raise HTTPException(status_code=400, detail="Bubble chart needs a size column.")
        working[size_column] = pd.to_numeric(frame[size_column], errors="coerce")
        working = working.dropna(subset=[size_column])

    if aggregation != "none" and chart_type not in {"scatter", "bubble"}:
        working = aggregate_frame(working, x_column, y_column, aggregation)
        y_column = working.columns[-1]

    if chart_type in {"line", "area"}:
        working = sort_frame_for_line(working, x_column)
        traces = [{
            "type": "scatter",
            "mode": "lines+markers",
            "name": f"{y_column} vs {x_column}",
            "x": [encode_value(value) for value in working[x_column].tolist()],
            "y": [encode_value(value) for value in working[y_column].tolist()],
            "line": {"color": PALETTE_ROSE, "width": 3},
            "marker": {"color": PALETTE_PRIMARY, "size": 9},
            "fill": "tozeroy" if chart_type == "area" else None,
            "fillcolor": PALETTE_AREA if chart_type == "area" else None,
        }]
    elif chart_type == "box":
        traces = [
            {
                "type": "box",
                "name": y_column,
                "x": [encode_value(value) for value in working[x_column].tolist()],
                "y": [encode_value(value) for value in working[y_column].tolist()],
                "marker": {"color": PALETTE_BLUSH},
                "line": {"color": PALETTE_ROSE},
            }
        ]
    elif chart_type == "violin":
        traces = [{
            "type": "violin",
            "name": y_column,
            "x": [encode_value(value) for value in working[x_column].tolist()],
            "y": [encode_value(value) for value in working[y_column].tolist()],
            "line": {"color": PALETTE_ROSE},
            "fillcolor": "rgba(253, 251, 212, 0.72)",
            "box": {"visible": True},
            "meanline": {"visible": True},
        }]
    elif chart_type == "bubble":
        size_values = pd.to_numeric(working[size_column], errors="coerce").fillna(0)
        sizeref = max(size_values.max() / 48, 1)
        traces = [{
            "type": "scatter",
            "mode": "markers",
            "name": f"{y_column} vs {x_column}",
            "x": [encode_value(value) for value in working[x_column].tolist()],
            "y": [encode_value(value) for value in working[y_column].tolist()],
            "marker": {
                "color": PALETTE_PRIMARY,
                "opacity": 0.7,
                "size": [max(float(value), 6.0) for value in size_values.tolist()],
                "sizemode": "area",
                "sizeref": sizeref,
                "line": {"color": PALETTE_ROSE, "width": 1},
            },
        }]
    else:
        traces = [
            {
                "type": "scatter",
                "mode": "markers",
                "name": f"{y_column} vs {x_column}",
                "x": [encode_value(value) for value in working[x_column].tolist()],
                "y": [encode_value(value) for value in working[y_column].tolist()],
                "marker": {"color": PALETTE_PRIMARY, "size": 10, "line": {"color": PALETTE_ROSE, "width": 1}},
                "line": {"color": PALETTE_ROSE, "width": 3},
            }
        ]

    return traces, default_layout(x_column, y_column), working, f"{y_column} against {x_column}"


def aggregate_frame(frame: pd.DataFrame, x_column: str, y_column: str, aggregation: str) -> pd.DataFrame:
    valid = {"mean", "sum", "median", "min", "max", "count"}
    if aggregation not in valid:
        aggregation = "mean"

    grouped = frame.groupby(x_column, dropna=False)[y_column]
    if aggregation == "count":
        aggregated = grouped.count().reset_index(name=f"{aggregation}_{y_column}")
    else:
        aggregated = getattr(grouped, aggregation)().reset_index(name=f"{aggregation}_{y_column}")
    return aggregated


def build_grouped_values(frame: pd.DataFrame, x_column: str, y_column: str | None, aggregation: str) -> pd.DataFrame:
    if y_column is None:
        return frame.groupby(x_column, dropna=False).size().reset_index(name="count")

    numeric_y = pd.to_numeric(frame[y_column], errors="coerce")
    working = pd.DataFrame({x_column: frame[x_column], y_column: numeric_y}).dropna()
    return aggregate_frame(working, x_column, y_column, "sum" if aggregation == "none" else aggregation)


def sort_frame_for_line(frame: pd.DataFrame, x_column: str) -> pd.DataFrame:
    try:
        converted = pd.to_datetime(frame[x_column], errors="coerce")
        if converted.notna().any():
            return frame.assign(_sort_key=converted).sort_values("_sort_key").drop(columns="_sort_key")
    except Exception:  # noqa: BLE001
        pass

    numeric = pd.to_numeric(frame[x_column], errors="coerce")
    if numeric.notna().any():
        return frame.assign(_sort_key=numeric).sort_values("_sort_key").drop(columns="_sort_key")

    return frame.sort_values(by=x_column, key=lambda series: series.astype(str))


def build_requested_regression(
    filtered: pd.DataFrame,
    rendered: pd.DataFrame,
    x_column: str,
    y_column: str,
    regression_type: str,
    regression_degree: int,
    feature_columns: list[str],
    imputation_strategy: str,
) -> dict[str, Any] | None:
    if regression_type == "polynomial":
        resolved_y_column = resolve_rendered_y_column(rendered, x_column, y_column)
        if not resolved_y_column or not supports_numeric_regression(rendered, x_column, resolved_y_column):
            return None
        return build_polynomial_regression(rendered, x_column, resolved_y_column, max(regression_degree, 2), imputation_strategy)
    if regression_type == "multiple":
        predictors = prioritize_unique([x_column, *feature_columns])
        return build_multiple_regression(filtered, predictors, y_column, imputation_strategy)
    resolved_y_column = resolve_rendered_y_column(rendered, x_column, y_column)
    if not resolved_y_column or not supports_numeric_regression(rendered, x_column, resolved_y_column):
        return None
    return build_linear_regression(rendered, x_column, resolved_y_column, imputation_strategy)


def resolve_rendered_y_column(frame: pd.DataFrame, x_column: str, y_column: str) -> str | None:
    if y_column in frame.columns:
        return y_column

    preferred_suffixes = (
        f"_{y_column}",
        y_column.lower(),
    )
    candidates = [
        column
        for column in frame.columns
        if column != x_column and any(column.lower().endswith(suffix.lower()) for suffix in preferred_suffixes)
    ]
    if candidates:
        return candidates[0]

    fallback_candidates = [column for column in frame.columns if column != x_column]
    if len(fallback_candidates) == 1:
        return fallback_candidates[0]

    return None


def supports_numeric_regression(frame: pd.DataFrame, x_column: str, y_column: str) -> bool:
    if x_column not in frame.columns or y_column not in frame.columns:
        return False
    return (
        detect_column_kind(frame[x_column]) == "numeric"
        and detect_column_kind(frame[y_column]) == "numeric"
    )


def build_linear_regression(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    imputation_strategy: str,
) -> dict[str, Any] | None:
    regression_frame = build_numeric_regression_frame(frame, x_column, y_column, imputation_strategy)

    if len(regression_frame) < 2:
        return None

    regression = stats.linregress(regression_frame[x_column], regression_frame[y_column])
    x_sorted = regression_frame[x_column].sort_values()
    y_predicted = regression.slope * x_sorted + regression.intercept

    return {
        "type": "linear",
        "slope": float(regression.slope),
        "intercept": float(regression.intercept),
        "r_squared": float(regression.rvalue**2),
        "correlation": float(regression.rvalue),
        "p_value": float(regression.pvalue),
        "standard_error": float(regression.stderr),
        "equation": f"y = {regression.slope:.4f}x + {regression.intercept:.4f}",
        "trace": {
            "type": "scatter",
            "mode": "lines",
            "name": "Linear regression",
            "x": [encode_value(value) for value in x_sorted.tolist()],
            "y": [encode_value(value) for value in y_predicted.tolist()],
            "line": {"color": PALETTE_BLUSH, "dash": "dash", "width": 3},
        },
    }


def build_polynomial_regression(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    degree: int,
    imputation_strategy: str,
) -> dict[str, Any] | None:
    regression_frame = build_numeric_regression_frame(frame, x_column, y_column, imputation_strategy)
    if len(regression_frame) < degree + 1:
        return None

    x_values = regression_frame[x_column].to_numpy().reshape(-1, 1)
    y_values = regression_frame[y_column].to_numpy()
    poly = PolynomialFeatures(degree=degree, include_bias=False)
    transformed = poly.fit_transform(x_values)
    model = LinearRegression()
    model.fit(transformed, y_values)
    predictions = model.predict(transformed)

    x_sorted = np.sort(regression_frame[x_column].to_numpy())
    sorted_predictions = model.predict(poly.transform(x_sorted.reshape(-1, 1)))
    coefficients = [float(model.intercept_), *[float(value) for value in model.coef_.tolist()]]

    return {
        "type": "polynomial",
        "degree": degree,
        "equation": build_polynomial_equation(coefficients),
        "r_squared": float(r2_score(y_values, predictions)),
        "correlation": float(np.corrcoef(y_values, predictions)[0, 1]),
        "coefficients": coefficients,
        "trace": {
            "type": "scatter",
            "mode": "lines",
            "name": f"Polynomial fit (d={degree})",
            "x": [encode_value(value) for value in x_sorted.tolist()],
            "y": [encode_value(value) for value in sorted_predictions.tolist()],
            "line": {"color": PALETTE_ROSE, "dash": "dot", "width": 3},
        },
    }


def build_multiple_regression(
    frame: pd.DataFrame,
    feature_columns: list[str],
    target_column: str,
    imputation_strategy: str,
) -> dict[str, Any] | None:
    features = [column for column in feature_columns if column != target_column]
    if len(features) < 2:
        return None

    working = frame[features + [target_column]].copy()
    target_numeric = pd.to_numeric(working[target_column], errors="coerce")
    feature_numeric = working[features].apply(pd.to_numeric, errors="coerce")

    resolved = normalize_imputation_strategy(imputation_strategy)
    if resolved == "drop":
        working = pd.concat([feature_numeric, target_numeric.rename(target_column)], axis=1).dropna()
    else:
        valid_target = target_numeric.notna()
        feature_numeric = feature_numeric.loc[valid_target]
        target_numeric = target_numeric.loc[valid_target]
        if target_numeric.empty:
            return None
        imputed_features = impute_numeric_values(feature_numeric, resolved)
        if imputed_features.empty:
            return None
        working = imputed_features.copy()
        working[target_column] = target_numeric.loc[imputed_features.index]
        working = working.dropna(subset=[target_column])

    if len(working) < 4:
        return None

    model = LinearRegression()
    model.fit(working[features], working[target_column])
    predictions = model.predict(working[features])
    comparison = pd.DataFrame({
        "row_index": np.arange(len(predictions)),
        "actual": working[target_column].to_numpy(),
        "predicted": predictions,
    })

    coefficients = [{"feature": feature, "coefficient": float(value)} for feature, value in zip(features, model.coef_)]
    return {
        "type": "multiple",
        "features": features,
        "intercept": float(model.intercept_),
        "r_squared": float(r2_score(working[target_column], predictions)),
        "coefficients": coefficients,
        "equation": build_multiple_equation(model.intercept_, coefficients),
        "comparison_trace": {
            "type": "scatter",
            "mode": "markers",
            "name": "Actual response",
            "x": [int(value) for value in comparison["row_index"].tolist()],
            "y": [encode_value(value) for value in comparison["actual"].tolist()],
            "marker": {"color": PALETTE_COOL, "size": 9},
        },
        "trace": {
            "type": "scatter",
            "mode": "lines+markers",
            "name": "Predicted response",
            "x": [int(value) for value in comparison["row_index"].tolist()],
            "y": [encode_value(value) for value in comparison["predicted"].tolist()],
            "line": {"color": PALETTE_BLUSH, "dash": "dash", "width": 3},
        },
    }


def summarize_numeric_series(series: pd.Series | None, column_name: str | None) -> dict[str, Any] | None:
    if series is None or column_name is None:
        return None

    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return None

    return {
        "column": column_name,
        "min": float(numeric.min()),
        "max": float(numeric.max()),
        "mean": float(numeric.mean()),
        "median": float(numeric.median()),
        "std_dev": float(numeric.std(ddof=0)),
    }


def build_clustering(dataframe: pd.DataFrame, request: AnalysisRequest) -> dict[str, Any]:
    feature_columns = request.feature_columns or prioritize_unique([request.x_column, request.y_column])
    features = [column for column in feature_columns if column and detect_column_kind(dataframe[column]) == "numeric"]
    if len(features) < 2:
        raise HTTPException(status_code=400, detail="Clustering needs at least two numeric feature columns.")

    sampled = downsample_frame(dataframe, preserve_order=False)
    numeric_features = sampled[features].apply(pd.to_numeric, errors="coerce")
    resolved = normalize_imputation_strategy(request.imputation_strategy)
    working = numeric_features.dropna() if resolved == "drop" else impute_numeric_values(numeric_features, resolved)
    if len(working) < request.cluster_count:
        raise HTTPException(status_code=400, detail="Not enough complete rows for clustering.")

    model = KMeans(n_clusters=max(request.cluster_count, 2), n_init=10, random_state=42)
    labels = model.fit_predict(working)
    cluster_frame = working.copy()
    cluster_frame["cluster"] = labels.astype(int)
    x_feature, y_feature = features[:2]
    centers = pd.DataFrame(model.cluster_centers_, columns=features)
    cluster_labels = build_cluster_labels(centers, [x_feature, y_feature])

    traces: list[dict[str, Any]] = []
    for cluster_id in sorted(cluster_frame["cluster"].unique()):
        subset = cluster_frame[cluster_frame["cluster"] == cluster_id]
        traces.append({
            "type": "scatter",
            "mode": "markers",
            "name": cluster_labels.get(int(cluster_id), f"Cluster {cluster_id + 1}"),
            "x": [encode_value(value) for value in subset[x_feature].tolist()],
            "y": [encode_value(value) for value in subset[y_feature].tolist()],
            "marker": {"size": 10, "opacity": 0.78, "color": series_color(int(cluster_id))},
        })

    traces.append({
        "type": "scatter",
        "mode": "markers",
        "name": "Centers",
        "x": [encode_value(value) for value in centers[x_feature].tolist()],
        "y": [encode_value(value) for value in centers[y_feature].tolist()],
        "marker": {"size": 18, "symbol": "diamond", "color": PALETTE_ROSE, "line": {"color": PALETTE_TEXT, "width": 2}},
    })

    return {
        "traces": traces,
        "layout": default_layout(x_feature, y_feature),
        "frame": cluster_frame,
        "title": f"Clusters across {x_feature} and {y_feature}",
        "details": {
            "cluster_count": int(request.cluster_count),
            "features": features,
            "counts": [
                {
                    "cluster": int(index),
                    "label": cluster_labels.get(int(index), f"Cluster {int(index) + 1}"),
                    "count": int(value),
                }
                for index, value in cluster_frame["cluster"].value_counts().sort_index().items()
            ],
            "centers": encode_rows(centers),
            "cluster_labels": [{"cluster": cluster_id, "label": label} for cluster_id, label in cluster_labels.items()],
            "inertia": float(model.inertia_),
        },
    }


def build_forecast(dataframe: pd.DataFrame, x_column: str | None, y_column: str | None, periods: int) -> dict[str, Any]:
    if not x_column or not y_column:
        raise HTTPException(status_code=400, detail="Forecasting needs both an X and Y column.")

    base = dataframe[[x_column, y_column]].copy()
    base[y_column] = pd.to_numeric(base[y_column], errors="coerce")
    base = base.dropna(subset=[y_column])
    if len(base) < 3:
        raise HTTPException(status_code=400, detail="Forecasting needs at least three usable observations.")

    base, formatter, future_x_values, granularity_label = prepare_forecast_series(base, x_column, y_column, max(periods, 1))
    if len(base) < 3:
        raise HTTPException(status_code=400, detail="Forecasting needs at least three usable time periods.")

    series = winsorize_series(base[y_column].astype(float))
    time_index = base["_time"].to_numpy(dtype=float)
    robust_model = build_robust_trend_model(time_index, series.to_numpy())
    in_sample_trend = predict_with_trend_model(robust_model, time_index)

    seasonal_period = select_seasonal_period(granularity_label, len(base))
    seasonal_component = build_seasonal_component(series.to_numpy(), in_sample_trend, seasonal_period)
    in_sample_prediction = in_sample_trend + seasonal_component["in_sample"]

    future_x = np.array(future_x_values, dtype=float)
    future_trend = predict_with_trend_model(robust_model, future_x)
    future_seasonal = seasonal_component["future"](np.arange(len(future_x), dtype=int))
    future_y = future_trend + future_seasonal
    if (series > 0).mean() > 0.85:
        future_y = np.maximum(future_y, 0.0)

    interval = build_forecast_interval(series.to_numpy(), in_sample_prediction, future_y, z_score=1.64)
    lower = interval["lower"]
    upper = interval["upper"]

    observed_mode = "lines+markers" if len(base) <= 72 else "lines"
    observed_trace_x = [formatter(value) for value in base["_time"].tolist()]
    future_trace_x = [formatter(float(value)) for value in future_x.tolist()]
    future_x_for_details = future_x.tolist()

    return {
        "traces": [
            {
                "type": "scatter",
                "mode": observed_mode,
                "name": "Observed",
                "x": observed_trace_x,
                "y": [encode_value(value) for value in base[y_column].tolist()],
                "line": {"color": PALETTE_COOL, "width": 3},
                "marker": {"color": PALETTE_COOL, "size": 7},
            },
            {
                "type": "scatter",
                "mode": "lines",
                "name": "Lower confidence",
                "x": future_trace_x,
                "y": [encode_value(value) for value in lower.tolist()],
                "line": {"color": PALETTE_ACCENT, "width": 0},
                "hoverinfo": "skip",
                "showlegend": False,
            },
            {
                "type": "scatter",
                "mode": "lines",
                "name": "Forecast range",
                "x": future_trace_x,
                "y": [encode_value(value) for value in upper.tolist()],
                "line": {"color": PALETTE_ACCENT, "width": 0},
                "fill": "tonexty",
                "fillcolor": PALETTE_AREA,
                "hovertemplate": "Range: %{y:,.2f}<extra>Forecast range</extra>",
            },
            {
                "type": "scatter",
                "mode": "lines+markers",
                "name": "Forecast",
                "x": future_trace_x,
                "y": [encode_value(value) for value in future_y.tolist()],
                "line": {"color": PALETTE_PRIMARY, "dash": "dash", "width": 4},
                "marker": {"color": PALETTE_PRIMARY, "size": 10, "symbol": "diamond"},
            },
        ],
        "layout": default_layout(x_column, y_column),
        "frame": base[[x_column, y_column]].copy(),
        "title": f"{granularity_label.title()} forecast for {y_column}",
        "details": {
            "periods": int(periods),
            "slope": float(robust_model["linear"].coef_[0]),
            "intercept": float(robust_model["linear"].intercept_),
            "granularity": granularity_label,
            "observed_points": int(len(base)),
            "seasonal_period": int(seasonal_period),
            "trend_model": "huber" if robust_model["kind"] == "huber" else "linear",
            "forecast_points": [
                {
                    "x": formatter(float(x_value)),
                    "y": float(y_value),
                    "lower": float(y_lower),
                    "upper": float(y_upper),
                }
                for x_value, y_value, y_lower, y_upper in zip(future_x_for_details, future_y.tolist(), lower.tolist(), upper.tolist())
            ],
        },
    }


def winsorize_series(series: pd.Series, low_quantile: float = 0.02, high_quantile: float = 0.98) -> pd.Series:
    if len(series) < 24:
        return series
    low = float(series.quantile(low_quantile))
    high = float(series.quantile(high_quantile))
    if high <= low:
        return series
    return series.clip(lower=low, upper=high)


def build_robust_trend_model(x_values: np.ndarray, y_values: np.ndarray) -> dict[str, Any]:
    x_feature = x_values.reshape(-1, 1)
    huber = HuberRegressor(epsilon=1.4, alpha=0.001)
    linear = LinearRegression()

    try:
        huber.fit(x_feature, y_values)
        linear.coef_ = np.array([float(huber.coef_[0])])
        linear.intercept_ = float(huber.intercept_)
        return {"kind": "huber", "huber": huber, "linear": linear}
    except Exception:  # noqa: BLE001
        linear.fit(x_feature, y_values)
        return {"kind": "linear", "linear": linear}


def predict_with_trend_model(model: dict[str, Any], x_values: np.ndarray) -> np.ndarray:
    x_feature = x_values.reshape(-1, 1)
    if model["kind"] == "huber":
        return model["huber"].predict(x_feature)
    return model["linear"].predict(x_feature)


def select_seasonal_period(granularity_label: str, series_length: int) -> int:
    if granularity_label == "monthly" and series_length >= 24:
        return 12
    if granularity_label == "weekly" and series_length >= 30:
        return 13
    if granularity_label == "daily" and series_length >= 28:
        return 7
    return 0


def build_seasonal_component(y_values: np.ndarray, trend_values: np.ndarray, period: int) -> dict[str, Any]:
    if period <= 1:
        return {"in_sample": np.zeros_like(y_values), "future": lambda positions: np.zeros_like(positions, dtype=float)}

    residual = y_values - trend_values
    seasonal_pattern = np.zeros(period, dtype=float)
    for position in range(period):
        bucket = residual[np.arange(len(residual)) % period == position]
        seasonal_pattern[position] = float(np.median(bucket)) if len(bucket) else 0.0

    seasonal_pattern = seasonal_pattern - seasonal_pattern.mean()
    in_sample = np.array([seasonal_pattern[index % period] for index in range(len(y_values))], dtype=float)

    def future_component(positions: np.ndarray) -> np.ndarray:
        start = len(y_values)
        return np.array([seasonal_pattern[(start + int(step)) % period] for step in positions], dtype=float)

    return {"in_sample": in_sample, "future": future_component}


def build_forecast_interval(
    observed: np.ndarray,
    fitted: np.ndarray,
    forecast: np.ndarray,
    z_score: float = 1.64,
) -> dict[str, np.ndarray]:
    residual = observed - fitted
    center = float(np.median(residual))
    mad = float(np.median(np.abs(residual - center)))
    sigma = mad * 1.4826 if mad > 0 else float(np.std(residual))
    sigma = max(sigma, float(np.std(observed)) * 0.05, 1.0)

    horizon = np.arange(1, len(forecast) + 1, dtype=float)
    scale = np.sqrt(1.0 + 0.08 * horizon)
    radius = z_score * sigma * scale
    return {"lower": forecast - radius, "upper": forecast + radius}


def prepare_forecast_series(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    periods: int,
) -> tuple[pd.DataFrame, Any, list[float], str]:
    parsed_dates = pd.to_datetime(frame[x_column], errors="coerce")
    if parsed_dates.notna().mean() > 0.8:
        return prepare_datetime_forecast_series(frame, x_column, y_column, parsed_dates, periods)

    time_values, formatter = coerce_time_axis(frame[x_column])
    prepared = (
        frame.assign(_time=time_values)
        .dropna(subset=["_time"])
        .groupby("_time", as_index=False, dropna=False)
        .agg({x_column: "first", y_column: "mean"})
        .sort_values("_time")
        .reset_index(drop=True)
    )
    step = infer_time_step(prepared["_time"])
    future_values = [float(prepared["_time"].iloc[-1]) + step * (index + 1) for index in range(periods)]
    return prepared, formatter, future_values, "trend"


def prepare_datetime_forecast_series(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    parsed_dates: pd.Series,
    periods: int,
) -> tuple[pd.DataFrame, Any, list[float], str]:
    dated = frame.assign(_date=parsed_dates).dropna(subset=["_date"]).copy()
    if dated.empty:
        raise HTTPException(status_code=400, detail="Forecasting could not parse the chosen X column as time.")

    frequency, granularity_label = choose_forecast_frequency(dated["_date"])
    aggregated = (
        dated.set_index("_date")[y_column]
        .resample(frequency)
        .sum(min_count=1)
        .dropna()
        .reset_index()
    )
    aggregated[x_column] = aggregated["_date"]
    aggregated["_time"] = np.arange(len(aggregated), dtype=float)

    date_lookup = dict(zip(aggregated["_time"].tolist(), aggregated["_date"].tolist()))
    future_dates = pd.date_range(
        start=aggregated["_date"].iloc[-1] + pd.tseries.frequencies.to_offset(frequency),
        periods=periods,
        freq=frequency,
    )
    future_start = float(len(aggregated))
    future_values = [future_start + index for index in range(periods)]
    for index, future_date in enumerate(future_dates):
        date_lookup[future_start + index] = future_date

    def formatter(value: float) -> str:
        resolved = date_lookup.get(float(value))
        if resolved is None:
            return str(value)
        return pd.Timestamp(resolved).isoformat()

    prepared = aggregated[[x_column, y_column, "_time"]].copy()
    return prepared, formatter, future_values, granularity_label


def choose_forecast_frequency(series: pd.Series) -> tuple[str, str]:
    normalized = pd.to_datetime(series, errors="coerce").dropna().sort_values()
    if normalized.empty:
        return "D", "daily"

    unique_days = normalized.dt.normalize().nunique()
    span_days = max((normalized.max() - normalized.min()).days, 1)

    if unique_days > 540 or span_days > 900:
        return "MS", "monthly"
    if unique_days > 160 or span_days > 240:
        return "W-MON", "weekly"
    return "D", "daily"


def build_machine_learning_result(
    dataframe: pd.DataFrame,
    target_column: str | None,
    feature_columns: list[str],
    ml_task: str,
    imputation_strategy: str,
) -> dict[str, Any]:
    if not target_column:
        raise HTTPException(status_code=400, detail="Machine learning mode needs a target column.")

    candidate_features = [column for column in prioritize_unique(feature_columns) if column != target_column]
    if not candidate_features:
        candidate_features = [column for column in dataframe.columns if column != target_column]

    working = dataframe[candidate_features + [target_column]].copy()
    resolved_task = resolve_ml_task(ml_task, detect_column_kind(working[target_column]))
    resolved_imputation = normalize_imputation_strategy(imputation_strategy)

    if resolved_task == "regression":
        working[target_column] = pd.to_numeric(working[target_column], errors="coerce")
    working = working[working[target_column].notna()]

    if resolved_imputation == "drop":
        working = working.dropna(subset=candidate_features)
    else:
        numeric_features = [column for column in candidate_features if detect_column_kind(working[column]) == "numeric"]
        categorical_features = [column for column in candidate_features if column not in numeric_features]

        if numeric_features:
            numeric_imputed = impute_numeric_values(working[numeric_features], resolved_imputation)
            working = working.loc[numeric_imputed.index].copy()
            working.loc[:, numeric_features] = numeric_imputed

        if categorical_features:
            categorical_frame = working[categorical_features].astype("string")
            categorical_imputer = SimpleImputer(strategy="most_frequent", keep_empty_features=True)
            categorical_values = categorical_imputer.fit_transform(categorical_frame)
            working.loc[:, categorical_features] = categorical_values

    if len(working) < 20:
        raise HTTPException(status_code=400, detail="Machine learning needs at least 20 usable rows.")

    encoded_features = pd.get_dummies(working[candidate_features], drop_first=False)
    if encoded_features.empty:
        raise HTTPException(status_code=400, detail="No usable feature columns were found for ML.")

    target_values = working[target_column]
    x_train, x_test, y_train, y_test = train_test_split(
        encoded_features,
        target_values,
        test_size=0.25,
        random_state=42,
        stratify=target_values if resolved_task == "classification" and target_values.nunique() > 1 else None,
    )

    details: dict[str, Any] = {"task": resolved_task}
    if resolved_task == "classification":
        model = RandomForestClassifier(n_estimators=180, random_state=42)
        model.fit(x_train, y_train.astype(str))
        predictions = model.predict(x_test)
        details["accuracy"] = float(accuracy_score(y_test.astype(str), predictions))
    else:
        y_train_numeric = pd.to_numeric(y_train, errors="coerce")
        y_test_numeric = pd.to_numeric(y_test, errors="coerce")
        valid_train = y_train_numeric.notna()
        valid_test = y_test_numeric.notna()
        x_train = x_train.loc[valid_train]
        x_test = x_test.loc[valid_test]
        y_train_numeric = y_train_numeric.loc[valid_train]
        y_test_numeric = y_test_numeric.loc[valid_test]
        model = RandomForestRegressor(n_estimators=220, random_state=42)
        model.fit(x_train, y_train_numeric)
        predictions = model.predict(x_test)
        details["r_squared"] = float(r2_score(y_test_numeric, predictions))
        details["rmse"] = float(np.sqrt(mean_squared_error(y_test_numeric, predictions)))

    importances = pd.Series(model.feature_importances_, index=x_train.columns).sort_values(ascending=False).head(10)
    details["top_features"] = [{"feature": str(name), "importance": float(value)} for name, value in importances.items()]

    return {
        "traces": [{
            "type": "bar",
            "name": "Feature importance",
            "x": importances.index.tolist(),
            "y": [float(value) for value in importances.tolist()],
            "marker": {"color": PALETTE_PRIMARY},
        }],
        "layout": default_layout("Feature", "Importance"),
        "frame": working,
        "title": f"ML model summary for {target_column}",
        "details": details,
    }


def resolve_ml_task(ml_task: str, target_kind: str) -> str:
    if ml_task in {"classification", "regression"}:
        return ml_task
    return "classification" if target_kind == "categorical" else "regression"


def coerce_time_axis(series: pd.Series) -> tuple[pd.Series, Any]:
    parsed_dates = pd.to_datetime(series, errors="coerce")
    if parsed_dates.notna().mean() > 0.8:
        origin = parsed_dates.dropna().min()
        numeric = (parsed_dates - origin).dt.total_seconds()
        return numeric, lambda value: (origin + timedelta(seconds=float(value))).isoformat()

    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().mean() > 0.8:
        return numeric, lambda value: float(value)

    ordered = pd.Series(np.arange(len(series)), index=series.index, dtype=float)
    return ordered, lambda value: int(value)


def infer_time_step(series: pd.Series) -> float:
    diffs = series.sort_values().diff().dropna()
    if diffs.empty:
        return 1.0
    step = float(diffs.median())
    return step if step != 0 else 1.0


def build_polynomial_equation(coefficients: list[float]) -> str:
    terms = [f"{coefficients[0]:.4f}"]
    for power, coefficient in enumerate(coefficients[1:], start=1):
        terms.append(f"{coefficient:.4f}x" if power == 1 else f"{coefficient:.4f}x^{power}")
    return "y = " + " + ".join(terms)


def build_multiple_equation(intercept: float, coefficients: list[dict[str, Any]]) -> str:
    terms = [f"{intercept:.4f}"]
    terms.extend(f"{item['coefficient']:.4f}*{item['feature']}" for item in coefficients)
    return "y = " + " + ".join(terms)


def build_report(
    request: AnalysisRequest,
    frame: pd.DataFrame,
    filtered: pd.DataFrame,
    title: str,
    regression: dict[str, Any] | None,
    advanced: dict[str, Any],
) -> dict[str, Any]:
    sections = [{
        "heading": "Scope",
        "summary": f"{title} was generated in {request.analysis_mode.lower()} mode.",
        "bullets": [
            f"{len(filtered):,} rows remained after filtering.",
            f"{len(frame):,} rows fed the rendered analysis output.",
            f"Primary X column: {request.x_column or 'n/a'}",
            f"Primary Y column: {request.y_column or 'n/a'}",
        ],
    }]

    if regression:
        sections.append({
            "heading": "Regression",
            "summary": regression.get("equation", "Regression details are available."),
            "bullets": [f"Regression type: {regression.get('type', 'linear')}", f"R-squared: {regression.get('r_squared', 0):.4f}"],
        })

    for key in ("clustering", "forecasting", "ml"):
        if advanced.get(key):
            sections.append({"heading": key.title(), "summary": f"{key.title()} details are included in this run.", "bullets": []})

    return {
        "title": "SteepSight analysis report",
        "subtitle": title,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "sections": sections,
    }


def prioritize_unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def build_cluster_labels(centers: pd.DataFrame, feature_names: list[str]) -> dict[int, str]:
    labels: dict[int, str] = {}
    used: dict[str, int] = {}

    for cluster_id, (_, row) in enumerate(centers.iterrows()):
        parts = [
            describe_cluster_feature(row[feature], centers[feature], feature)
            for feature in feature_names
            if feature in centers.columns
        ]
        label = " / ".join(parts) if parts else f"Cluster {cluster_id + 1}"

        if label in used:
            used[label] += 1
            label = f"{label} #{used[label]}"
        else:
            used[label] = 1

        labels[cluster_id] = label

    return labels


def describe_cluster_feature(value: float, series: pd.Series, feature_name: str) -> str:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return feature_name.replace("_", " ")

    minimum = float(numeric.min())
    maximum = float(numeric.max())
    spread = maximum - minimum

    if spread <= 1e-9:
        qualifier = "Typical"
    else:
        position = (float(value) - minimum) / spread
        if len(numeric) >= 3:
            if position <= 0.25:
                qualifier = "Low"
            elif position >= 0.75:
                qualifier = "High"
            else:
                qualifier = "Mid"
        else:
            qualifier = "Low" if position < 0.5 else "High"

    return f"{qualifier} {feature_name.replace('_', ' ')}"


def build_insights(
    chart_type: str,
    analysis_mode: str,
    x_column: str,
    y_column: str | None,
    filtered_rows: int,
    rendered_rows: int,
    aggregation: str,
    regression: dict[str, Any] | None,
    correlation: float | None,
    advanced: dict[str, Any],
) -> list[str]:
    insights = [
        f"{rendered_rows:,} rows were rendered from {filtered_rows:,} rows after filtering.",
        f"{analysis_mode.title()} mode is centered on {x_column or 'the selected features'}.",
    ]

    if y_column:
        insights.append(f"{y_column} is the response metric in this comparison.")

    if aggregation != "none":
        insights.append(f"Values were aggregated using {aggregation}.")

    if regression:
        insights.append(f"Regression equation: {regression['equation']}.")

    if correlation is not None:
        strength = "strong" if abs(correlation) >= 0.7 else "moderate" if abs(correlation) >= 0.4 else "weak"
        direction = "positive" if correlation >= 0 else "negative"
        insights.append(f"The relationship is {strength} and {direction} with r = {correlation:.3f}.")

    if advanced.get("clustering"):
        insights.append(f"Clustering produced {advanced['clustering'].get('cluster_count', 0)} groups.")

    if advanced.get("forecasting"):
        insights.append(f"Forecasting generated {advanced['forecasting'].get('periods', 0)} projected points.")

    if advanced.get("ml"):
        ml_details = advanced["ml"]
        score = ml_details.get("accuracy", ml_details.get("r_squared", 0))
        insights.append(f"ML mode ran a {ml_details.get('task', 'model')} workflow with score {score:.3f}.")

    return insights
