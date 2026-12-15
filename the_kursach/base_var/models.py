"""Моделі предметної області: переліки, структури даних, сеанс, квитки,
контекст бронювання та функтор сервісного збору."""
import time as time_module
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Optional

from config import HALLS_BY_GENRE, MOVIE_MAX_RUN_DAYS, STUDENT_DISCOUNT, VIP_MARKUP


# 1. Перелічувані типи (Enum)
class MovieGenre(Enum):
    ACTION = "Бойовик"
    COMEDY = "Комедія"
    SCI_FI = "Фантастика"
    DRAMA = "Драма"
    THRILLER = "Трилер"
    HORROR = "Жахи"
    DETECTIVE = "Детектив"
    ROMANCE = "Мелодрама"
    ANIMATION = "Анімація"
    HISTORY = "Історичний"


class TicketStatus(Enum):
    BOOKED = "Заброньовано"
    PAID = "Оплачено"
    CANCELLED = "Скасовано"
    EXPIRED = "Expired"


# 2. Структури даних (dataclass)
@dataclass
class Hall:
    """Зал кінотеатру."""
    name: str
    vibe_description: str
    capacity: int


@dataclass
class Movie:
    """Фільм із закріпленим залом і терміном прокату."""
    title: str
    genre: MovieGenre
    duration_min: int
    hall: Hall
    end_date: Optional[date] = None  # «показ до» (включно), його задає адмін
    is_active: bool = True           # False, якщо адмін деактивував фільм
    added_on: Optional[date] = None  # від цієї дати рахується ліміт прокату

    def __post_init__(self):
        if self.duration_min <= 0:
            raise ValueError("Тривалість фільму повинна бути більшою за 0 хвилин!")

    @property
    def effective_end(self) -> Optional[date]:
        """Фактична остання дата показу: «показ до» або ліміт прокату, залежно від того, що раніше."""
        if self.end_date is None:
            return None
        start = self.added_on or date.today()
        return min(self.end_date, start + timedelta(days=MOVIE_MAX_RUN_DAYS))

    def is_available(self, on: Optional[date] = None) -> bool:
        """Чи можна зараз замовляти квитки: фільм активний і прокат ще не завершився."""
        on = on or date.today()
        end = self.effective_end
        return self.is_active and (end is None or on <= end)

    def run_until_text(self) -> str:
        end = self.effective_end
        return end.strftime("%d.%m.%Y") if end else "без обмеження"

    def status_label(self) -> str:
        if not self.is_active:
            return "Деактивовано"
        if not self.is_available():
            return "Прокат завершено"
        return "Активний"

    # --- Редагування з валідацією (використовує адмін-панель) ---
    def set_title(self, value: str) -> None:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Назва фільму не може бути порожньою!")
        self.title = value

    def set_duration(self, value: int) -> None:
        if not isinstance(value, int) or value <= 0:
            raise ValueError("Тривалість фільму повинна бути більшою за 0 хвилин!")
        self.duration_min = value

    def set_end_date(self, value: date) -> None:
        if value < date.today():
            raise ValueError("Дата завершення прокату не може бути в минулому!")
        self.end_date = value
        self.added_on = date.today()  # ліміт прокату відлічується заново


@dataclass
class Viewer:
    """Глядач, який замовляє квиток."""
    full_name: str
    phone: str

    @staticmethod
    def clean_name(value: str) -> str:
        """Перевіряє ім'я та прізвище (мінімум два слова) і повертає очищений рядок."""
        value = value.strip()
        if len(value.split()) < 2:
            raise ValueError("Ім'я та прізвище мають складатися щонайменше з двох слів (наприклад, Ілля Бабкін)!")
        return value

    @staticmethod
    def clean_phone(value: str) -> str:
        """Перевіряє формат номера (+380 і рівно 13 символів) і повертає очищений рядок."""
        value = value.strip()
        if not value.startswith("+380") or not value[1:].isdigit() or len(value) != 13:
            raise ValueError(
                "Невірний формат номера! Український номер має починатися з '+380' "
                "і містити рівно 13 символів (наприклад, +380509535980)."
            )
        return value

    def __post_init__(self):
        self.full_name = self.clean_name(self.full_name)
        self.phone = self.clean_phone(self.phone)


# Автоматичний розподіл залів за жанрами (дані залів беруться з cinema_config.json)
GENRE_HALLS_MAP = {genre: Hall(*HALLS_BY_GENRE[genre.value]) for genre in MovieGenre}


# --- СУТНІСТЬ: Сеанс ---
class Screening:
    """Сеанс фільму в конкретну дату та час."""

    def __init__(self, screening_id: str, movie: Movie, start_time: datetime, base_price: float):
        self.screening_id = screening_id
        self.movie = movie
        self.start_time = start_time
        self.base_price = base_price

    # Магічний метод для порівняння та сортування сеансів за часом (Вимога ТЗ)
    def __lt__(self, other: "Screening") -> bool:
        if not isinstance(other, Screening):
            return NotImplemented
        return self.start_time < other.start_time

    def __eq__(self, other) -> bool:
        if not isinstance(other, Screening):
            return NotImplemented
        return (self.movie.hall.name, self.start_time) == (other.movie.hall.name, other.start_time)

    def __hash__(self) -> int:
        return hash((self.movie.hall.name, self.start_time))

    def __str__(self) -> str:
        time_str = self.start_time.strftime("%d.%m.%Y %H:%M")
        return (f"{time_str} | '{self.movie.title}' ({self.movie.hall.name}) | "
                f"{self.base_price:.0f} грн")


# 3. Базовий клас
class Ticket:
    """Звичайний квиток у кіно."""
    RECEIPT_TITLE = "🎬 CINEMA TICKET RECEIPT 🎬"
    CARD_ICON = "🎫"

    def __init__(self, screening: Screening, base_price: float, seat: str, viewer: Viewer,
                 status: TicketStatus = TicketStatus.BOOKED):
        self.__id = str(uuid.uuid4())[:8]
        self.screening = screening
        self.status = status
        self.seat = seat
        self.base_price = base_price
        self.viewer = viewer

    @property
    def ticket_id(self) -> str:
        return self.__id

    @property
    def base_price(self) -> float:
        return self.__base_price

    @base_price.setter
    def base_price(self, value: float) -> None:
        if not isinstance(value, (int, float)):
            raise ValueError("Базова ціна квитка повинна бути числом!")
        if value <= 0:
            raise ValueError("Базова ціна квитка повинна бути більшою за 0 грн!")
        self.__base_price = float(value)

    @property
    def seat(self) -> str:
        return self.__seat

    @seat.setter
    def seat(self, value: str) -> None:
        if not isinstance(value, str):
            raise ValueError("Номер місця повинен бути рядком!")
        cleaned_value = value.strip().upper()
        if not (any(c.isalpha() for c in cleaned_value) and any(c.isdigit() for c in cleaned_value)):
            raise ValueError("Невірний формат місця! Приклад правильного місця: 'A-12' або 'Б-5'.")
        self.__seat = cleaned_value

    # Поліморфний розрахунок ціни (ціна сеансу, нащадки змінюють її)
    def calculate_final_price(self) -> float:
        return self.base_price

    def get_type_label(self) -> str:
        return "Standard Ticket"

    # Магічні методи
    def __str__(self) -> str:
        time_str = self.screening.start_time.strftime("%d.%m.%Y %H:%M")
        return (f"Квиток [{self.ticket_id}] '{self.screening.movie.title}' ({time_str}), місце {self.seat} — "
                f"{self.calculate_final_price():.2f} UAH [{self.status.value}]")

    def __repr__(self) -> str:
        return (f"{type(self).__name__}(id='{self.ticket_id}', seat='{self.seat}', "
                f"price={self.calculate_final_price():.2f})")

    def __add__(self, other):
        if isinstance(other, Ticket):
            return self.calculate_final_price() + other.calculate_final_price()
        if isinstance(other, (int, float)):
            return self.calculate_final_price() + other
        return NotImplemented

    def __radd__(self, other):
        return self.__add__(other)

    def print_ticket_card(self) -> None:
        """Компактна картка квитка (4 рядки) для списків архіву, у стилі чека."""
        time_str = self.screening.start_time.strftime("%d.%m.%Y %H:%M")
        movie = self.screening.movie
        print("=" * 55)
        print(f" {self.CARD_ICON} [{self.ticket_id}] {movie.title} ({movie.genre.value})")
        print(f"    {time_str} | {movie.hall.name} | місце {self.seat}")
        print(f"    {self.viewer.full_name} | {self.get_type_label()}")
        print(f"    {self.calculate_final_price():.2f} грн | {self.status.value}")

    def print_ticket_stub(self) -> None:
        time_str = self.screening.start_time.strftime("%d.%m.%Y %H:%M")
        print("\n" + "=" * 55)
        print(self.RECEIPT_TITLE.center(55))
        print("=" * 55)
        print(f" Квиток для   : {self.viewer.full_name}")
        print(f" ID квитка    : {self.ticket_id}")
        print(f" Фільм        : {self.screening.movie.title} ({self.screening.movie.genre.value})")
        print(f" Дата і час   : {time_str}")
        print(f" Зал          : {self.screening.movie.hall.name}")
        print(f" Атмосфера    : {self.screening.movie.hall.vibe_description}")
        print(f" Місце        : {self.seat}")
        print(f" Тип квитка   : {self.get_type_label()}")
        print(f" Статус       : {self.status.value}")
        print(f" Фінальна ціна: {self.calculate_final_price():.2f} грн")
        print("=" * 55)


# 4. Класи-нащадки
class VIPTicket(Ticket):
    """VIP-квиток: націнка 50% та доступ до лаунж-зони."""
    RECEIPT_TITLE = "👑 VIP CINEMA TICKET RECEIPT 👑"
    CARD_ICON = "👑"

    def __init__(self, screening: Screening, base_price: float, seat: str, viewer: Viewer,
                 lounge_access: bool = True):
        super().__init__(screening, base_price, seat, viewer)
        self.lounge_access = lounge_access

    def calculate_final_price(self) -> float:
        # Ціна сеансу * націнка VIP
        return super().calculate_final_price() * VIP_MARKUP

    def get_type_label(self) -> str:
        return f"VIP Ticket (+ Lounge Access: {'Yes' if self.lounge_access else 'No'})"


class StudentTicket(Ticket):
    """Студентський квиток: знижка 30%."""
    RECEIPT_TITLE = "🎓 STUDENT CINEMA TICKET RECEIPT 🎓"
    CARD_ICON = "🎓"

    def __init__(self, screening: Screening, base_price: float, seat: str, viewer: Viewer,
                 student_card_id: str):
        super().__init__(screening, base_price, seat, viewer)
        self.student_card_id = student_card_id

    def calculate_final_price(self) -> float:
        # Ціна сеансу * студентська знижка
        return super().calculate_final_price() * STUDENT_DISCOUNT

    def get_type_label(self) -> str:
        return f"Student Ticket (ID: {self.student_card_id})"


# 5. Контекстний менеджер бронювання (Time-Out)
class TicketBookingContext:
    """Якщо оформлення квитка тривало довше за timeout_seconds, він отримує статус Expired."""

    def __init__(self, timeout_seconds: float):
        self.timeout_seconds = timeout_seconds
        self.start_time = 0.0
        self.ticket = None

    def __enter__(self):
        self.start_time = time_module.time()
        print(f"\n[⏱️ SYSTEM] Сесію бронювання розпочато. Ліміт часу: {self.timeout_seconds} сек.")
        return self

    def __exit__(self, exc_type, exc_val, traceback) -> bool:
        if self.ticket is None:
            return False
        elapsed_time = time_module.time() - self.start_time
        print(f"[⏱️ SYSTEM] Витрачено часу: {elapsed_time:.2f} сек.")
        if elapsed_time > self.timeout_seconds:
            self.ticket.status = TicketStatus.EXPIRED
            print("[❌] Час бронювання вичерпано! Статус квитка: Expired.")
        return False


# 5.1. Контекстний менеджер редагування фільму (транзакція з відкатом)
class MovieEditContext:
    """Редагування фільму як транзакція: якщо всередині блоку with виникла помилка,
    фільм повертається до стану, який був до початку редагування."""

    def __init__(self, movie: Movie):
        self.movie = movie
        self._snapshot: dict = {}

    def __enter__(self) -> Movie:
        self._snapshot = dict(self.movie.__dict__)  # копія початкового стану
        return self.movie

    def __exit__(self, exc_type, exc_val, traceback) -> bool:
        if exc_type is not None:
            self.movie.__dict__.clear()
            self.movie.__dict__.update(self._snapshot)
            print(f"[↩️ ВІДКАТ] Помилку виявлено, зміни скасовано: «{self.movie.title}» залишився без змін.")
        return False  # виняток не гасимо: його покаже меню


# 6. Функтор (бізнес-логіка зі станом)
class TicketPricingFunctor:
    """Нараховує сервісний збір до квитка та запам'ятовує, скільки зборів уже стягнуто."""

    def __init__(self, fee_rate: float):
        self.fee_rate = fee_rate
        self.calls_count = 0
        self.total_fees = 0.0

    def __call__(self, ticket: Ticket) -> float:
        fee = ticket.calculate_final_price() * self.fee_rate
        self.calls_count += 1
        self.total_fees += fee
        return ticket + fee
