"""Static and animated visualizations generated from the same cleaned subset."""
from pathlib import Path
from datetime import timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go


PALETTE = {
    "load": "#203A5F",
    "grid": "#0F9D8A",
    "baseline": "#E58A2B",
    "charge": "#5576B8",
    "discharge": "#C85A54",
    "idle": "#8795A1",
}


def create_static_graphs(frame: pd.DataFrame, output_dir: str | Path) -> None:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 12,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    # Figure 1: measured demand and grid import against a derived no-battery baseline.
    fig, ax = plt.subplots(figsize=(10.5, 4.4), constrained_layout=True)
    ax.plot(frame["date"], frame["load_kw"], color=PALETTE["load"], lw=1.05, label="Household load")
    ax.plot(frame["date"], frame["grid_import_kw"], color=PALETTE["grid"], lw=1.0, label="Measured grid import")
    ax.plot(frame["date"], frame["estimated_no_battery_grid_kw"], color=PALETTE["baseline"], lw=1.0, alpha=.9, label="Estimated no-battery grid import")
    ax.set_title("H4 Residential Demand and Grid Import — 20–26 April 2020")
    ax.set_ylabel("Average power (kW)")
    ax.set_xlabel("Timestamp")
    ax.set_xlim(frame["date"].min(), frame["date"].max())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M", tz=timezone.utc))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12], tz=timezone.utc))
    ax.grid(True, alpha=.22)
    ax.legend(ncol=3, loc="upper left")
    fig.savefig(output_dir / "demand_profile.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: group comparison using two side-by-side boxplot panels.
    modes = ["Charging", "Discharging", "Idle"]
    mode_colors = [PALETTE["charge"], PALETTE["discharge"], PALETTE["idle"]]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.3), constrained_layout=True)
    for ax, variable, title in [
        (axes[0], "load_kw", "Household load by operating mode"),
        (axes[1], "grid_import_kw", "Grid import by operating mode"),
    ]:
        values = [frame.loc[frame["operating_mode"] == mode, variable].to_numpy() for mode in modes]
        boxplot_kwargs = dict(
            patch_artist=True, showfliers=False,
            medianprops={"color": "#17212B", "linewidth": 1.5},
            whiskerprops={"linewidth": 1.0}, capprops={"linewidth": 1.0},
        )
        try:
            bp = ax.boxplot(values, tick_labels=modes, **boxplot_kwargs)
        except TypeError:  # Matplotlib before 3.9
            bp = ax.boxplot(values, labels=modes, **boxplot_kwargs)
        for patch, color in zip(bp["boxes"], mode_colors):
            patch.set_facecolor(color)
            patch.set_alpha(.55)
        ax.set_title(title)
        ax.set_ylabel("Average power (kW)")
        ax.grid(axis="y", alpha=.22)
    fig.suptitle("Demand Conditions During Charging, Discharging, and Idle Modes", fontsize=12)
    fig.savefig(output_dir / "operating_mode_boxplot.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Figure 3: scatter association between household load and battery discharge.
    fig, ax = plt.subplots(figsize=(8.5, 5.0), constrained_layout=True)
    mode_style = {
        "Charging": (PALETTE["charge"], "Charging"),
        "Discharging": (PALETTE["discharge"], "Discharging"),
        "Idle": (PALETTE["idle"], "Idle"),
    }
    for mode, (color, label) in mode_style.items():
        subset = frame.loc[frame["operating_mode"] == mode]
        ax.scatter(subset["load_kw"], subset["discharge_kw"], s=12, alpha=.32,
                   color=color, label=label, edgecolors="none")
    ax.set_title("Household Load versus Battery Discharge Power")
    ax.set_xlabel("Household load (kW)")
    ax.set_ylabel("Battery discharge power (kW)")
    ax.grid(True, alpha=.22)
    ax.legend(loc="upper left")
    fig.savefig(output_dir / "load_vs_discharge_scatter.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Animation preview images are still frames for the research paper, not substitutes
    # for the two playable HTML animations served by Flask.
    _create_animation_previews(frame, output_dir)


def _create_animation_previews(frame: pd.DataFrame, output_dir: Path) -> None:
    hourly = frame.set_index("date").resample("h").mean(numeric_only=True)
    fig, ax = plt.subplots(figsize=(8.5, 3.5), constrained_layout=True)
    ax.plot(hourly.index, hourly["load_kw"], color=PALETTE["load"], lw=1.4, label="Load")
    ax.plot(hourly.index, hourly["grid_import_kw"], color=PALETTE["grid"], lw=1.2, label="Grid import")
    ax.plot(hourly.index, hourly["estimated_no_battery_grid_kw"], color=PALETTE["baseline"], lw=1.2, label="No-battery estimate")
    ax.set_title("Animation 1 — Final Hourly Progression Frame")
    ax.set_ylabel("Average power (kW)")
    ax.set_xlabel("Date and time")
    ax.grid(True, alpha=.2)
    ax.legend(ncol=3)
    fig.savefig(output_dir / "animation_hourly_preview.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    daily = frame.copy()
    daily["day"] = daily["date"].dt.strftime("%Y-%m-%d")
    daily["hour"] = daily["date"].dt.hour
    daily_hourly = daily.groupby(["day", "hour"], as_index=False).agg(
        load_kw=("load_kw", "mean"), grid_import_kw=("grid_import_kw", "mean"),
        battery_power_kw=("battery_power_kw", "mean"))
    day = "2020-04-25"
    one_day = daily_hourly[daily_hourly["day"] == day]
    fig, ax = plt.subplots(figsize=(8.5, 3.5), constrained_layout=True)
    ax.plot(one_day["hour"], one_day["load_kw"], color=PALETTE["load"], label="Load")
    ax.plot(one_day["hour"], one_day["grid_import_kw"], color=PALETTE["grid"], label="Grid import")
    ax.plot(one_day["hour"], one_day["battery_power_kw"], color=PALETTE["discharge"], label="Battery net power")
    ax.axhline(0, color="#333333", lw=.7)
    ax.set_title("Animation 2 — Daily Operation Frame (25 April 2020)")
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Average power (kW)")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, alpha=.2)
    ax.legend(ncol=3)
    fig.savefig(output_dir / "animation_daily_preview.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def _add_play_controls(fig: go.Figure, frame_names: list[str], frame_duration: int = 100) -> None:
    fig.update_layout(
        updatemenus=[{
            "type": "buttons", "direction": "left", "x": 0.02, "y": 1.16,
            "showactive": False,
            "buttons": [
                {"label": "Play", "method": "animate",
                 "args": [None, {"frame": {"duration": frame_duration, "redraw": True},
                          "fromcurrent": True, "transition": {"duration": 0}}]},
                {"label": "Pause", "method": "animate",
                 "args": [[None], {"mode": "immediate", "frame": {"duration": 0, "redraw": False},
                          "transition": {"duration": 0}}]},
            ],
        }],
        sliders=[{
            "active": 0, "x": 0.12, "y": 1.12, "len": 0.84,
            "currentvalue": {"prefix": "Frame: ", "visible": True},
            "steps": [{"label": name, "method": "animate",
                       "args": [[name], {"mode": "immediate",
                                "frame": {"duration": 0, "redraw": True},
                                "transition": {"duration": 0}}]}
                      for name in frame_names],
        }],
        margin={"l": 70, "r": 25, "t": 95, "b": 65},
        legend={"orientation": "h", "y": -0.22},
        hovermode="x unified",
        template="plotly_white",
        height=560,
    )


def create_animations(frame: pd.DataFrame, output_dir: str | Path) -> None:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Animation 1: chronological hourly progression across the seven-day subset.
    hourly = frame.set_index("date").resample("h").mean(numeric_only=True).reset_index()
    names = [row.strftime("%m-%d %H:%M") for row in hourly["date"]]
    base_traces = [
        go.Scatter(x=[], y=[], mode="lines", name="Household load", line={"color": PALETTE["load"], "width": 2}),
        go.Scatter(x=[], y=[], mode="lines", name="Measured grid import", line={"color": PALETTE["grid"], "width": 2}),
        go.Scatter(x=[], y=[], mode="lines", name="Estimated no-battery grid import", line={"color": PALETTE["baseline"], "width": 2}),
    ]
    frames = []
    for i, name in enumerate(names):
        upto = i + 1
        frames.append(go.Frame(
            name=name,
            data=[
                go.Scatter(x=hourly["date"].iloc[:upto], y=hourly["load_kw"].iloc[:upto]),
                go.Scatter(x=hourly["date"].iloc[:upto], y=hourly["grid_import_kw"].iloc[:upto]),
                go.Scatter(x=hourly["date"].iloc[:upto], y=hourly["estimated_no_battery_grid_kw"].iloc[:upto]),
            ],
        ))
    fig1 = go.Figure(data=base_traces, frames=frames)
    fig1.update_layout(
        title="Animation 1 — Chronological Demand Progression (Hourly Means)",
        xaxis_title="Timestamp", yaxis_title="Average power (kW)",
        yaxis={"range": [0, float(max(hourly["load_kw"].max(), hourly["estimated_no_battery_grid_kw"].max()) * 1.08)]},
    )
    _add_play_controls(fig1, names, frame_duration=90)
    fig1.write_html(output_dir / "hourly_demand_progression.html",
                    full_html=True, include_plotlyjs=True, auto_play=False,
                    config={"responsive": True, "displaylogo": False})

    # Animation 2: daily 24-hour profiles; each frame represents one calendar day.
    daily = frame.copy()
    daily["day"] = daily["date"].dt.strftime("%Y-%m-%d")
    daily["hour"] = daily["date"].dt.hour
    daily_hourly = daily.groupby(["day", "hour"], as_index=False).agg(
        load_kw=("load_kw", "mean"),
        grid_import_kw=("grid_import_kw", "mean"),
        battery_power_kw=("battery_power_kw", "mean"),
    )
    days = sorted(daily_hourly["day"].unique().tolist())
    traces = [
        go.Scatter(x=list(range(24)), y=[None] * 24, mode="lines+markers", name="Household load", line={"color": PALETTE["load"], "width": 2}),
        go.Scatter(x=list(range(24)), y=[None] * 24, mode="lines+markers", name="Grid import", line={"color": PALETTE["grid"], "width": 2}),
        go.Scatter(x=list(range(24)), y=[None] * 24, mode="lines+markers", name="Battery net power (+ discharge / − charge)", line={"color": PALETTE["discharge"], "width": 2}),
    ]
    frames2 = []
    for day in days:
        subset = daily_hourly[daily_hourly["day"] == day].sort_values("hour")
        frames2.append(go.Frame(
            name=day,
            data=[
                go.Scatter(x=subset["hour"], y=subset["load_kw"]),
                go.Scatter(x=subset["hour"], y=subset["grid_import_kw"]),
                go.Scatter(x=subset["hour"], y=subset["battery_power_kw"]),
            ],
            layout={"title": f"Animation 2 — Daily Battery Operation: {day}"},
        ))
    fig2 = go.Figure(data=traces, frames=frames2)
    y_min = float(min(daily_hourly["battery_power_kw"].min(), 0))
    y_max = float(max(daily_hourly["load_kw"].max(), daily_hourly["grid_import_kw"].max()) * 1.08)
    fig2.update_layout(
        title=f"Animation 2 — Daily Battery Operation: {days[0]}",
        xaxis_title="Hour of day", yaxis_title="Average power (kW)",
        xaxis={"range": [0, 23], "dtick": 2}, yaxis={"range": [y_min * 1.08, y_max]},
    )
    _add_play_controls(fig2, days, frame_duration=700)
    fig2.write_html(output_dir / "daily_battery_operation.html",
                    full_html=True, include_plotlyjs=True, auto_play=False,
                    config={"responsive": True, "displaylogo": False})
