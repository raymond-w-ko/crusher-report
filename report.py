import json
import re
from pathlib import Path
from datetime import datetime
from typing import Any


def parse_csv_line(line: str) -> list[str]:
    fields: list[str] = []
    current: list[str] = []
    in_quotes = False
    i = 0
    length = len(line)

    while i < length:
        char = line[i]

        if char == '"':
            if in_quotes and i + 1 < length and line[i + 1] == '"':
                current.append('"')
                i += 1
            else:
                in_quotes = not in_quotes
        elif char == "," and not in_quotes:
            fields.append("".join(current))
            current = []
        else:
            current.append(char)
        i += 1

    fields.append("".join(current))
    return fields


def gather_trade_rows(csv_path: Path) -> list[list[str]]:
    rows: list[list[str]] = []
    with csv_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.rstrip("\n\r")
            if not line:
                continue
            fields = parse_csv_line(line)
            if fields and fields[0] == "Trades":
                rows.append(fields)
    return rows


def write_rows(output_path: Path, rows: list[list[str]]) -> None:
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        for fields in rows:
            handle.write(",".join(_escape_field(field) for field in fields))
            handle.write("\n")


def _escape_field(value: str) -> str:
    needs_quotes = any(ch in value for ch in [",", "\n", "\r", '"'])
    if not needs_quotes:
        return value
    escaped = value.replace('"', '""')
    return f'"{escaped}"'


def rows_to_dicts(
    header_row: list[str] | None, rows: list[list[str]]
) -> list[dict[str, str]]:
    if header_row is None or len(header_row) < 2:
        return []

    keys: list[str] = ["Type"]
    keys.extend(header_row[2:])

    records: list[dict[str, str]] = []
    key_count = len(keys)

    for row in rows:
        if len(row) < 2:
            continue

        values = row[1:]
        if len(values) < key_count:
            values = values + [""] * (key_count - len(values))
        elif len(values) > key_count:
            values = values[:key_count]

        record = {key: value for key, value in zip(keys, values)}
        records.append(record)

    return records


def filter_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    pattern = re.compile(r"(SPXW|XSP|CIFR) ")
    filtered: list[dict[str, str]] = []
    for record in records:
        symbol = record.get("Symbol", "")
        row_type = record.get("Type", "")
        if pattern.search(symbol) is not None:
            continue
        if row_type == "SubTotal" or row_type == "Total":
            continue
        filtered.append(record)
    return filtered


def collate_earnings(records: list[dict[str, str]]) -> list[dict[str, Any]]:
    symbols = {}
    for record in records:
        datetime_str = record["Date/Time"]
        dt = datetime.strptime(datetime_str, "%Y-%m-%d, %H:%M:%S")
        dt_str = dt.isoformat()
        date_str = dt.strftime("%Y-%m-%d")
        symbol = record["Symbol"].split(" ")[0]
        if symbol not in symbols:
            symbols[symbol] = {
                "underlying": symbol,
                "first_seen_datetime": dt_str,
                "txs": [],
            }
        m = symbols[symbol]
        m["last_seen_datetime"] = dt_str

        qty = int(record["Quantity"], 10)
        tx_price = float(record["T. Price"])
        proceeds = float(record["Proceeds"])
        comm_fee = float(record["Comm/Fee"])
        basis = float(record["Basis"])
        sign = -1 if proceeds < 0 else 1 if proceeds > 0 else 0
        dollar_delta = (sign * abs(qty) * tx_price * 100) + comm_fee
        tx = {
            "date_str": date_str,
            "datetime": dt_str,
            "qty": qty,
            "tx_price": tx_price,
            "proceeds": proceeds,
            "comm_fee": comm_fee,
            "basis": basis,
            "dollar_delta": dollar_delta,
        }
        m["txs"].append(tx)
    report = symbols.values()
    for d in report:
        total_profit = sum(tx["dollar_delta"] for tx in d["txs"])
        d["open_tx_batches"] = []
        d["close_tx_batches"] = []
        date_to_tx_batch = {}
        for tx in d["txs"]:
            date_str = tx["date_str"]
            if date_str not in date_to_tx_batch:
                date_to_tx_batch[date_str] = []
            date_to_tx_batch[date_str].append(tx)
        tx_batches = list(date_to_tx_batch.values())
        for i in range(len(tx_batches)):
            if i % 2 == 0:
                d["open_tx_batches"].append(tx_batches[i])
            else:
                d["close_tx_batches"].append(tx_batches[i])
    sorted_report = sorted(report, key=lambda x: x["first_seen_datetime"])
    return sorted_report


def summarize_earnings(earnings_report: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for d in earnings_report:
        del d["txs"]
        d["plays"] = []
        open_tx_batches = d["open_tx_batches"]
        close_tx_batches = d["close_tx_batches"]
        n = max(len(open_tx_batches), len(close_tx_batches))
        for i in range(n):
            open_tx_batch = open_tx_batches[i]
            open_tx_batch_sum = sum(tx["dollar_delta"] for tx in open_tx_batch)
            d["open_tx_batches"][i] = {
                "date": open_tx_batch[0]["date_str"],
                "dollar_delta": open_tx_batch_sum,
            }
            if i >= len(close_tx_batches):
                continue
            close_tx_batch = close_tx_batches[i]
            close_tx_batch_sum = sum(tx["dollar_delta"] for tx in close_tx_batch)
            open_date_str = open_tx_batch[0]["date_str"]
            close_date_str = close_tx_batch[0]["date_str"]
            d["close_tx_batches"][i] = {
                "date": close_date_str,
                "dollar_delta": close_tx_batch_sum,
            }
            profit = open_tx_batch_sum + close_tx_batch_sum
            pcr = (open_tx_batch_sum + close_tx_batch_sum) / open_tx_batch_sum
            d["plays"].append(
                {
                    "dates": [open_date_str, close_date_str],
                    "profit": profit,
                    "pcr": pcr,
                }
            )
        if len(d["open_tx_batches"]) > n:
            d["open_tx_batches"] = d["open_tx_batches"][:n]
        if len(d["close_tx_batches"]) > n:
            d["close_tx_batches"] = d["close_tx_batches"][:n]
    return earnings_report


def main():
    workspace = Path(__file__).resolve().parent
    csv_pattern = re.compile(r"U\d+_\d+\.csv")
    csv_files = sorted(
        path
        for path in workspace.iterdir()
        if path.suffix.lower() == ".csv" and csv_pattern.fullmatch(path.name)
    )

    data_rows: list[list[str]] = []
    header_row: list[str] | None = None
    for csv_file in csv_files:
        for row in gather_trade_rows(csv_file):
            if len(row) > 1 and row[1] == "Header":
                if header_row is None:
                    header_row = row
                continue
            data_rows.append(row)

    rows_for_output: list[list[str]] = []
    if header_row is not None:
        rows_for_output.append(header_row)
    rows_for_output.extend(data_rows)

    output_file = workspace / "all-trades.csv"
    write_rows(output_file, rows_for_output)

    records = filter_records(rows_to_dicts(header_row, data_rows))

    json_output = workspace / "all-trades.json"
    with json_output.open("w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2, ensure_ascii=False)

    earnings_report = collate_earnings(records)
    with open(workspace / "earnings-report.json", "w", encoding="utf-8") as handle:
        json.dump(earnings_report, handle, indent=2, ensure_ascii=False)

    summary_report = summarize_earnings(earnings_report)
    with open(workspace / "summary-report.json", "w", encoding="utf-8") as handle:
        json.dump(summary_report, handle, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
