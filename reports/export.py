import csv
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from reports.queries import ReportResult


def _format_parameters(parameters: dict) -> str:
    parts = []
    for key, value in parameters.items():
        if value is None:
            continue
        parts.append(f"{key}={value}")
    return ", ".join(parts)


def _normalize(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return value


def _metadata_rows(result: ReportResult, user: str) -> list[list]:
    return [
        ["Отчёт", result.title],
        ["Параметры", _format_parameters(result.parameters)],
        ["Пользователь", user],
        [
            "Сформирован",
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        ],
        [],
        result.columns,
    ]


def export_csv(
    result: ReportResult,
    path: Path,
    user: str,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = _metadata_rows(result, user)
    for row in result.rows:
        rows.append([
            _normalize(row.get(column))
            for column in result.columns
        ])

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerows(rows)

    return path


def export_xlsx(
    result: ReportResult,
    path: Path,
    user: str,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Отчёт"

    for row in _metadata_rows(result, user):
        sheet.append(row if row else [""])

    for row in result.rows:
        sheet.append([
            _normalize(row.get(column))
            for column in result.columns
        ])

    for column_cells in sheet.columns:
        length = max(
            len(str(cell.value or ""))
            for cell in column_cells
        )
        sheet.column_dimensions[
            get_column_letter(column_cells[0].column)
        ].width = min(length + 2, 40)

    workbook.save(path)
    return path
