import time
import random
import requests
from typing import Optional, Callable

from src import logger

BASE_URL = "https://auto.lukoil.ru"
IDS_URL = f"{BASE_URL}/api/cartography/GetCountryDependentSearchObjectData"
OBJECTS_URL = f"{BASE_URL}/api/cartography/GetObjects"

# Список User-Agent для ротации — снижает риск блокировки по IP
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]

BASE_HEADERS = {
    "Referer": f"{BASE_URL}/ru/ProductsAndServices/PetrolStations",
    "Accept-Language": "ru,en;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
}

# Размер группы для пакетных запросов.
# API имеет практический лимит на длину URL и число ID за один запрос.
# 50 ID на группу — разумный баланс между скоростью и риском таймаута.
CHUNK_SIZE = 50

DELAY_MIN = 1.5  # Минимальная пауза между группами (секунды)
DELAY_MAX = 3.5  # Максимальная пауза с jitter (секунды)
MAX_RETRIES = 3  # Максимальное число попыток при ошибке
RETRY_DELAY_BASE = 5  # Базовая задержка перед повтором (секунды)


def _get_random_headers() -> dict:
    """Возвращает заголовки запроса со случайным User-Agent.

    Returns
    -------
    dict
        HTTP-заголовки со случайной строкой User-Agent.
    """
    return {**BASE_HEADERS, "User-Agent": random.choice(USER_AGENTS)}


def _get(url: str, params: dict, retry_count: int = 0) -> Optional[dict]:
    """Выполняет GET-запрос с ротацией User-Agent и логикой повторов.

    Parameters
    ----------
    url : str
        Целевой URL.
    params : dict
        Параметры запроса.
    retry_count : int, optional
        Номер текущей попытки (по умолчанию 0).

    Returns
    -------
    dict or None
        Данные JSON-ответа, либо None при ошибке.
    """
    headers = _get_random_headers()
    resp = None
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.HTTPError as e:
        status = resp.status_code if resp is not None else None
        if status in (429, 403) and retry_count < MAX_RETRIES:
            delay = RETRY_DELAY_BASE * (retry_count + 1) + random.uniform(1, 3)
            logger.warn(f"Получен бан (HTTP {status}), ждём {delay:.1f}s и пробуем снова...")
            time.sleep(delay)
            return _get(url, params, retry_count + 1)
        logger.error(f"HTTP-ошибка: {e}")
    except requests.exceptions.ConnectionError as e:
        if retry_count < MAX_RETRIES:
            delay = RETRY_DELAY_BASE * (retry_count + 1)
            logger.warn(f"Ошибка соединения, повтор через {delay}s...")
            time.sleep(delay)
            return _get(url, params, retry_count + 1)
        logger.error(f"Ошибка соединения: {e}")
    except requests.exceptions.Timeout:
        if retry_count < MAX_RETRIES:
            delay = RETRY_DELAY_BASE * (retry_count + 1)
            logger.warn(f"Таймаут, повтор через {delay}s...")
            time.sleep(delay)
            return _get(url, params, retry_count + 1)
        logger.error("Превышено время ожидания запроса")
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса: {e}")
    except ValueError as e:
        logger.error(f"Ошибка декодирования JSON: {e}")
    return None


def fetch_station_ids() -> list[int]:
    """Получает список ID всех российских АЗС.

    Returns
    -------
    list of int
        Список идентификаторов АЗС, либо пустой список при ошибке.
    """
    logger.important("Запрашиваем список идентификаторов АЗС...")

    try:
        data = _get(IDS_URL, {"form": "gasStation", "country": "RU"})
        if data is None:
            logger.error("Не удалось получить список АЗС — ответ пустой")
            return []

        ids: list[int] = []
        for station in data.get("GasStations", []):
            gid = station.get("GasStationId")
            if gid is not None:
                ids.append(gid)

        logger.ok(f"Получено идентификаторов: {len(ids)}")
        return ids
    except Exception as e:
        logger.error(f"Не удалось получить список АЗС: {e}")
        return []


def _fetch_chunk(chunk: list[int]) -> list[dict]:
    """Получает данные для группы АЗС.

    Parameters
    ----------
    chunk : list of int
        Список ID станций для запроса.

    Returns
    -------
    list of dict
        Список сырых данных станций, либо пустой список при ошибке.
    """
    try:
        params = [("lng", "RU")] + [("ids", f"gasStation{sid}") for sid in chunk]
        data = _get(OBJECTS_URL, params)
        if data is None or not isinstance(data, list):
            logger.warn("Пустой или некорректный ответ для группы запроса")
            return []
        return [item for item in data if item is not None]
    except Exception as e:
        logger.error(f"Ошибка при получении данных: {e}")
        return []


def fetch_all_stations(
        ids: list[int],
        on_progress: Optional[Callable[[int, int], None]] = None,
) -> list[dict]:
    """Загружает данные всех станций группами с паузой между запросами.

    Parameters
    ----------
    ids : list of int
        Список всех ID станций.
    on_progress : callable, optional
        Колбэк прогресса(текущий, всего).

    Returns
    -------
    list of dict
        Список сырых данных всех станций.
    """
    chunks = [ids[i: i + CHUNK_SIZE] for i in range(0, len(ids), CHUNK_SIZE)]
    total = len(chunks)
    result: list[dict] = []

    for i, chunk in enumerate(chunks, start=1):
        logger.step(i, total, f"Запрашиваем данные для {len(chunk)} АЗС")

        try:
            raw = _fetch_chunk(chunk)
            if raw:
                result.extend(raw)
            else:
                logger.warn(f"Группа {i} вернула пустой результат — пропускаем")
        except Exception as e:
            logger.error(f"Ошибка в группе {i}: {e} — пропускаем")

        if on_progress:
            on_progress(i, total)

        if i < total:
            delay = random.uniform(DELAY_MIN, DELAY_MAX)
            time.sleep(delay)

    return result
