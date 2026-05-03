from typing import Optional

from src import logger


def _safe_get(d: dict, *keys, default=None) -> any:
    """Безопасно извлекает вложенное значение по цепочке ключей.

    Parameters
    ----------
    d : dict
        Словарь для извлечения.
    *keys : str
        Цепочка ключей для обхода.
    default : any, optional
        Значение по умолчанию, если ключ не найден.

    Returns
    -------
    any
        Значение по цепочке ключей, либо default если не найдено.
    """
    try:
        for k in keys:
            d = d[k]
        return d
    except (KeyError, TypeError):
        return default


def _normalize_col_name(name: str) -> str:
    """Преобразует название топлива в имя колонки.

    Parameters
    ----------
    name : str
        Исходное название топлива.

    Returns
    -------
    str
        Нормализованное имя колонки.
    """
    return (name.replace(" ", "_")
            .replace("-", "_")
            .replace("(", "")
            .replace(")", "")
            .replace('"', ""))


def _capitalize_features(features_str: str) -> str:
    """Делает первую букву каждой особенности заглавной.

    Parameters
    ----------
    features_str : str
        Строка с особенностями через запятую.

    Returns
    -------
    str
        Строка с заглавными первыми буквами у каждой особенности.
    """
    if not features_str:
        return ""
    parts = [p.strip().capitalize() for p in features_str.split(",")]
    return ", ".join(parts)


def parse_station(raw: dict) -> Optional[dict]:
    """Извлекает нужные поля из сырого объекта АЗС.

    Parameters
    ----------
    raw : dict
        Сырой ответ API для одной станции.

    Returns
    -------
    dict or None
        Разобранные данные станции, либо None при ошибке разбора.
    """
    try:
        gs = raw.get("GasStation", {})
        if not gs:
            return None

        station_id = gs.get("GasStationId")
        if station_id is None:
            return None

        latitude = gs.get("Latitude")
        longitude = gs.get("Longitude")
        station_number = gs.get("StationNumber")
        address = gs.get("Address")

        # Особенности с заглавной первой буквой
        features = gs.get("Features", [])
        features_str = ", ".join(f.get("Name", "") for f in features if f.get("Name"))
        features_str = _capitalize_features(features_str)

        result = {
            "ID": station_id,
            "Широта": latitude,
            "Долгота": longitude,
            "№ Станции": station_number,
            "Адрес": address,
            "Особенности": features_str,
        }

        # Цены топлива
        fuels = raw.get("Fuels", [])
        for fuel in fuels:
            fuel_name = fuel.get("Name")
            if not fuel_name:
                continue
            display_price = fuel.get("DisplayPrice")
            price = fuel.get("Price")
            final_price = display_price if display_price is not None else price
            col_name = _normalize_col_name(fuel_name) + "_price"
            result[col_name] = final_price

        return result
    except Exception as e:
        logger.warn(f"Ошибка разбора записи АЗС: {e}")
        return None


def parse_stations(raw_list: list[dict]) -> tuple[list[dict], list[str]]:
    """Разбирает список сырых записей и возвращает станции и предупреждения о null-ценах.

    Parameters
    ----------
    raw_list : list of dict
        Список сырых ответов API.

    Returns
    -------
    tuple
        (stations, null_prices) где:
        - stations : list of dict — разобранные данные станций.
        - null_prices : list of str — список предупреждений о null-ценах.
    """
    logger.info(f"Разбираем {len(raw_list)} записей...")

    result: list[dict] = []
    skipped: int = 0
    null_prices: list[str] = []

    for raw in raw_list:
        parsed = parse_station(raw)
        if parsed:
            # Проверяем наличие null-цен
            for key, value in parsed.items():
                if key.endswith("_price") and value is None:
                    fuel_name = key.replace("_price", "").replace("_", " ")
                    null_prices.append(f"АЗС ID={parsed['ID']}: {fuel_name}")
            result.append(parsed)
        else:
            skipped += 1

    if skipped:
        logger.warn(f"Пропущено некорректных записей: {skipped}")

    logger.ok(f"Успешно разобрано станций: {len(result)}")
    return result, null_prices
