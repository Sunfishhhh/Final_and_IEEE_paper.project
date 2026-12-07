# GridScope — GRD-04 Peak Shaving Discharge

**Student:** Suatin, John Paolo  
**Student ID:** TUPM-26-1180  
**Course:** Computer Programming 1  
**Institution:** Technological University of the Philippines — Manila

## Project title

**Battery Discharge and Residential Peak Demand: A Telemetry Analysis of Household H4**

GridScope extends the Flask application developed for Laboratory Activity 10. It retains Flask, Jinja2 templates, Flask-WTF validation and CSRF protection, Flask-SQLAlchemy with SQLite, Flask-Login, password hashing, the Activity 10 user/profile/student models, and protected-route patterns. It adds a modular engineering-data pipeline, a protected research dashboard, a dataset explorer, three static graphs, and two playable Plotly data animations.

## Dataset and research filter

- Source: StoreNet comprehensive residential electrical load-profile dataset for Ireland.
- Figshare collection: https://doi.org/10.6084/m9.figshare.c.6829134
- Data descriptor: https://doi.org/10.1038/s41597-024-03454-2
- Primary file: `data/H4_Wh.csv` (Household H4, one-minute energy records in Wh).
- Supplementary file: `data/H4_W.csv` (Household H4, one-minute power records in W; used only for cross-file validation).
- Unique filter: H4, 2020-04-20 00:00 through 2020-04-26 23:59, inclusive.
- Selected subset: 10,080 one-minute observations.
- Main variables: household consumption, PV production, battery charge, battery discharge, grid import, grid feed-in, state of charge, and timestamp.
- The individual Figshare item's license should be checked before redistributing raw data publicly; see `data/README.md`.

## Folder structure

```text
app.py
models.py
forms.py
analysis/
  pipeline.py
  visualizations.py
  __init__.py
templates/
static/css/style.css
static/uploads/
data/
  H4_Wh.csv
  H4_W.csv
outputs/
  static/        # 3 PNG graphs and animation preview frames
  animations/    # 2 self-contained playable Plotly HTML files
  tables/        # cleaned subset, statistics, group comparisons, validation JSON
paper/           # IEEE-style research paper
run_analysis.py
requirements.txt
README.md
```

## Setup on Windows (PowerShell)

Open this project folder in VS Code. Python 3.11 or newer is required by the pinned NumPy 2.3.5 dependency.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If you already have a working Activity 10 virtual environment, you may use its Python executable instead of creating a new one, provided the requirements above are installed.

## Run the data pipeline

From the project root:

```powershell
.\.venv\Scripts\python.exe run_analysis.py
```

This reads the primary CSV, validates required columns, applies the date filter, cleans missing/duplicate records, derives average power in kW, assigns operating modes, computes statistics and comparisons, performs the H4_W cross-check, and regenerates all static graphs, animations, and tables.

The pipeline uses NumPy for mean, median, sample standard deviation, sample variance, and Pearson correlation. Sample standard deviation and variance use `ddof=1`. Pandas is used for CSV processing and adjusted sample skewness. The IQR method uses 1.5 times the interquartile range; flagged observations are retained rather than automatically removed.

## Run the Flask application

```powershell
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000 in a browser. Create an account using Sign Up, sign in, and open the protected research dashboard. No pre-created account or private user database is included. The application creates `instance/gridscope.db` automatically and generates a persistent secret key in `instance/.secret_key` on first launch. Both are excluded from Git.

Use the **Run / refresh analysis** button on the dashboard to regenerate the research outputs from the bundled CSV files. The dataset preview and numerical tables are available under Dataset. The two Plotly animations include Play, Pause, and frame-slider controls inside the protected dashboard.

## Security and reproducibility

- Passwords are stored as Werkzeug password hashes, not plain text.
- Registration validates email, password length, and password confirmation; duplicate accounts are rejected.
- Flask-WTF CSRF protection is enabled for state-changing forms, including sign out and analysis refresh.
- Dashboard, dataset, research-output, profile, and student pages require authentication.
- Research output files are served through an authenticated Flask route, not from the public static folder.
- The secret key and SQLite account database are stored under `instance/` and must not be committed.
- For HTTPS deployment, set `SESSION_COOKIE_SECURE=True` in the deployment configuration.

## Analysis definitions and limitations

For one-minute energy records:

\[
P_{kW}=E_{Wh}\times 0.06
\]

Battery net power is discharge power minus charge power. Positive values indicate discharge; negative values indicate charging. Operating modes are assigned from whether charge or discharge energy is positive in each one-minute interval.

The estimated battery-free grid import is:

\[
P_{grid,baseline}=\max(P_{load}-P_{PV},0)
\]

This counterfactual assumes household load and PV generation remain unchanged with no battery. It is not a directly measured no-battery experiment and does not establish causation. Results describe one household and one seven-day sample only.

The supplementary H4_W timestamps are shifted forward by one hour during the observed 2020 daylight-saving interval for cross-file validation. The primary analysis timestamps remain those in H4_Wh. Three unusually high energy-derived discharge readings are flagged for review; they are retained to preserve traceability.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The analysis tests check the selected row count, mode counts, peak calculation, and cross-file validation. Flask route tests use an isolated temporary SQLite database. Full Flask integration tests should be run in the local environment after installing `requirements.txt`.

## Final deliverables

- `paper/Suatin_TUPM-26-1180_IEEE_Paper.pdf`
- Complete application source and outputs in the project ZIP.
- Public GitHub repository: `EDS_TUPM-26-1180_Suatin` (create after confirming the dataset item's redistribution license).


## Build verification status

- Python source compilation: passed.
- GRD-04 data pipeline tests: 6 passed.
- Flask authentication / route tests: 6 are included in `tests/test_app.py`, but were skipped in the build environment because Flask and its extensions were not installed there. Run the complete suite locally after installing `requirements.txt`.
- The paper is six pages in A4 two-column IEEE-style layout. It is not based on the exact official IEEE Word template; `paper/README.md` contains the official A4 template link and transfer note.
- The paper's dashboard and authentication images are template previews, not screenshots captured from a live Flask session. Replace them with live screenshots after your local browser demonstration if required.
- Check the individual Figshare dataset-item license before placing the raw CSV files in a public GitHub repository. The paper and `data/README.md` distinguish the article's CC BY 4.0 license from the unverified dataset-item license.
