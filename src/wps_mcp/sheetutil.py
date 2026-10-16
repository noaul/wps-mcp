"""A1-notation helpers for spreadsheet tools (kdocs uses 0-based row/col)."""

from __future__ import annotations

import re

_CELL = re.compile(r"^\s*([A-Za-z]{1,3})\s*(\d{1,7})\s*$")


def col_to_index(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def index_to_col(index: int) -> str:
    out = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def parse_cell(cell: str) -> tuple[int, int]:
    """'B3' -> (row=2, col=1)."""
    m = _CELL.match(cell)
    if not m:
        raise ValueError(f"无效的单元格地址：{cell!r}（示例：A1、C12）")
    return int(m.group(2)) - 1, col_to_index(m.group(1))


def parse_range(a1: str) -> dict[str, int]:
    """'A1:C10' -> {rowFrom, rowTo, colFrom, colTo} (0-based, inclusive)."""
    start, _, end = a1.partition(":")
    r1, c1 = parse_cell(start)
    r2, c2 = parse_cell(end) if end else (r1, c1)
    return {
        "rowFrom": min(r1, r2), "rowTo": max(r1, r2),
        "colFrom": min(c1, c2), "colTo": max(c1, c2),
    }


def to_a1(row_from: int, col_from: int, row_to: int, col_to: int) -> str:
    return f"{index_to_col(col_from)}{row_from + 1}:{index_to_col(col_to)}{row_to + 1}"


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


def values_to_range_data(top_row: int, left_col: int, values: list[list]) -> list[dict]:
    items = []
    for r, row in enumerate(values):
        for c, value in enumerate(row):
            if value is None:
                continue
            items.append({
                "opType": "formula",
                "rowFrom": top_row + r, "rowTo": top_row + r,
                "colFrom": left_col + c, "colTo": left_col + c,
                "formula": _cell_text(value),
            })
    return items


def range_data_to_grid(cells: list[dict], rng: dict[str, int]) -> list[list[str]]:
    rows = rng["rowTo"] - rng["rowFrom"] + 1
    cols = rng["colTo"] - rng["colFrom"] + 1
    grid = [["" for _ in range(cols)] for _ in range(rows)]
    for cell in cells or []:
        r = cell.get("rowFrom", 0) - rng["rowFrom"]
        c = cell.get("colFrom", 0) - rng["colFrom"]
        if 0 <= r < rows and 0 <= c < cols:
            grid[r][c] = cell.get("cellText", cell.get("originalCellValue", ""))
    while grid and not any(grid[-1]):
        grid.pop()
    return grid
