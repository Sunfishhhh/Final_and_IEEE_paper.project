import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.pipeline import (
    DataValidationError,
    clean_data,
    correlation_table,
    derive_engineering_metrics,
    descriptive_statistics,
    filter_period,
    iqr_outlier_assessment,
    load_dataset,
    run_pipeline,
)

ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def test_selected_subset_and_peak_metrics(self):
        with tempfile.TemporaryDirectory() as temp:
            summary = run_pipeline(
                ROOT / "data" / "H4_Wh.csv",
                ROOT / "data" / "H4_W.csv",
                Path(temp),
            )
            self.assertEqual(summary["observation_count"], 10080)
            self.assertEqual(summary["peak_shaving"]["baseline_peak_timestamp"], "2020-04-25 09:32:00")
            self.assertAlmostEqual(summary["peak_shaving"]["estimated_peak_difference_kw"], 3.1998, places=3)
            self.assertAlmostEqual(summary["peak_shaving"]["estimated_peak_difference_percent"], 30.1248, places=2)
            counts = {row["operating_mode"]: row["count"] for row in summary["group_comparison"]}
            self.assertEqual(counts, {"Charging": 4358, "Discharging": 3138, "Idle": 2584})
            self.assertEqual(summary["cleaning_summary"]["rows_after_cleaning"], 10080)
            self.assertEqual(summary["cleaning_summary"]["energy_balance_check"]["flagged_rows"], 5)
            self.assertTrue(summary["power_file_validation"]["available"])
            self.assertEqual(summary["power_file_validation"]["matched_complete_power_rows"], 10069)
            self.assertGreater(summary["processing_time_seconds"], 0)

    def test_exports_are_created_and_animations_are_playable(self):
        with tempfile.TemporaryDirectory() as temp:
            run_pipeline(ROOT / "data" / "H4_Wh.csv", ROOT / "data" / "H4_W.csv", Path(temp))
            expected = [
                "tables/analysis_summary.json",
                "tables/cleaned_subset.csv",
                "tables/descriptive_statistics.csv",
                "tables/group_comparison.csv",
                "tables/correlations.csv",
                "tables/outlier_assessment.csv",
                "static/demand_profile.png",
                "static/operating_mode_boxplot.png",
                "static/load_vs_discharge_scatter.png",
                "animations/hourly_demand_progression.html",
                "animations/daily_battery_operation.html",
            ]
            for relative in expected:
                self.assertTrue((Path(temp) / relative).exists(), relative)
            saved = json.loads((Path(temp) / "tables" / "analysis_summary.json").read_text())
            self.assertEqual(saved["topic_id"], "GRD-04")
            for name in ["hourly_demand_progression.html", "daily_battery_operation.html"]:
                html = (Path(temp) / "animations" / name).read_text(encoding="utf-8")
                self.assertIn("Play", html)
                self.assertIn("Pause", html)
                self.assertIn("plotly", html.lower())

    def test_required_columns_are_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.csv"
            pd.DataFrame({"date": ["2020-04-20"], "load": [1]}).to_csv(path, index=False)
            with self.assertRaises(DataValidationError):
                load_dataset(path)

    def test_filter_is_inclusive_and_empty_filter_fails(self):
        full = load_dataset(ROOT / "data" / "H4_Wh.csv")
        selected = filter_period(full)
        self.assertEqual(len(selected), 10080)
        self.assertEqual(str(selected["date"].iloc[0]), "2020-04-20 00:00:00")
        self.assertEqual(str(selected["date"].iloc[-1]), "2020-04-26 23:59:00")
        with self.assertRaises(DataValidationError):
            filter_period(full, pd.Timestamp("2021-01-01"), pd.Timestamp("2021-01-02"))

    def test_sample_variance_and_iqr_flags(self):
        sample = pd.DataFrame({
            "load_kw": [1.0, 2.0, 3.0, 4.0, 100.0],
            "grid_import_kw": [1.0, 2.0, 3.0, 4.0, 100.0],
            "battery_power_kw": [0.0, 0.0, 0.0, 0.0, 10.0],
            "discharge_kw": [0.0, 0.0, 0.0, 0.0, 10.0],
            "State of Charge(%)": [10, 20, 30, 40, 50],
        })
        stats = descriptive_statistics(sample)
        load_row = stats.loc[stats["variable"] == "Household consumption"].iloc[0]
        self.assertAlmostEqual(load_row["sample_variance_ddof1"], np.var(sample["load_kw"], ddof=1))
        flags = iqr_outlier_assessment(sample)
        load_flags = flags.loc[flags["variable"] == "Household consumption"].iloc[0]
        self.assertEqual(load_flags["flagged_total"], 1)
        self.assertEqual(load_flags["action"], "Flagged only; retained for analysis and engineering review.")

    def test_constant_variable_correlation_is_not_reported_as_numeric(self):
        frame = pd.DataFrame({
            "load_kw": [1.0, 2.0, 3.0],
            "discharge_kw": [0.0, 0.0, 0.0],
            "battery_power_kw": [0.0, 0.0, 0.0],
            "grid_import_kw": [1.0, 2.0, 3.0],
            "State of Charge(%)": [50.0, 50.0, 50.0],
        })
        correlations = correlation_table(frame)
        row = correlations.loc[
            (correlations["variable_1"] == "Household consumption")
            & (correlations["variable_2"] == "Battery discharge")
        ].iloc[0]
        self.assertTrue(pd.isna(row["pearson_r"]))


if __name__ == "__main__":
    unittest.main()
