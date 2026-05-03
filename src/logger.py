import sys
from collections import deque
from datetime import datetime

GREEN = "\033[32m"  # стандартный зелёный
RED = "\033[31m"
YELLOW = "\033[33m"
RESET = "\033[0m"

_live: bool = False
_buffer: deque = deque(maxlen=5)


def _ts() -> str:
    """Возвращает строку с текущим временем.

    Returns
    -------
    str
        Временная метка в формате ЧЧ:ММ:СС.
    """
    return datetime.now().strftime("%H:%M:%S")


def _fmt(prefix: str, msg: str) -> str:
    """Форматирует лог-сообщение с временной меткой и префиксом.

    Parameters
    ----------
    prefix : str
        Префикс сообщения (например, '[*]', '[!]').
    msg : str
        Текст сообщения.

    Returns
    -------
    str
        Отформатированная строка лога.
    """
    return f"[{_ts()}] {prefix} {msg}"


def _emit(text: str, color: str = GREEN) -> None:
    """Выводит лог-сообщение в буфер или консоль.

    Parameters
    ----------
    text : str
        Отформатированный текст сообщения.
    color : str, optional
        ANSI-код цвета (по умолчанию GREEN).
    """
    if _live:
        _buffer.append(text)
    else:
        print(f"{color}{text}{RESET}", flush=True)


def important(msg: str) -> None:
    """Выводит важное сообщение.

    Parameters
    ----------
    msg : str
        Текст сообщения.
    """
    _emit(_fmt("[!]", msg))


def info(msg: str) -> None:
    """Выводит информационное сообщение.

    Parameters
    ----------
    msg : str
        Текст сообщения.
    """
    _emit(_fmt("[*]", msg))


def ok(msg: str) -> None:
    """Выводит сообщение об успешном завершении операции.

    Parameters
    ----------
    msg : str
        Текст сообщения.
    """
    _emit(_fmt("[*]", msg))


def warn(msg: str) -> None:
    """Выводит предупреждение.

    Parameters
    ----------
    msg : str
        Текст сообщения.
    """
    text = _fmt("[?]", msg)
    if _live:
        _buffer.append(text)
    else:
        print(f"{YELLOW}{text}{RESET}", flush=True)


def error(msg: str) -> None:
    """Выводит сообщение об ошибке.

    Parameters
    ----------
    msg : str
        Текст сообщения.
    """
    text = _fmt("[!]", msg)
    if _live:
        _buffer.append(text)
    else:
        print(f"{RED}{text}{RESET}", file=sys.stderr, flush=True)


def step(current: int, total: int, msg: str) -> None:
    """Выводит сообщение о прогрессе текущего шага.

    Parameters
    ----------
    current : int
        Номер текущего шага.
    total : int
        Общее количество шагов.
    msg : str
        Описание шага.
    """
    _emit(_fmt("[*]", f"[{current}/{total}] {msg}"))


def set_live(enabled: bool) -> None:
    """Включает или выключает live-режим.

    В live-режиме сообщения буферизуются вместо вывода в консоль.

    Parameters
    ----------
    enabled : bool
        True — включить live-режим, False — выключить.
    """
    global _live
    _live = enabled


def get_buffer() -> list[str]:
    """Возвращает текущее содержимое буфера.

    Returns
    -------
    list of str
        Список буферизованных лог-сообщений.
    """
    return list(_buffer)
