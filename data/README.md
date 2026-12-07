# Dataset provenance and file roles

Primary dataset: `H4_Wh.csv` — StoreNet household H4, one-minute energy measurements (Wh), 2020.
Supplementary validation file: `H4_W.csv` — StoreNet household H4, one-minute power measurements (W), 2020.

Source collection: Trivedi, R., Bahloul, M., Saif, A., Patra, S., and Khadem, S. (2024), *Comprehensive Dataset on Electrical Load Profiles for Energy Community in Ireland*, Figshare collection, https://doi.org/10.6084/m9.figshare.c.6829134.

Data descriptor: https://doi.org/10.1038/s41597-024-03454-2.

The primary analysis uses only `H4_Wh.csv`, because it contains consumption, PV production, battery charge/discharge, grid import/export, state of charge, and timestamps. `H4_W.csv` is retained for a separate power-versus-energy cross-check after the daylight-saving timestamp alignment described in the methodology. The two files are not merged into the primary analysis.

The associated Scientific Data article is published under a Creative Commons Attribution 4.0 International License. That article license should not be treated as proof that the individual Figshare dataset item has the same license. Confirm the license displayed on the individual Figshare dataset item before publicly redistributing the raw files or publishing them in a public GitHub repository. The uploaded files are included here to make the local class project reproducible; the project paper cites the source dataset.
