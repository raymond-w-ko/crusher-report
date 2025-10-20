# Earnings Report Generation Guide

This project turns raw trade CSV exports into JSON summaries and a polished HTML report. Follow the steps below to reproduce the full output locally.

## 1. Prerequisites
- Python 3.10+ available on your PATH (the scripts only use the standard library).
- The raw CSV exports placed in the workspace root (`C:\Users\rko\src\earnings`). Files must be named like `U########_YYYYMMDD.csv`.

## 2. Generate JSON Summaries
Run `report.py` to gather all CSV data and build the intermediate artifacts:

```powershell
cd C:\Users\rko\src\earnings
python report.py
```

Outputs (all in the workspace root):
- `all-trades.csv` – filtered rows consolidated into a single CSV.
- `all-trades.json` – structured version of the same trades.
- `earnings-report.json` – detailed per-underlying trades with transaction batches.
- `summary-report.json` – compact summary used by the HTML renderer.

## 3. Render the HTML Summary
Use `summary_to_html.py` to convert `summary-report.json` into a styled report page. The default input is `summary-report.json` when no argument is supplied.

```powershell
python summary_to_html.py summary-report.json -o summary-report.html
```

Optional flags:
- `--title "Custom Title"` – overrides the page heading.
- `-o path\to\file.html` – writes to a specific location (omit to print HTML to stdout).

## 4. Review the Outputs
- Open `summary-report.html` in a browser to inspect totals, batch breakdowns, and per-play profit.
- The JSON files are indented for readability and ready for downstream tooling.

## 5. Common Issues
- **Missing CSV files:** ensure the export files match the `U*_*.csv` pattern and sit in the project root before running `report.py`.
- **Encoding errors:** CSVs must be UTF-8 (the exported files already are; re-save if manually edited).
- **Old results:** rerun both scripts after adding new CSVs so the JSON and HTML reflect the latest data.

That’s it—these two scripts provide the full reporting pipeline end-to-end.

