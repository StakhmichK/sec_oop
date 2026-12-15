"""Збереження й завантаження бази (pickle) з підтримкою старого формату."""
import os
import pickle

from config import DB_DIR, DB_FILE_PATH, TIME_SLOTS_MAP
from manager import CinemaManager

_CLASS_HOMES = {
    "MovieGenre": "models",
    "TicketStatus": "models",
    "Hall": "models",
    "Movie": "models",
    "Viewer": "models",
    "Screening": "models",
    "Ticket": "models",
    "VIPTicket": "models",
    "StudentTicket": "models",
    "TicketPricingFunctor": "models",
    "CinemaManager": "manager",
}


class _CinemaUnpickler(pickle.Unpickler):
    """Перенаправляє класи зі старого __main__ у нові модулі."""

    def find_class(self, module, name):
        if module == "__main__" and name in _CLASS_HOMES:
            module = _CLASS_HOMES[name]
        return super().find_class(module, name)


def save_manager(manager: CinemaManager) -> None:
    """Зберігає стан CinemaManager у бінарний файл через pickle."""
    os.makedirs(DB_DIR, exist_ok=True)
    with open(DB_FILE_PATH, "wb") as file:
        pickle.dump(manager, file)
    print(f"[💾 DB] Дані успішно збережено у {os.path.basename(DB_FILE_PATH)}.")


def migrate_old_data(manager: CinemaManager) -> None:
    """Переносить дані зі старого формату (time_factor) у новий (base_price сеансу)."""
    manager.init_catalog()  # бази, збережені до появи каталогу, отримують порожній каталог
    slot_prices = {slot[0]: slot[1] for slot in TIME_SLOTS_MAP.values()}

    # Спочатку вшиваємо старий коефіцієнт у ціну квитка, щоб історичні суми не змінились
    for ticket in manager:
        factor = ticket.screening.__dict__.get("time_factor")
        if factor is not None:
            ticket.base_price = ticket.base_price * factor

    # Потім переводимо самі сеанси на нову модель
    for ticket in manager:
        screening = ticket.screening
        screening.__dict__.pop("time_factor", None)
        if "base_price" not in screening.__dict__:
            screening.base_price = slot_prices.get(
                screening.start_time.time(), ticket.base_price
            )


def load_manager() -> CinemaManager:
    """Завантажує збережений стан CinemaManager або створює новий, якщо файлу ще немає."""
    if os.path.exists(DB_FILE_PATH):
        try:
            with open(DB_FILE_PATH, "rb") as file:
                manager = _CinemaUnpickler(file).load()
            migrate_old_data(manager)
            print(f"[💾 DB] Базу даних завантажено. Записів у журналі: {len(manager)}.")
            return manager
        except Exception as e:
            print(f"[⚠️ DB] Не вдалося прочитати файл бази ({e}). Створено нову порожню базу.")
    else:
        print("[💾 DB] Збереженої бази ще немає. Створено нову.")
    return CinemaManager()