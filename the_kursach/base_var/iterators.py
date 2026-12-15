"""Кастомні ітератори: оплачені квитки та актуальні часові слоти."""
from datetime import date, datetime

from config import TimeSlot
from models import Ticket, TicketStatus


# Кастомний ітератор (фільтрація за статусом)
class PaidTicketIterator:
    """Пропускає всі квитки, крім оплачених."""

    def __init__(self, tickets: list[Ticket]):
        self._tickets = tickets
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self) -> Ticket:
        while self._index < len(self._tickets):
            ticket = self._tickets[self._index]
            self._index += 1
            if ticket.status == TicketStatus.PAID:
                return ticket
        raise StopIteration


# Кастомний ітератор актуальних сеансів за часом та датою
class AvailableScreeningsIterator:
    """Лінивий ітератор: по одному віддає слоти, що ще не минули для обраної дати."""

    def __init__(self, slots_map: dict, chosen_date: date):
        self._slots = iter(slots_map.items())
        self._chosen_date = chosen_date
        self._now = datetime.now()

    def __iter__(self):
        return self

    def __next__(self) -> TimeSlot:
        # Минула дата: слотів немає взагалі
        if self._chosen_date < self._now.date():
            raise StopIteration
        is_today = self._chosen_date == self._now.date()
        for key, (slot_time, price) in self._slots:
            if is_today and slot_time <= self._now.time():
                continue  # слот сьогодні вже минув
            label = f"[{key}] {slot_time:%H:%M} — {price} грн"
            return TimeSlot(key, slot_time, price, label)
        raise StopIteration
