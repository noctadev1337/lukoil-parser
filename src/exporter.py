from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from src import logger

HEADER_FILL = PatternFill("solid", start_color="1A3C5E", end_color="1A3C5E")
HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=11)
CELL_FONT = Font(name="Arial", size=10)
ALT_FILL = PatternFill("solid", start_color="EDF2F7", end_color="EDF2F7")

THIN = Side(style="thin", color="C0C0C0")
CELL_BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# Фиксированные колонки в начале таблицы
FIXED_COLUMNS = ["ID", "Широта", "Долгота", "№ Станции", "Адрес", "Особенности"]
FIXED_WIDTHS = [12, 14, 14, 14, 60, 40]


def _collect_price_columns(stations: list[dict]) -> list[str]:
    """Собирает уникальные названия колонок с ценами из данных станций.

    Parameters
    ----------
    stations : list of dict
        Список словарей с данными станций.

    Returns
    -------
    list of str
        Отсортированный список уникальных названий колонок цен.
    """
    price_cols: set[str] = set()
    for station in stations:
        for key in station:
            if key.endswith("_price"):
                price_cols.add(key)
    return sorted(price_cols)


def export_to_xlsx(
        stations: list[dict],
        output_path: Path,
        null_prices: Optional[list[str]] = None
) -> None:
    """Экспортирует список станций в XLSX-файл.

    Parameters
    ----------
    stations : list of dict
        Список разобранных данных станций.
    output_path : Path
        Путь для сохранения XLSX-файла.
    null_prices : list of str, optional
        Список предупреждений о null-ценах для отображения.

    Returns
    -------
    None

    Raises
    ------
    PermissionError
        Если нет прав на запись файла.
    Exception
        При любой другой ошибке в процессе экспорта.
    """
    logger.info(f"Формируем XLSX-файл: {output_path.name}...")

    try:
        wb = Workbook()
        ws = wb.active
        ws.title = "АЗС Лукойл"

        # Все колонки: фиксированные + динамические цены
        price_columns = _collect_price_columns(stations)
        all_columns = FIXED_COLUMNS + price_columns
        all_widths = FIXED_WIDTHS + [12] * len(price_columns)

        # Заголовки
        for col_idx, (col_name, width) in enumerate(zip(all_columns, all_widths), start=1):
            cell = ws.cell(row=1, column=col_idx, value=col_name)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = CELL_BORDER
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        ws.row_dimensions[1].height = 22
        ws.freeze_panes = "A2"

        # Строки данных
        for row_idx, station in enumerate(stations, start=2):
            is_alt = (row_idx % 2 == 0)
            for col_idx, col_name in enumerate(all_columns, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=station.get(col_name))
                cell.font = CELL_FONT
                cell.border = CELL_BORDER
                cell.alignment = Alignment(vertical="center", wrap_text=(col_name == "Адрес"))
                if is_alt:
                    cell.fill = ALT_FILL

        # Автофильтр
        ws.auto_filter.ref = f"A1:{get_column_letter(len(all_columns))}1"

        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        logger.ok(f"Файл сохранён: {output_path}")

        # Уведомление о null-ценах
        if null_prices:
            logger.warn(f"Обнаружено {len(null_prices)} null-цен:")
            for msg in null_prices[:10]:
                logger.warn(f"  {msg}")
            if len(null_prices) > 10:
                logger.warn(f"  ... и ещё {len(null_prices) - 10}")

    except PermissionError:
        logger.error(f"Нет доступа для записи файла: {output_path}")
        raise
    except Exception as e:
        logger.error(f"Ошибка при сохранении XLSX: {e}")
        raise
