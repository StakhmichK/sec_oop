"""Налаштування системи.

Значення беруться з файлу cinema_config.json, тож їх можна
змінювати без втручання в код. Якщо файлу немає, він створюється зі значеннями за замовчуванням.
Некоректні значення не ламають програму: вони замінюються типовими, а зауваження збираються
в CONFIG_NOTES (main.py виводить їх при старті).
"""
import copy
import json
import os
import re
from collections import namedtuple
from datetime import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "cinema_config.json")

TimeSlot = namedtuple("TimeSlot", ["key", "time", "price", "label"])
YES_ANSWERS = ("так", "yes", "y", "+")

# Повідомлення про створення файлу, помилки читання та замінені значення
CONFIG_NOTES: list[str] = []

# Значення за замовчуванням. Саме з них створюється cinema_config.json
DEFAULT_CONFIG = {
    "_info": "Налаштування кінотеатру. Змініть значення й перезапустіть програму. "
             "Некоректні значення замінюються типовими.",
    "cinema_name": "CineCore CLI",
    "booking": {
        "timeout_sec": 100,
        "movie_max_run_days": 60,
    },
    "pricing": {
        "service_fee_percent": 5,
        "vip_markup_percent": 50,
        "student_discount_percent": 30,
    },
    "seats_per_row": 10,
    "time_slots": [
        {"time": "10:00", "price": 180},
        {"time": "11:30", "price": 200},
        {"time": "13:00", "price": 200},
        {"time": "14:30", "price": 200},
        {"time": "16:00", "price": 200},
        {"time": "17:30", "price": 240},
        {"time": "19:00", "price": 240},
        {"time": "20:30", "price": 240},
        {"time": "22:00", "price": 240},
        {"time": "23:30", "price": 240},
    ],
    "ui": {
        "movies_per_page": 5,
        "admin_movies_per_page": 10,
        "max_search_results": 10,
    },
    "admin": {
        "username": "admin",
        "password": "cinema",
    },
    "halls": {
        "Бойовик": {"name": "Hall 1", "vibe": "Action Arena: No Plot, Just Pure Adrenaline and Explosions", "capacity": 120},
        "Комедія": {"name": "Hall 2", "vibe": "Laughter Hub: Ho-Ho-Ho, But Not Santa", "capacity": 100},
        "Фантастика": {"name": "Hall 3", "vibe": "Sci-Fi Dimension: Become Part of a New World", "capacity": 150},
        "Драма": {"name": "Hall 4", "vibe": "Tears Theater: Free Tissues, No Registration Required", "capacity": 90},
        "Трилер": {"name": "Hall 5", "vibe": "Suspense Vault: Keep Your Eyes Open and Nails Bitten", "capacity": 110},
        "Жахи": {"name": "Hall 6", "vibe": "Nightmare Station: Darkness Whispers Your Name Back", "capacity": 80},
        "Детектив": {"name": "Hall 7", "vibe": "Clue Room: Everyone is a Suspect Until the Credits Roll", "capacity": 100},
        "Мелодрама": {"name": "Hall 8", "vibe": "Heartstrings Loft: Bring Your Own Shoulder to Cry On", "capacity": 90},
        "Анімація": {"name": "Hall 9", "vibe": "Pixel Kingdom: Cartoons Are for All Ages, Stop Pretending", "capacity": 130},
        "Історичний": {"name": "Hall 10", "vibe": "Time Machine Hall: Stare Into the Past Without a Time Machine", "capacity": 100},
    },
    "paths": {
        "database_file": "database/cinema_data.pkl",
        "revenue_report_file": "reports/movies_revenue_report.csv",
    },
}


# Читання файлу
def _deep_merge(base: dict, override: dict) -> dict:
    """Рекурсивно об'єднує типові значення з даними з JSON (підтримує вкладені словники)."""
    result = {k: (copy.deepcopy(v) if isinstance(v, (dict, list)) else v) for k, v in base.items()}
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _unknown_keys(defaults: dict, loaded: dict, prefix: str = "") -> list[str]:
    """Ключі з файлу, яких немає в типових (найчастіше це друкарська помилка)."""
    found = []
    for key, value in loaded.items():
        if key.startswith("_"):
            continue
        if key not in defaults:
            found.append(prefix + key)
        elif isinstance(defaults[key], dict) and isinstance(value, dict):
            found += _unknown_keys(defaults[key], value, f"{prefix}{key}.")
    return found


def _write_default_config(filepath: str) -> None:
    text = json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=4)
    # Кожен слот — в один рядок, щоб файл читався легко
    text = re.sub(r'\{\s*"time": ("[^"]*"),\s*"price": ([\d.]+)\s*\}', r'{"time": \1, "price": \2}', text)
    with open(filepath, "w", encoding="utf-8") as file:
        file.write(text + "\n")


def load_config(filepath: str = CONFIG_FILE) -> dict:
    """Читає налаштування з JSON, створює типовий файл, якщо його немає, і не падає на помилках."""
    name = os.path.basename(filepath)
    if not os.path.exists(filepath):
        try:
            _write_default_config(filepath)
            CONFIG_NOTES.append(f"Створено файл налаштувань {name} зі значеннями за замовчуванням.")
        except OSError as e:
            CONFIG_NOTES.append(f"Не вдалося створити {name} ({e}). Використано значення за замовчуванням.")
        return copy.deepcopy(DEFAULT_CONFIG)

    try:
        # utf-8-sig, щоб файл, збережений у Блокноті з BOM, теж читався
        with open(filepath, "r", encoding="utf-8-sig") as file:
            loaded = json.load(file)
        if not isinstance(loaded, dict):
            raise ValueError("кореневий елемент JSON має бути об'єктом {...}")
    except Exception as e:
        CONFIG_NOTES.append(f"Помилка читання {name} ({e}). Використано значення за замовчуванням.")
        return copy.deepcopy(DEFAULT_CONFIG)

    CONFIG_NOTES.append(f"Налаштування завантажено з {name}.")
    for key in _unknown_keys(DEFAULT_CONFIG, loaded):
        CONFIG_NOTES.append(f"Невідомий параметр «{key}» проігноровано (перевірте написання).")
    return _deep_merge(DEFAULT_CONFIG, loaded)


CONFIG = load_config()


# Перевірка значень: некоректне замінюється типовим із зауваженням
def _lookup(config: dict, path: str):
    node = config
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _number(path: str, low=None, high=None, integer: bool = False):
    default = _lookup(DEFAULT_CONFIG, path)
    value = _lookup(CONFIG, path)
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if ok and integer and value != int(value):
        ok = False
    if ok and low is not None and value < low:
        ok = False
    if ok and high is not None and value > high:
        ok = False
    if not ok:
        if value is None:
            CONFIG_NOTES.append(f"«{path}» відсутнє (або розділ пошкоджено); використано {default}.")
        else:
            CONFIG_NOTES.append(
                f"«{path}» = {value!r} некоректне (допустимо від {low} до {high}); використано {default}."
            )
        return default
    return int(value) if integer else value


def _text(path: str) -> str:
    default = _lookup(DEFAULT_CONFIG, path)
    value = _lookup(CONFIG, path)
    if isinstance(value, str) and value.strip():
        return value.strip()
    CONFIG_NOTES.append(f"«{path}» має бути непорожнім текстом; використано «{default}».")
    return default


def _resolve_path(path_value: str) -> str:
    """Абсолютний шлях лишається як є, відносний рахується від папки програми."""
    if os.path.isabs(path_value):
        return path_value
    return os.path.normpath(os.path.join(BASE_DIR, path_value))


def _parse_time_slots(raw) -> list:
    """Список слотів [{"time": "ГГ:ХХ", "price": число}] -> відсортований список (час, ціна)."""
    if not isinstance(raw, list):
        return []
    slots, seen = [], set()
    for item in raw:
        try:
            hours, minutes = str(item["time"]).strip().split(":")
            start = time(int(hours), int(minutes))
            price = item["price"]
            if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            CONFIG_NOTES.append(
                f"Слот {item!r} пропущено: потрібен вигляд {{\"time\": \"ГГ:ХХ\", \"price\": число більше 0}}."
            )
            continue
        if start in seen:
            CONFIG_NOTES.append(f"Слот {start:%H:%M} повторюється; другий пропущено.")
            continue
        seen.add(start)
        slots.append((start, int(price) if price == int(price) else float(price)))
    return sorted(slots)


def _build_halls(seats_per_row: int) -> dict:
    """Зали за жанрами: жанр -> (назва, опис, місткість). Помилковий зал замінюється типовим."""
    raw = CONFIG.get("halls")
    raw = raw if isinstance(raw, dict) else {}
    halls = {}
    for genre, default in DEFAULT_CONFIG["halls"].items():
        item = raw.get(genre)
        item = item if isinstance(item, dict) else {}
        name = item.get("name", default["name"])
        vibe = item.get("vibe", default["vibe"])
        capacity = item.get("capacity", default["capacity"])
        valid = (
            isinstance(name, str) and name.strip()
            and isinstance(vibe, str) and vibe.strip()
            and isinstance(capacity, int) and not isinstance(capacity, bool)
            # у ряду максимум 26 літер (A-Z), тому місць не може бути більше, ніж 26 рядів
            and seats_per_row <= capacity <= seats_per_row * 26
        )
        if not valid:
            CONFIG_NOTES.append(
                f"Зал для жанру «{genre}» має некоректні дані "
                f"(місткість має бути від {seats_per_row} до {seats_per_row * 26}); використано типовий."
            )
            name, vibe, capacity = default["name"], default["vibe"], default["capacity"]
        halls[genre] = (name.strip(), vibe.strip(), capacity)
    return halls


# Значення, якими користується решта програми
CINEMA_NAME = _text("cinema_name")

BOOKING_TIMEOUT_SEC = _number("booking.timeout_sec", low=1, high=3600)
MOVIE_MAX_RUN_DAYS = _number("booking.movie_max_run_days", low=1, high=365, integer=True)

# У JSON відсотки (зрозуміліше для людини), у коді множники
SERVICE_FEE_RATE = round(_number("pricing.service_fee_percent", low=0, high=100) / 100, 4)
VIP_MARKUP = round(1 + _number("pricing.vip_markup_percent", low=0, high=500) / 100, 4)
STUDENT_DISCOUNT = round(1 - _number("pricing.student_discount_percent", low=0, high=99) / 100, 4)

SEATS_PER_ROW = _number("seats_per_row", low=6, high=30, integer=True)
HALLS_BY_GENRE = _build_halls(SEATS_PER_ROW)

_slots = _parse_time_slots(CONFIG.get("time_slots"))
if not _slots:
    CONFIG_NOTES.append("Немає жодного коректного слота в «time_slots»; використано типові.")
    _slots = _parse_time_slots(DEFAULT_CONFIG["time_slots"])
# Часові слоти: ключ -> (час початку, ціна квитка на цей слот, грн)
TIME_SLOTS_MAP = {str(number): slot for number, slot in enumerate(_slots, 1)}

MOVIES_PER_PAGE = _number("ui.movies_per_page", low=1, high=50, integer=True)
ADMIN_MOVIES_PER_PAGE = _number("ui.admin_movies_per_page", low=1, high=100, integer=True)
MAX_SEARCH_RESULTS = _number("ui.max_search_results", low=1, high=50, integer=True)

ADMIN_USERNAME = _text("admin.username")
ADMIN_PASSWORD = _text("admin.password")

# Файли бази й звіту
DB_FILE_PATH = _resolve_path(_text("paths.database_file"))
DB_DIR = os.path.dirname(DB_FILE_PATH)
CSV_REPORT_PATH = _resolve_path(_text("paths.revenue_report_file"))
REPORTS_DIR = os.path.dirname(CSV_REPORT_PATH)