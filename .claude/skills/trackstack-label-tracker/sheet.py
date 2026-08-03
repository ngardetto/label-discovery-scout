#!/usr/bin/env python3
"""Helper for the Trackstack Label Tracker Google Sheet (multi-tab).

Usage:
  uv run --env-file .env --with requests --with python-dotenv sheet.py read <tab>
  uv run --env-file .env --with requests --with python-dotenv sheet.py append <tab> '<json-list-of-rows>'
  uv run --env-file .env --with requests --with python-dotenv sheet.py find <tab> "<value>" [col_index]
  uv run --env-file .env --with requests --with python-dotenv sheet.py update_row <tab> <row_number_1indexed> '<json-row>'
  uv run --env-file .env --with requests --with python-dotenv sheet.py ensure_tab <tab>

Rows are lists ordered per config.json tabs.<tab>.columns.
Reads spreadsheet_id from config.json next to this file.

Row numbers everywhere are 1-indexed and match actual sheet rows (row 1 = header).
find() returns the same 1-indexed row number that update_row() expects — do not
mix this up with the 0-indexed position of a row in read()'s returned list.
"""
import os, sys, json, requests
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv("/workspace/.env", override=True)
CFG = json.load(open(os.path.join(HERE, "config.json")))

ACCT = json.loads(os.environ["CONNECTED_ACCOUNTS"])["googlesheets"][0]["id"]
BASE = os.environ["PROXY_BASE_URL"]
TOK = os.environ["PROXY_TOKEN"]
H = {"Authorization": f"Bearer {TOK}", "Content-Type": "application/json"}
SID = CFG["spreadsheet_id"]


def _url(path):
    return f"{BASE}/{ACCT}/sheets.googleapis.com/v4/spreadsheets/{SID}/{path}"


def _tab_columns(tab):
    try:
        return CFG["tabs"][tab]["columns"]
    except KeyError:
        raise SystemExit(f"Unknown tab '{tab}' — not in config.json tabs: {list(CFG.get('tabs', {}))}")


def _col_letter(n):
    """1-indexed column number -> spreadsheet column letter (1 -> A, 27 -> AA)."""
    letters = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def read(tab):
    """Returns all rows including the header, each padded to the tab's full column width."""
    width = len(_tab_columns(tab))
    last_col = _col_letter(width)
    r = requests.get(_url(f"values/{tab}!A1:{last_col}10000"), headers=H, timeout=90)
    r.raise_for_status()
    rows = r.json().get("values", [])
    return [row + [""] * (width - len(row)) for row in rows]


def append(tab, rows):
    width = len(_tab_columns(tab))
    for row in rows:
        if len(row) != width:
            raise ValueError(f"row has {len(row)} cells, tab '{tab}' expects {width}: {row}")
    last_col = _col_letter(width)
    r = requests.post(
        _url(f"values/{tab}!A1:{last_col}1:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS"),
        headers=H, json={"values": rows}, timeout=90)
    r.raise_for_status()
    return r.json()


def find(tab, value, col_index=0):
    """Returns [(sheet_row_number_1indexed, row), ...] for rows whose col_index cell matches value
    (case-insensitive, trimmed). sheet_row_number is directly usable with update_row()."""
    rows = read(tab)
    hits = []
    for i, row in enumerate(rows):
        if row and row[col_index].strip().lower() == value.strip().lower():
            hits.append((i + 1, row))  # +1: read() rows are 0-indexed from the header row (sheet row 1)
    return hits


def update_row(tab, row_number, row):
    width = len(_tab_columns(tab))
    if len(row) != width:
        raise ValueError(f"row has {len(row)} cells, tab '{tab}' expects {width}: {row}")
    last_col = _col_letter(width)
    r = requests.put(
        _url(f"values/{tab}!A{row_number}:{last_col}{row_number}?valueInputOption=RAW"),
        headers=H, json={"values": [row]}, timeout=90)
    r.raise_for_status()
    return r.json()


def ensure_tab(tab):
    """Creates the tab with its header row if it doesn't already exist. Idempotent."""
    meta = requests.get(_url(""), headers=H, timeout=90)
    meta.raise_for_status()
    existing = {s["properties"]["title"] for s in meta.json().get("sheets", [])}
    if tab in existing:
        return {"status": "already exists"}
    columns = _tab_columns(tab)
    add = requests.post(
        _url(":batchUpdate"), headers=H,
        json={"requests": [{"addSheet": {"properties": {"title": tab}}}]}, timeout=90)
    add.raise_for_status()
    last_col = _col_letter(len(columns))
    hdr = requests.put(
        _url(f"values/{tab}!A1:{last_col}1?valueInputOption=RAW"),
        headers=H, json={"values": [columns]}, timeout=90)
    hdr.raise_for_status()
    return {"status": "created"}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "read"
    if cmd == "read":
        for row in read(sys.argv[2]):
            print(row)
    elif cmd == "append":
        rows = json.loads(sys.argv[3])
        print(append(sys.argv[2], rows))
    elif cmd == "find":
        col = int(sys.argv[4]) if len(sys.argv) > 4 else 0
        for row_num, row in find(sys.argv[2], sys.argv[3], col):
            print(row_num, row)
    elif cmd == "update_row":
        print(update_row(sys.argv[2], int(sys.argv[3]), json.loads(sys.argv[4])))
    elif cmd == "ensure_tab":
        print(ensure_tab(sys.argv[2]))
    else:
        print("unknown command", cmd)
