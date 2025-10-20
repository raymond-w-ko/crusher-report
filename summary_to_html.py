"""Convert `summary-report.json` into an HTML report.

This script reads the summary JSON produced by the earnings pipeline and
renders a standalone HTML page with a summary section and a detailed table
for each underlying symbol.

Usage:
    python summary_to_html.py            # reads summary-report.json, prints HTML
    python summary_to_html.py data.json  # reads the provided JSON file
    python summary_to_html.py data.json -o report.html

Only the Python standard library is required.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Iterable, List, Sequence


@dataclass
class Batch:
    date: str
    dollar_delta: float


@dataclass
class Play:
    dates: Sequence[str]
    profit: float | None = None
    pcr: float | None = None


@dataclass
class UnderlyingSummary:
    underlying: str
    first_seen_datetime: str
    last_seen_datetime: str
    open_tx_batches: List[Batch]
    close_tx_batches: List[Batch]
    plays: List[Play]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert an earnings summary JSON file into an HTML report.",
    )
    parser.add_argument(
        "summary_path",
        nargs="?",
        default="summary-report.json",
        help="Path to the JSON file to load (default: summary-report.json).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Write the generated HTML to this file instead of stdout.",
    )
    parser.add_argument(
        "--title",
        default="Earnings Summary Report",
        help="Title for the HTML page (default: Earnings Summary Report).",
    )
    return parser.parse_args()


def load_summary(path: Path) -> List[UnderlyingSummary]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"Summary file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Failed to parse JSON file {path}: {exc}") from exc

    if not isinstance(data, list):
        raise SystemExit("The summary JSON must be a list of items.")

    summaries: List[UnderlyingSummary] = []
    for idx, entry in enumerate(data, start=1):
        if not isinstance(entry, dict):
            raise SystemExit(f"Entry #{idx} is not an object: {entry!r}")

        def map_batches(raw: Iterable[dict]) -> List[Batch]:
            batches: List[Batch] = []
            for batch in raw:
                if not isinstance(batch, dict):
                    continue
                date = str(batch.get("date", ""))
                dollar_delta = float(batch.get("dollar_delta", 0.0) or 0.0)
                batches.append(Batch(date=date, dollar_delta=dollar_delta))
            return batches

        def map_plays(raw: Iterable[dict]) -> List[Play]:
            plays: List[Play] = []
            for play in raw:
                if not isinstance(play, dict):
                    continue
                dates = play.get("dates") or []
                if isinstance(dates, str):
                    dates = [dates]
                elif not isinstance(dates, Sequence):
                    dates = list(dates) if dates is not None else []
                plays.append(
                    Play(
                        dates=[str(d) for d in dates],
                        profit=_safe_float(play.get("profit")),
                        pcr=_safe_float(play.get("pcr")),
                    )
                )
            return plays

        summaries.append(
            UnderlyingSummary(
                underlying=str(entry.get("underlying", "")),
                first_seen_datetime=str(entry.get("first_seen_datetime", "")),
                last_seen_datetime=str(entry.get("last_seen_datetime", "")),
                open_tx_batches=map_batches(entry.get("open_tx_batches", [])),
                close_tx_batches=map_batches(entry.get("close_tx_batches", [])),
                plays=map_plays(entry.get("plays", [])),
            )
        )
    return summaries


def _safe_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_currency(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:,.2f}"


def format_number(value: float | None, *, precision: int = 3) -> str:
    if value is None:
        return "—"
    return f"{value:.{precision}f}"


def render_batches(label: str, batches: Sequence[Batch]) -> str:
    if not batches:
        return "—"
    items = [
        f"<li><strong>{escape(batch.date)}</strong>: {format_currency(batch.dollar_delta)}</li>"
        for batch in batches
    ]
    total = sum(batch.dollar_delta for batch in batches)
    return (
        f'<div class="batch-group"><div class="batch-total">Total {label}: '
        f"{format_currency(total)}</div><ul>{''.join(items)}</ul></div>"
    )


def render_plays(plays: Sequence[Play]) -> str:
    if not plays:
        return "—"
    items = []
    profits = []
    for play in plays:
        dates = ", ".join(escape(d) for d in play.dates) or "n/a"
        profit = format_currency(play.profit)
        pcr = format_number(play.pcr)
        if play.profit is not None:
            profits.append(play.profit)
        items.append(
            "<li>"
            f"<div><strong>Dates:</strong> {dates}</div>"
            f"<div><strong>Profit:</strong> {profit}</div>"
            f"<div><strong>PCR:</strong> {pcr}</div>"
            "</li>"
        )
    total_profit = format_currency(sum(profits)) if profits else "—"
    return (
        '<div class="plays-group">'
        f'<div class="plays-total">Total plays profit: {total_profit}</div>'
        f'<ul class="plays">{"".join(items)}</ul>'
        "</div>"
    )


def compute_totals(summaries: Sequence[UnderlyingSummary]) -> dict[str, float]:
    total_open = sum(
        batch.dollar_delta for s in summaries for batch in s.open_tx_batches
    )
    total_close = sum(
        batch.dollar_delta for s in summaries for batch in s.close_tx_batches
    )
    total_profit = sum((play.profit or 0.0) for s in summaries for play in s.plays)
    return {
        "records": len(summaries),
        "open": total_open,
        "close": total_close,
        "profit": total_profit,
    }


def generate_html(summaries: Sequence[UnderlyingSummary], *, title: str) -> str:
    totals = compute_totals(summaries)
    columns = [
        "Underlying",
        "Open Transactions",
        "Close Transactions",
        "Plays",
    ]

    totals_values = [
        (
            '<span class="totals-label">Totals</span>'
            f'<div class="totals-count">{totals["records"]} underlyings</div>'
        ),
        f'<div class="totals-metric">{format_currency(totals["open"])}</div>',
        f'<div class="totals-metric">{format_currency(totals["close"])}</div>',
        (
            '<div class="totals-metric">'
            f"{format_currency(totals['profit'])} total profit"
            "</div>"
        ),
    ]

    rows = [
        '<tr class="totals-row">'
        + "".join(
            f'<td data-label="{label}">{value}</td>'
            for label, value in zip(columns, totals_values)
        )
        + "</tr>"
    ]

    for summary in summaries:
        values = [
            escape(summary.underlying) or "—",
            render_batches("open", summary.open_tx_batches),
            render_batches("close", summary.close_tx_batches),
            render_plays(summary.plays),
        ]
        row_html = (
            "<tr>"
            + "".join(
                f'<td data-label="{label}">{value}</td>'
                for label, value in zip(columns, values)
            )
            + "</tr>"
        )
        rows.append(row_html)

    profit_value = totals["profit"]
    profit_class = (
        "profit-positive"
        if profit_value > 0
        else "profit-negative"
        if profit_value < 0
        else "profit-neutral"
    )

    summary_html = (
        '<section class="summary">'
        f"<div><strong>Underlyings:</strong> {totals['records']}</div>"
        f"<div><strong>Total Open $:</strong> {format_currency(totals['open'])}</div>"
        f"<div><strong>Total Close $:</strong> {format_currency(totals['close'])}</div>"
        f'<div class="summary-total-profit {profit_class}"><strong>Total Profit:</strong> {format_currency(profit_value)}</div>'
        "</section>"
    )

    table_html = (
        '<div class="table-wrapper">'
        "<table>"
        "<thead><tr>"
        + "".join(f"<th>{label}</th>" for label in columns)
        + "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
        "</div>"
    )

    return (
        "<!DOCTYPE html>"
        '<html lang="en">'
        "<head>"
        f'<meta charset="utf-8" />'
        f"<title>{escape(title)}</title>"
        "<style>"
        "body{font-family:Arial,Helvetica,sans-serif;margin:2rem;background:#f7f7f7;color:#202124;}"
        "h1{margin-bottom:1rem;}"
        ".summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));"
        "gap:0.75rem;margin-bottom:1.5rem;padding:1rem;background:#fff;border:1px solid #dadce0;"
        "border-radius:8px;box-shadow:0 1px 2px rgba(0,0,0,0.07);}"
        ".summary div{font-size:0.95rem;}"
        ".table-wrapper{max-width:960px;margin:0 auto;}"
        "table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dadce0;"
        "box-shadow:0 1px 2px rgba(0,0,0,0.05);}"
        "thead th{background:#e8eaed;padding:0.75rem;text-align:left;font-weight:600;border-bottom:1px solid #dadce0;}"
        "tbody td{padding:0.75rem;border-top:1px solid #dadce0;vertical-align:top;}"
        "tbody tr:nth-child(even){background:#f8f9fa;}"
        ".totals-row{background:#263238;color:#f1f3f4;}"
        ".totals-row td{font-weight:600;border-top:none;}"
        ".totals-label{display:block;font-size:1rem;margin-bottom:0.25rem;}"
        ".totals-count{font-size:0.85rem;opacity:0.8;}"
        ".totals-metric{font-size:1rem;}"
        "ul{margin:0.5rem 0 0.5rem 1.25rem;padding:0;}"
        "tbody td[data-label='Plays']{padding:0;}"
        ".plays-group{padding:0.5rem;background:#f8fbff;border:1px solid #c6dafc;border-radius:6px;}"
        ".plays-total{font-weight:600;margin-bottom:0.5rem;}"
        ".plays li{margin-bottom:0.5rem;}"
        ".batch-group ul{margin-top:0.25rem;}"
        ".batch-total{font-weight:600;margin-bottom:0.25rem;}"
        ".summary-total-profit{font-size:2.25rem;font-weight:800;line-height:1.2;}"
        ".summary-total-profit strong{display:inline-block;margin-right:0.5rem;font-size:0.55em;text-transform:uppercase;letter-spacing:0.08em;}"
        ".summary-total-profit.profit-positive{color:#0b8f38;}"
        ".summary-total-profit.profit-negative{color:#c62828;}"
        ".summary-total-profit.profit-neutral{color:#202124;}"
        "@media (max-width:780px){table,thead,tbody,tr,th,td{display:block;}"
        "thead{display:none;}"
        "tbody td{padding:0.5rem 0;border:none;border-bottom:1px solid #dadce0;}"
        "tbody tr{margin-bottom:1rem;padding:0.75rem;border:1px solid #dadce0;border-radius:6px;background:#fff;}"
        "tbody td::before{content:attr(data-label) ': ';font-weight:600;display:block;margin-bottom:0.25rem;}"
        ".summary-total-profit{font-size:1.6rem;}"
        "}"
        "</style>"
        "</head>"
        "<body>"
        f"<h1>{escape(title)}</h1>"
        f"{summary_html}"
        f"{table_html}"
        "</body>"
        "</html>"
    )


def main() -> None:
    args = parse_args()
    summary_path = Path(args.summary_path)
    summaries = load_summary(summary_path)
    html = generate_html(summaries, title=args.title)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
    else:
        print(html)


if __name__ == "__main__":
    main()
