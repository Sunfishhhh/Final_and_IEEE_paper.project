"""Run the GRD-04 analysis pipeline from the project root."""
from pathlib import Path
from analysis.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    summary = run_pipeline(
        ROOT / "data" / "H4_Wh.csv",
        ROOT / "data" / "H4_W.csv",
        ROOT / "outputs",
    )
    print("GridScope analysis completed.")
    print(f"Observations: {summary['observation_count']:,}")
    peak = summary["peak_shaving"]
    print(f"Estimated baseline peak: {peak['baseline_peak_kw']:.3f} kW")
    print(f"Observed grid-import peak: {peak['observed_grid_import_peak_kw']:.3f} kW")
    print(f"Estimated peak difference: {peak['estimated_peak_difference_percent']:.2f}%")
    print(f"Processing time: {summary['processing_time_seconds']:.2f} seconds")
