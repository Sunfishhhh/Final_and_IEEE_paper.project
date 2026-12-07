"""Reproducible GRD-04 data pipeline for the StoreNet H4 household.

Primary analysis uses H4_Wh.csv (one-minute energy records). H4_W.csv is used
only for a separate cross-file validation after the empirically observed
one-hour daylight-saving timestamp alignment.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

START = pd.Timestamp("2020-04-20 00:00:00")
END = pd.Timestamp("2020-04-26 23:59:00")
HOUSEHOLD = "H4"

ENERGY_COLUMNS = [
    "date", "Discharge(Wh)", "Charge(Wh)", "Production(Wh)",
    "Consumption(Wh)", "Feed-in(Wh)", "From grid(Wh)",
    "State of Charge(%)",
]
NUMERIC_COLUMNS = ENERGY_COLUMNS[1:]
POWER_COLUMNS = [
    "Discharge(W)", "Charge(W)", "Production(W)",
    "Consumption(W)", "State of Charge(%)",
]


class DataValidationError(ValueError):
    """Raised when the supplied dataset cannot safely support the analysis."""


def load_dataset(path: str | Path) -> pd.DataFrame:
    """Load the primary H4 energy file and validate its required columns."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Primary dataset not found: {path}")
    frame = pd.read_csv(path, low_memory=False)
    frame.columns = [str(c).strip() for c in frame.columns]
    missing = [c for c in ENERGY_COLUMNS if c not in frame.columns]
    if missing:
        raise DataValidationError(
            "H4_Wh.csv is missing required columns: " + ", ".join(missing)
        )
    frame = frame[ENERGY_COLUMNS].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    for column in NUMERIC_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def filter_period(frame: pd.DataFrame, start: pd.Timestamp = START,
                  end: pd.Timestamp = END) -> pd.DataFrame:
    """Apply the documented inclusive seven-day H4 filter."""
    if frame.empty:
        raise DataValidationError("The loaded dataset contains no rows.")
    filtered = frame.loc[frame["date"].between(start, end, inclusive="both")].copy()
    if filtered.empty:
        raise DataValidationError(
            f"The selected filter returned no rows: {start} through {end}."
        )
    return filtered.sort_values("date").reset_index(drop=True)


def clean_data(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean the filtered observations without deleting statistical outliers."""
    before = len(frame)
    invalid_dates = int(frame["date"].isna().sum())
    missing_before = int(frame[NUMERIC_COLUMNS].isna().sum().sum())
    duplicate_timestamps = int(frame["date"].duplicated(keep="first").sum())

    cleaned = frame.dropna(subset=["date"]).copy()
    cleaned = cleaned.drop_duplicates(subset=["date"], keep="first")
    missing_rows = int(cleaned[NUMERIC_COLUMNS].isna().any(axis=1).sum())
    cleaned = cleaned.dropna(subset=NUMERIC_COLUMNS).copy()
    cleaned = cleaned.sort_values("date").reset_index(drop=True)

    negative_counts = {
        column: int((cleaned[column] < 0).sum()) for column in NUMERIC_COLUMNS
    }
    soc_out_of_range = int(
        ((cleaned["State of Charge(%)"] < 0) |
         (cleaned["State of Charge(%)"] > 100)).sum()
    )
    gaps = cleaned["date"].diff().dropna().dt.total_seconds().div(60)
    non_one_minute_gaps = int((gaps != 1).sum())
    max_gap_minutes = float(gaps.max()) if not gaps.empty else 0.0

    summary = {
        "rows_before_cleaning": before,
        "invalid_timestamps": invalid_dates,
        "missing_numeric_cells_before_cleaning": missing_before,
        "duplicate_timestamps_removed": duplicate_timestamps,
        "rows_with_missing_measurements_removed": missing_rows,
        "negative_measurement_counts": negative_counts,
        "state_of_charge_out_of_range": soc_out_of_range,
        "non_one_minute_gaps_within_filter": non_one_minute_gaps,
        "largest_timestamp_gap_minutes": max_gap_minutes,
        "rows_after_cleaning": len(cleaned),
        "outliers_removed": 0,
        "outlier_policy": "IQR flags are reported; no statistical outliers are removed.",
    }
    if len(cleaned) < 3:
        raise DataValidationError("Insufficient valid observations after cleaning.")
    return cleaned, summary


def derive_engineering_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    """Derive average kW from one-minute Wh intervals and operating modes."""
    result = frame.copy()
    # Wh per one-minute interval / (1/60 h) / 1000 = Wh * 0.06 kW.
    mapping = {
        "Discharge(Wh)": "discharge_kw",
        "Charge(Wh)": "charge_kw",
        "Production(Wh)": "pv_generation_kw",
        "Consumption(Wh)": "load_kw",
        "Feed-in(Wh)": "grid_export_kw",
        "From grid(Wh)": "grid_import_kw",
    }
    for source, target in mapping.items():
        result[target] = result[source] * 0.06

    result["battery_power_kw"] = result["discharge_kw"] - result["charge_kw"]
    result["estimated_no_battery_grid_kw"] = (
        result["load_kw"] - result["pv_generation_kw"]
    ).clip(lower=0)

    charging = (result["Charge(Wh)"] > 0) & (result["Discharge(Wh)"] == 0)
    discharging = (result["Discharge(Wh)"] > 0) & (result["Charge(Wh)"] == 0)
    idle = (result["Charge(Wh)"] == 0) & (result["Discharge(Wh)"] == 0)
    result["operating_mode"] = np.select(
        [charging, discharging, idle],
        ["Charging", "Discharging", "Idle"],
        default="Simultaneous",
    )

    result["energy_balance_residual_wh"] = (
        result["From grid(Wh)"] + result["Production(Wh)"]
        + result["Discharge(Wh)"] - result["Consumption(Wh)"]
        - result["Charge(Wh)"] - result["Feed-in(Wh)"]
    )
    result["energy_balance_flag"] = result["energy_balance_residual_wh"].abs() > 0.02
    return result


def descriptive_statistics(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute descriptive statistics; standard deviation/variance use ddof=1."""
    variables = {
        "Household consumption": ("load_kw", "kW"),
        "Grid import": ("grid_import_kw", "kW"),
        "Battery net power": ("battery_power_kw", "kW"),
        "State of charge": ("State of Charge(%)", "%"),
    }
    rows = []
    for label, (column, unit) in variables.items():
        values = frame[column].to_numpy(dtype=float)
        n = values.size
        if n == 0:
            continue
        q1, q3 = np.percentile(values, [25, 75])
        rows.append({
            "variable": label,
            "source_column": column,
            "unit": unit,
            "count": int(n),
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "sample_std_ddof1": float(np.std(values, ddof=1)) if n > 1 else None,
            "sample_variance_ddof1": float(np.var(values, ddof=1)) if n > 1 else None,
            "minimum": float(np.min(values)),
            "maximum": float(np.max(values)),
            "range": float(np.ptp(values)),
            "skewness_pandas_adjusted": float(pd.Series(values).skew()),
            "q1": float(q1),
            "q3": float(q3),
            "iqr": float(q3 - q1),
        })
    return pd.DataFrame(rows)


def iqr_outlier_assessment(frame: pd.DataFrame) -> pd.DataFrame:
    """Flag observations outside 1.5*IQR fences; do not remove them."""
    variables = [
        ("Household consumption", "load_kw", "kW"),
        ("Grid import", "grid_import_kw", "kW"),
        ("Battery net power", "battery_power_kw", "kW"),
    ]
    rows = []
    for label, column, unit in variables:
        values = frame[column].to_numpy(dtype=float)
        q1, q3 = np.percentile(values, [25, 75])
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        low_count = int((values < lower).sum())
        high_count = int((values > upper).sum())
        rows.append({
            "variable": label, "column": column, "unit": unit,
            "q1": float(q1), "q3": float(q3), "iqr": float(iqr),
            "lower_fence": float(lower), "upper_fence": float(upper),
            "low_outliers": low_count, "high_outliers": high_count,
            "flagged_total": low_count + high_count,
            "flagged_percent": float((low_count + high_count) / len(values) * 100),
            "action": "Flagged only; retained for analysis and engineering review.",
        })
    return pd.DataFrame(rows)


def compare_operating_modes(frame: pd.DataFrame) -> pd.DataFrame:
    """Compare load, grid import, battery power, and SOC by operating mode."""
    metrics = [
        ("load_kw", "mean_load_kw"),
        ("grid_import_kw", "mean_grid_import_kw"),
        ("battery_power_kw", "mean_battery_net_power_kw"),
        ("State of Charge(%)", "mean_soc_percent"),
    ]
    rows = []
    order = ["Charging", "Discharging", "Idle", "Simultaneous"]
    for mode in order:
        group = frame.loc[frame["operating_mode"] == mode]
        if group.empty:
            continue
        row = {"operating_mode": mode, "count": int(len(group))}
        for column, output in metrics:
            row[output] = float(group[column].mean())
        row["median_load_kw"] = float(group["load_kw"].median())
        row["median_grid_import_kw"] = float(group["grid_import_kw"].median())
        rows.append(row)
    return pd.DataFrame(rows)


def correlation_table(frame: pd.DataFrame) -> pd.DataFrame:
    variables = [
        ("Household consumption", "load_kw"),
        ("Battery discharge", "discharge_kw"),
        ("Battery net power", "battery_power_kw"),
        ("Grid import", "grid_import_kw"),
        ("State of charge", "State of Charge(%)"),
    ]
    rows = []
    for i, (label_a, col_a) in enumerate(variables):
        for label_b, col_b in variables[i + 1:]:
            x = frame[col_a].to_numpy(dtype=float)
            y = frame[col_b].to_numpy(dtype=float)
            coefficient = float(np.corrcoef(x, y)[0, 1]) if np.std(x) and np.std(y) else None
            rows.append({"variable_1": label_a, "variable_2": label_b,
                         "pearson_r": coefficient,
                         "method": "Pearson product-moment correlation"})
    return pd.DataFrame(rows)


def validate_power_file(power_path: str | Path, energy_subset: pd.DataFrame) -> dict[str, Any]:
    """Cross-check energy-derived average power against H4_W.csv.

    The W file's timestamps are one hour earlier during the observed Irish
    daylight-saving interval. Shift only for validation; the primary timeline
    remains the H4_Wh timestamp.
    """
    path = Path(power_path)
    if not path.exists():
        return {"available": False, "message": "H4_W.csv not supplied; cross-file check skipped."}
    power = pd.read_csv(path, low_memory=False)
    power.columns = [str(c).strip() for c in power.columns]
    if "date" not in power.columns or any(c not in power.columns for c in POWER_COLUMNS):
        return {"available": False, "message": "H4_W.csv does not contain all expected power fields."}
    power = power[["date"] + POWER_COLUMNS].copy()
    power["date"] = pd.to_datetime(power["date"], errors="coerce")
    for column in POWER_COLUMNS:
        power[column] = pd.to_numeric(power[column], errors="coerce")
    dst_start = pd.Timestamp("2020-03-29 02:00:00")
    dst_end = pd.Timestamp("2020-10-25 02:00:00")
    dst_mask = power["date"].between(dst_start, dst_end, inclusive="left")
    shifted_rows = int(dst_mask.sum())
    power.loc[dst_mask, "date"] = power.loc[dst_mask, "date"] + pd.Timedelta(hours=1)

    aligned = energy_subset[[
        "date", "Discharge(Wh)", "Charge(Wh)", "Production(Wh)",
        "Consumption(Wh)", "State of Charge(%)"
    ]].merge(power, on="date", how="left", suffixes=("_energy", "_power"))
    measurement_columns = [f"{column}_power" if column == "State of Charge(%)" else column for column in POWER_COLUMNS]
    valid_rows = aligned[measurement_columns].notna().all(axis=1)
    valid = aligned.loc[valid_rows]
    comparison = {
        "Discharge": ("Discharge(Wh)", "Discharge(W)"),
        "Charge": ("Charge(Wh)", "Charge(W)"),
        "PV production": ("Production(Wh)", "Production(W)"),
        "Household consumption": ("Consumption(Wh)", "Consumption(W)"),
    }
    variable_results = {}
    for label, (energy_col, power_col) in comparison.items():
        energy_as_w = valid[energy_col].to_numpy(dtype=float) * 60.0
        measured_w = valid[power_col].to_numpy(dtype=float)
        difference = np.abs(energy_as_w - measured_w)
        variable_results[label] = {
            "matched_rows": int(len(difference)),
            "within_1_w_percent": float(np.mean(difference <= 1.0) * 100),
            "mean_absolute_difference_w": float(np.mean(difference)),
            "maximum_absolute_difference_w": float(np.max(difference)),
        }
    soc_matches = int((valid["State of Charge(%)_energy"].to_numpy() ==
                       valid["State of Charge(%)_power"].to_numpy()).sum())
    high_discharge = energy_subset.loc[
        energy_subset["Discharge(Wh)"] * 0.06 > 3.3,
        ["date", "Discharge(Wh)"],
    ].copy()
    high_discharge = high_discharge.merge(
        power[["date", "Discharge(W)"]], on="date", how="left"
    )
    high_discharge["energy_derived_discharge_kw"] = high_discharge["Discharge(Wh)"] * 0.06
    high_discharge_records = []
    for _, row in high_discharge.iterrows():
        high_discharge_records.append({
            "timestamp": str(row["date"]),
            "energy_record_wh": float(row["Discharge(Wh)"]),
            "energy_derived_power_kw": float(row["energy_derived_discharge_kw"]),
            "aligned_power_file_w": None if pd.isna(row["Discharge(W)"]) else float(row["Discharge(W)"]),
        })
    return {
        "available": True,
        "method": "Power-file timestamps shifted +1 hour during 2020-03-29 02:00 to 2020-10-25 02:00 for empirical DST alignment.",
        "power_rows_in_selected_period": int(len(aligned)),
        "matched_complete_power_rows": int(valid_rows.sum()),
        "power_rows_with_missing_measurements": int((~valid_rows).sum()),
        "dst_adjusted_power_rows_in_full_file": shifted_rows,
        "soc_exact_match_percent": float(soc_matches / len(valid) * 100) if len(valid) else None,
        "battery_nominal_power_rating_kw_from_dataset_paper": 3.3,
        "energy_derived_discharge_above_nominal_count": len(high_discharge_records),
        "energy_derived_discharge_above_nominal_records": high_discharge_records,
        "variables": variable_results,
        "note": "The H4_Wh file remains the primary source because it includes direct grid import and export energy. H4_W is used only for aligned cross-validation.",
    }


def peak_shaving_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    """Compare measured grid-import peak with a stated battery-free estimate."""
    baseline_idx = frame["estimated_no_battery_grid_kw"].idxmax()
    observed_idx = frame["grid_import_kw"].idxmax()
    baseline_peak = float(frame.loc[baseline_idx, "estimated_no_battery_grid_kw"])
    observed_peak = float(frame.loc[observed_idx, "grid_import_kw"])
    difference = baseline_peak - observed_peak
    coincident = frame.loc[baseline_idx]
    percentile_comparison = []
    for percentile in (0.95, 0.99, 0.999):
        baseline_value = float(frame["estimated_no_battery_grid_kw"].quantile(percentile))
        observed_value = float(frame["grid_import_kw"].quantile(percentile))
        delta = baseline_value - observed_value
        percentile_comparison.append({
            "percentile": percentile * 100,
            "baseline_kw": baseline_value,
            "observed_grid_import_kw": observed_value,
            "difference_kw": delta,
            "difference_percent": float(delta / baseline_value * 100) if baseline_value > 0 else None,
        })
    return {
        "baseline_peak_kw": baseline_peak,
        "percentile_comparison": percentile_comparison,
        "baseline_peak_timestamp": str(frame.loc[baseline_idx, "date"]),
        "observed_grid_import_peak_kw": observed_peak,
        "observed_grid_import_peak_timestamp": str(frame.loc[observed_idx, "date"]),
        "estimated_peak_difference_kw": float(difference),
        "estimated_peak_difference_percent": float(difference / baseline_peak * 100) if baseline_peak > 0 else None,
        "same_timestamp": bool(baseline_idx == observed_idx),
        "at_baseline_peak": {
            "load_kw": float(coincident["load_kw"]),
            "pv_generation_kw": float(coincident["pv_generation_kw"]),
            "grid_import_kw": float(coincident["grid_import_kw"]),
            "battery_discharge_kw": float(coincident["discharge_kw"]),
            "battery_charge_kw": float(coincident["charge_kw"]),
            "state_of_charge_percent": float(coincident["State of Charge(%)"]),
            "operating_mode": str(coincident["operating_mode"]),
        },
        "baseline_definition": "max(load power - PV power, 0), assuming household load and PV output are unchanged and no battery is present.",
        "caution": "This is a derived counterfactual estimate, not a directly measured no-battery experiment or a causal estimate of battery impact.",
    }


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if pd.isna(obj):
        return None
    return obj


def run_pipeline(data_path: str | Path, power_path: str | Path,
                 output_dir: str | Path) -> dict[str, Any]:
    """Run the full reproducible pipeline and export tables and visualizations."""
    from .visualizations import create_static_graphs, create_animations

    pipeline_started = time.perf_counter()
    output_dir = Path(output_dir)
    tables_dir = output_dir / "tables"
    static_dir = output_dir / "static"
    animations_dir = output_dir / "animations"
    for directory in (tables_dir, static_dir, animations_dir):
        directory.mkdir(parents=True, exist_ok=True)

    full = load_dataset(data_path)
    full_rows = len(full)
    full_missing_cells = int(full[NUMERIC_COLUMNS].isna().sum().sum())
    full_duplicate_timestamps = int(full["date"].duplicated().sum())
    full_start = pd.Timestamp("2020-01-01 00:00:00")
    full_end = pd.Timestamp("2020-12-31 23:59:00")
    expected_year_minutes = len(pd.date_range(full_start, full_end, freq="min"))
    full_missing_calendar_minutes = max(0, expected_year_minutes - full_rows)
    internal_gaps = full["date"].sort_values().diff().dropna().dt.total_seconds().div(60)
    full_internal_gaps = int((internal_gaps != 1).sum())

    filtered = filter_period(full)
    cleaned, clean_summary = clean_data(filtered)
    analyzed = derive_engineering_metrics(cleaned)

    # The selected period is expected to be complete; fail loudly if it is not.
    expected_filter_minutes = len(pd.date_range(START, END, freq="min"))
    if len(analyzed) != expected_filter_minutes:
        raise DataValidationError(
            f"Expected {expected_filter_minutes:,} filtered rows, found {len(analyzed):,}."
        )

    descriptive = descriptive_statistics(analyzed)
    outliers = iqr_outlier_assessment(analyzed)
    groups = compare_operating_modes(analyzed)
    correlations = correlation_table(analyzed)
    peaks = peak_shaving_metrics(analyzed)
    validation = validate_power_file(power_path, analyzed)
    daily_peaks = analyzed.set_index("date").resample("D").agg(
        load_peak_kw=("load_kw", "max"),
        estimated_no_battery_peak_kw=("estimated_no_battery_grid_kw", "max"),
        measured_grid_import_peak_kw=("grid_import_kw", "max"),
        battery_discharge_peak_kw=("discharge_kw", "max"),
    ).reset_index()

    # Three distinct static graphs and two independent, playable data animations.
    create_static_graphs(analyzed, static_dir)
    create_animations(analyzed, animations_dir)

    # Export the cleaned and derived observations.
    export_columns = [
        "date", "operating_mode", "load_kw", "pv_generation_kw",
        "grid_import_kw", "grid_export_kw", "charge_kw", "discharge_kw",
        "battery_power_kw", "State of Charge(%)",
        "estimated_no_battery_grid_kw", "energy_balance_residual_wh",
        "energy_balance_flag",
    ]
    analyzed[export_columns].to_csv(tables_dir / "cleaned_subset.csv", index=False)
    descriptive.to_csv(tables_dir / "descriptive_statistics.csv", index=False)
    outliers.to_csv(tables_dir / "outlier_assessment.csv", index=False)
    groups.to_csv(tables_dir / "group_comparison.csv", index=False)
    correlations.to_csv(tables_dir / "correlations.csv", index=False)
    daily_peaks.to_csv(tables_dir / "daily_peak_comparison.csv", index=False)

    balance_flags = int(analyzed["energy_balance_flag"].sum())
    energy_balance = {
        "equation": "From grid + PV production + battery discharge = consumption + battery charge + grid feed-in",
        "tolerance_wh": 0.02,
        "flagged_rows": balance_flags,
        "maximum_absolute_residual_wh": float(analyzed["energy_balance_residual_wh"].abs().max()),
        "mean_absolute_residual_wh": float(analyzed["energy_balance_residual_wh"].abs().mean()),
        "action": "Retained and flagged; small discrepancies may reflect rounding or source-record differences.",
    }
    cleaning = {
        "source_file": Path(data_path).name,
        "full_year_rows_loaded": full_rows,
        "full_year_expected_minute_slots": expected_year_minutes,
        "full_year_calendar_slots_not_present": full_missing_calendar_minutes,
        "full_year_internal_timestamp_gaps": full_internal_gaps,
        "full_year_missing_numeric_cells": full_missing_cells,
        "full_year_duplicate_timestamps": full_duplicate_timestamps,
        "filter": {
            "household": HOUSEHOLD,
            "start_inclusive": str(START),
            "end_inclusive": str(END),
            "expected_minutes": expected_filter_minutes,
        },
        **clean_summary,
        "final_filtered_rows": len(analyzed),
        "energy_balance_check": energy_balance,
    }

    # A small list of observations is provided to the protected dataset explorer.
    preview = analyzed[export_columns].head(12).copy()
    preview["date"] = preview["date"].astype(str)
    summary = {
        "project_title": "Battery Discharge and Residential Peak Demand: A Telemetry Analysis of Household H4",
        "topic_id": "GRD-04",
        "household": HOUSEHOLD,
        "period": {"start": str(START), "end": str(END), "duration_days": 7},
        "observation_count": int(len(analyzed)),
        "sampling_interval": "1 minute",
        "processing_scope": "Full-year CSV load, selected-period filtering and cleaning, calculations, cross-file validation, graph and animation generation, and CSV/JSON exports; excludes Flask startup and browser rendering.",
        "descriptive_statistics": descriptive.to_dict(orient="records"),
        "outlier_assessment": outliers.to_dict(orient="records"),
        "group_comparison": groups.to_dict(orient="records"),
        "correlations": correlations.to_dict(orient="records"),
        "daily_peak_comparison": daily_peaks.assign(date=daily_peaks["date"].astype(str)).to_dict(orient="records"),
        "peak_shaving": peaks,
        "power_file_validation": validation,
        "cleaning_summary": cleaning,
        "preview": preview.to_dict(orient="records"),
        "interpretation": {
            "load_distribution": "The mean exceeds the median and positive skewness indicates a right-tailed demand distribution with a small number of high-load intervals.",
            "operating_modes": "Mean household load is higher during discharging than charging in this selected sample; the comparison is descriptive and does not establish causation.",
            "correlation": "Pearson correlation describes linear association only; it does not show that household load independently causes battery discharge.",
            "peak": peaks["caution"],
        },
    }
    summary["processing_time_seconds"] = float(time.perf_counter() - pipeline_started)
    summary = _json_safe(summary)
    cleaning = _json_safe(cleaning)
    validation = _json_safe(validation)
    (tables_dir / "analysis_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (tables_dir / "cleaning_summary.json").write_text(json.dumps(cleaning, indent=2), encoding="utf-8")
    (tables_dir / "power_validation.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")
    return summary
