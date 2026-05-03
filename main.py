"""Парсер АЗС Лукойл.

Точка входа — получение и экспорт данных заправочных станций.
"""

import sys

from os import system, name
from pathlib import Path
from datetime import datetime

try:
    from rich.live import Live
    from rich.progress import (
        Progress, BarColumn, TimeRemainingColumn, TextColumn,
    )
    from rich.text import Text
    from rich.console import Console, Group
except ImportError:
    print("\033[31m[!] Не найдена библиотека 'rich'.\033[0m")
    print("\033[33m[*] Установите зависимости командой:\033[0m")
    print("\033[32m    pip install -r requirements.txt\033[0m\n")
    sys.exit(1)

try:
    from src import logger
    from src.api import fetch_station_ids, fetch_all_stations, CHUNK_SIZE
    from src.parser import parse_stations
    from src.exporter import export_to_xlsx
except ImportError:
    print("\033[31m[!] Не удалось импортировать модули из 'src'.\033[0m")
    print("\033[33m[*] Убедитесь, что запускаете скрипт из корня проекта:\033[0m")
    print("\033[32m    python main.py\033[0m\n")
    sys.exit(1)

# ANSI-цвета для вывода вне Rich
GREEN = "\033[32m"
RESET = "\033[0m"

# Цветовой стиль Rich (соответствует ANSI-зелёному)
RICH_GREEN = "green"

BANNER = r"""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║         ██╗     ██╗   ██╗██╗  ██╗ ██████╗ ██╗██╗             ║
║         ██║     ██║   ██║██║ ██╔╝██╔═══██╗██║██║             ║
║         ██║     ██║   ██║█████╔╝ ██║   ██║██║██║             ║
║         ██║     ██║   ██║██╔═██╗ ██║   ██║██║██║             ║
║         ███████╗╚██████╔╝██║  ██╗╚██████╔╝██║███████╗        ║
║         ╚══════╝ ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝╚══════╝        ║
║                                                              ║
║       ██████╗  █████╗ ██████╗ ███████╗███████╗██████╗        ║
║       ██╔══██╗██╔══██╗██╔══██╗██╔════╝██╔════╝██╔══██╗       ║
║       ██████╔╝███████║██████╔╝███████╗█████╗  ██████╔╝       ║
║       ██╔═══╝ ██╔══██║██╔══██╗╚════██║██╔══╝  ██╔══██╗       ║
║       ██║     ██║  ██║██║  ██║███████║███████╗██║  ██║       ║
║       ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝╚══════╝╚═╝  ╚═╝       ║
║                                                              ║
║      • Last Update: 05/03/2026    • Developer: @leledame     ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""

OUTPUT_DIR = Path("results")
OUTPUT_FILENAME = f"lukoil_azs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

console = Console(highlight=False)


def prompt_start() -> bool:
    """Запрашивает у пользователя подтверждение для начала парсинга.

    Returns
    -------
    bool
        True если пользователь подтвердил, False иначе.
    """
    try:
        ans = input(f"{GREEN}[?] Начать парсинг? [Y/n]: {RESET}").strip().lower()
        return ans in ("", "y", "yes", "д", "да")
    except (KeyboardInterrupt, EOFError):
        return False


def _make_progress(total_chunks: int) -> tuple[Progress, object]:
    """Создаёт экземпляр прогресс-бара.

    Parameters
    ----------
    total_chunks : int
        Общее количество групп для обработки.

    Returns
    -------
    tuple
        (экземпляр Progress, ID задачи).
    """
    prog = Progress(
        TextColumn(f"[{RICH_GREEN}]*[/{RICH_GREEN}]"),
        BarColumn(bar_width=40, style=RICH_GREEN, complete_style=RICH_GREEN),
        TextColumn(f"[{RICH_GREEN}]{{task.percentage:>3.0f}}%[/{RICH_GREEN}]"),
        TextColumn(f"  [{RICH_GREEN}]Приблизительно осталось:[/{RICH_GREEN}]"),
        TimeRemainingColumn(),
        console=console,
        transient=True,
    )
    task = prog.add_task("", total=total_chunks)
    return prog, task


def _render(prog: Progress) -> Group:
    """Формирует отображение буфера логов вместе с прогресс-баром.

    Parameters
    ----------
    prog : Progress
        Экземпляр прогресс-бара.

    Returns
    -------
    Group
        Группа Rich-элементов: строки лога и прогресс-бар.
    """
    buf = logger.get_buffer()
    # Показываем последние 5 строк (скользящее окно при накоплении)
    visible = buf[-5:] if len(buf) > 5 else buf
    log_block = Text("\n".join(visible), style=RICH_GREEN)
    return Group(log_block, Text(""), prog)


def main() -> int:
    """Главная функция — точка входа в программу.

    Returns
    -------
    int
        Код завершения: 0 при успехе, 1 при ошибке.
    """
    system('cls' if name == 'nt' else 'clear')
    print(f"{GREEN}{BANNER}{RESET}")

    if not prompt_start():
        print(f"\n{GREEN}[*] Отменено пользователем{RESET}")
        return 0

    print()

    # Фаза 1: получаем список ID АЗС (до запуска live-режима)
    try:
        ids = fetch_station_ids()
    except KeyboardInterrupt:
        logger.error("Операция прервана пользователем, завершение работы.")
        return 1

    if not ids:
        return 1

    total_chunks = (len(ids) + CHUNK_SIZE - 1) // CHUNK_SIZE
    logger.ok(
        f"Начинаем загрузку: {len(ids)} АЗС, "
        f"{total_chunks} групп по ~{CHUNK_SIZE}"
    )

    # Фаза 2: live-режим — 5 строк лога + прогресс-бар
    logger.set_live(True)
    prog, task = _make_progress(total_chunks)
    raw_data: list[dict] = []

    try:
        with Live(_render(prog), refresh_per_second=4, console=console) as live:
            def on_progress(current: int, total: int) -> None:
                prog.update(task, completed=current)
                live.update(_render(prog))

            raw_data = fetch_all_stations(ids, on_progress=on_progress)
    except KeyboardInterrupt:
        logger.set_live(False)
        print()
        logger.error("Операция прервана пользователем, завершение работы.")
        return 1

    logger.set_live(False)
    print()

    # Фаза 3: разбор данных и экспорт
    if not raw_data:
        logger.error("Не получено данных ни по одной АЗС — завершаем работу")
        return 1

    stations, null_prices = parse_stations(raw_data)
    if not stations:
        logger.error("После разбора не осталось ни одной станции — завершаем работу")
        return 1

    output_path = OUTPUT_DIR / OUTPUT_FILENAME
    try:
        export_to_xlsx(stations, output_path, null_prices)
    except Exception:
        logger.error("Экспорт завершился с ошибкой")
        return 1

    logger.ok(f"Готово! Станций в файле: {len(stations)}")
    logger.info(f"Файл: {output_path.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
