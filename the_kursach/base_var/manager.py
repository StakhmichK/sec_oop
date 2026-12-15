"""Менеджер кінотеатру: журнал квитків, розклад, генератор вільних місць."""
import re
import string
from datetime import date, datetime
from itertools import islice
from typing import Optional

from config import SEATS_PER_ROW, SERVICE_FEE_RATE
from iterators import PaidTicketIterator
from models import (GENRE_HALLS_MAP, Movie, MovieGenre, Screening, Ticket,
                    TicketPricingFunctor, TicketStatus)


def normalize_title(title: str) -> str:
    """Для порівняння назв: без зайвих пробілів і без урахування регістру."""
    return " ".join(title.split()).casefold()


def title_words(text: str) -> list[str]:
    """Слова тексту без розділових знаків і без урахування регістру."""
    return re.findall(r"\w+", text.casefold())


def words_match(query_word: str, title_word: str) -> bool:
    """Слова збігаються, якщо мають спільний початок (кінцівки можуть відрізнятися):
    «месники» ~ «месники», «думу» ~ «дума», «різдво» ~ «різдва»."""
    common = 0
    for a, b in zip(query_word, title_word):
        if a != b:
            break
        common += 1
    return common >= max(3, min(len(query_word), len(title_word)) - 2)


def hall_layout(capacity: int, seats_per_row: int = SEATS_PER_ROW) -> tuple[int, int]:
    """Повертає (кількість рядів, місць у ряду) для залу."""
    return capacity // seats_per_row, seats_per_row


# Варіанти сортування архіву: ключ -> (підпис, функція ключа, за спаданням?)
TICKET_SORTS = {
    "price_desc": ("Ціна: від найдорожчих", lambda t: t.calculate_final_price(), True),
    "price_asc": ("Ціна: від найдешевших", lambda t: t.calculate_final_price(), False),
    "date": ("Дата сеансу", lambda t: t.screening.start_time, False),
    "viewer": ("Ім'я глядача (за алфавітом)", lambda t: t.viewer.full_name.casefold(), False),
}


# 8. Клас-менеджер (Композиція)
class CinemaManager:
    """Журнал квитків і сеансів кінотеатру.

    Зберігає квитки, віддає оплачені ітератором, розклад сеансів за часом,
    генератор вільних місць, пошук фільмів і перевірку зайнятості залу.
    Містить функтор нарахування сервісного збору.
    """

    def __init__(self):
        self.__tickets: list[Ticket] = []
        self.__movies: list[Movie] = []  # каталог фільмів, який наповнює адмін
        self.pricing_functor = TicketPricingFunctor(SERVICE_FEE_RATE)

    def add_ticket(self, ticket: Ticket) -> None:
        self.__tickets.append(ticket)

    def __len__(self) -> int:
        return len(self.__tickets)

    def __iter__(self):
        """Усі записи від найдорожчих до найдешевших."""
        return iter(sorted(self.__tickets, key=lambda ticket: ticket.calculate_final_price(), reverse=True))

    def get_paid_tickets(self) -> PaidTicketIterator:
        return PaidTicketIterator(list(self))

    def get_screenings(self, title: Optional[str] = None) -> list[Screening]:
        """Унікальні сеанси, відсортовані за часом. Якщо задано title, фільтр за назвою фільму."""
        screenings = sorted({ticket.screening for ticket in self.__tickets})
        if title:
            screenings = [s for s in screenings if title.lower() in s.movie.title.lower()]
        return screenings

    def get_movie_titles(self) -> list[str]:
        return sorted({ticket.screening.movie.title for ticket in self.__tickets})

    # --- Каталог фільмів ---
    def init_catalog(self) -> None:
        """Для баз, збережених до появи каталогу: створює порожній каталог."""
        if not hasattr(self, "_CinemaManager__movies"):
            self.__movies = []

    def add_movie(self, movie: Movie) -> None:
        if self.find_movie(movie.title) is not None:
            raise ValueError(f"Фільм «{movie.title}» уже є в каталозі!")
        self.__movies.append(movie)

    def find_movie(self, title: str) -> Optional[Movie]:
        """Шукає фільм у каталозі за назвою (без урахування регістру й зайвих пробілів)."""
        key = normalize_title(title)
        for movie in self.__movies:
            if normalize_title(movie.title) == key:
                return movie
        return None

    def search_movies(self, query: str) -> list[Movie]:
        """Фільми каталогу, у назві яких є хоча б одне слово запиту.
        Спершу ті, де збіглося більше слів. Слова коротші за 3 літери ігноруються."""
        words = [w for w in title_words(query) if len(w) >= 3]
        scored = []
        for movie in self.__movies:
            movie_words = title_words(movie.title)
            hits = sum(1 for w in words if any(words_match(w, t) for t in movie_words))
            if hits:
                scored.append((hits, movie))
        scored.sort(key=lambda pair: (-pair[0], pair[1].title.casefold()))
        return [movie for _, movie in scored]

    def has_tickets_for(self, movie: Movie) -> bool:
        """Чи є в журналі квитки (будь-якого статусу) на цей фільм."""
        key = normalize_title(movie.title)
        return any(normalize_title(t.screening.movie.title) == key for t in self.__tickets)

    def change_genre(self, movie: Movie, genre: MovieGenre) -> None:
        """Змінює жанр (а разом із ним зал). Якщо на фільм уже є квитки, зал міняти не можна."""
        if genre == movie.genre:
            return
        if self.has_tickets_for(movie):
            raise ValueError("Жанр змінити не можна: на цей фільм уже є квитки "
                             "(змінився б зал, і карти залу не збігалися б із проданими місцями).")
        movie.genre = genre
        movie.hall = GENRE_HALLS_MAP[genre]

    def rename_movie(self, movie: Movie, new_title: str) -> None:
        """Перейменовує фільм; назва не має збігатися з іншим фільмом каталогу."""
        clean = " ".join(new_title.split())
        other = self.find_movie(clean)
        if other is not None and other is not movie:
            raise ValueError(f"Фільм «{other.title}» уже є в каталозі!")
        movie.set_title(clean)

    # --- Архів: підсумки, фільтрація, сортування ---
    def count_by_status(self) -> dict:
        counts = {status: 0 for status in TicketStatus}
        for ticket in self.__tickets:
            counts[ticket.status] += 1
        return counts

    def filter_tickets(self, status=None, ticket_type=None, date_from=None, date_to=None,
                       viewer=None, sort_by: str = "price_desc") -> list[Ticket]:
        """Квитки журналу за умовами (умови поєднуються через «і»). None = умова не задана.
        status: TicketStatus; ticket_type: Ticket / VIPTicket / StudentTicket;
        date_from, date_to: межі за датою сеансу; viewer: частина імені глядача."""
        needle = (viewer or "").casefold().strip()
        found = []
        for ticket in self.__tickets:
            day = ticket.screening.start_time.date()
            if status is not None and ticket.status != status:
                continue
            if ticket_type is not None and type(ticket) is not ticket_type:
                continue
            if date_from is not None and day < date_from:
                continue
            if date_to is not None and day > date_to:
                continue
            if needle and needle not in ticket.viewer.full_name.casefold():
                continue
            found.append(ticket)
        _, key, descending = TICKET_SORTS[sort_by]
        return sorted(found, key=key, reverse=descending)

    def get_statistics(self) -> dict:
        """Зведена аналітика журналу: статуси, дохід, збір, розподіли за фільмами та типами."""
        tickets = list(self.__tickets)
        paid = list(PaidTicketIterator(tickets))
        revenue = float(sum(paid))  # сума оплачених квитків (працює завдяки __radd__)
        by_movie: dict = {}
        by_type: dict = {}
        for ticket in paid:
            title = ticket.screening.movie.title
            entry = by_movie.setdefault(title, [0.0, 0])
            entry[0] += ticket.calculate_final_price()
            entry[1] += 1
            by_type[type(ticket)] = by_type.get(type(ticket), 0) + 1
        return {
            "total": len(tickets),
            "by_status": self.count_by_status(),
            "paid_count": len(paid),
            "revenue": revenue,
            "fees": revenue * self.pricing_functor.fee_rate,
            "average": revenue / len(paid) if paid else 0.0,
            "by_movie": sorted(by_movie.items(), key=lambda item: item[1][0], reverse=True),
            "by_type": by_type,
        }

    def get_catalog(self) -> list[Movie]:
        """Усі фільми каталогу: спершу чинні (найближчі до завершення першими), потім решта."""
        return sorted(
            self.__movies,
            key=lambda movie: (not movie.is_available(), movie.effective_end or date.max),
        )

    def get_active_movies(self) -> list[Movie]:
        """Фільми, які клієнт зараз може замовляти."""
        return [movie for movie in self.get_catalog() if movie.is_available()]

    def generate_free_seats(self, screening: Screening):
        """Генератор: по одному віддає вільні місця сеансу (A-1, A-2, ...)."""
        taken = {
            ticket.seat for ticket in self.__tickets
            if ticket.screening == screening
            and ticket.status == TicketStatus.PAID
        }
        rows_count, seats_per_row = hall_layout(screening.movie.hall.capacity)
        for r in range(rows_count):
            for num in range(1, seats_per_row + 1):
                seat = f"{string.ascii_uppercase[r]}-{num}"
                if seat not in taken:
                    yield seat

    def is_slot_taken(self, hall_name: str, start_time: datetime, title: str) -> bool:
        """True, якщо в цьому залі в цей час уже є оплачені квитки на ІНШИЙ фільм."""
        key = normalize_title(title)
        for ticket in self.__tickets:
            s = ticket.screening
            if (ticket.status == TicketStatus.PAID
                    and s.movie.hall.name == hall_name
                    and s.start_time == start_time
                    and normalize_title(s.movie.title) != key):
                return True
        return False

    def generate_tickets_by_pages(self, page_size: int = 3, tickets=None):
        """Генератор: видає квитки сторінками, не будуючи список сторінок наперед.
        Без аргументу tickets віддає оплачені квитки (від найдорожчих)."""
        if page_size <= 0:
            raise ValueError("Розмір сторінки повинен бути більшим за 0!")
        source = self.get_paid_tickets() if tickets is None else iter(tickets)
        while True:
            page = list(islice(source, page_size))
            if not page:
                return
            yield page

    def show_sorted_archive(self) -> None:
        print("\n" + "#" * 55)
        print("ARCHIVE: PAID TICKETS (HIGH -> LOW)".center(55))
        print("#" * 55)
        if not self:
            print("Журнал порожній. Ще не було жодної спроби бронювання.")
            return
        paid_count = 0
        for ticket in self.get_paid_tickets():
            paid_count += 1
            ticket.print_ticket_stub()
        print(f"\n[ІТЕРАТОР] Записів у журналі: {len(self)}, з них оплачених: {paid_count}")
        print(f"[ФУНКТОР] Зборів нараховано: {self.pricing_functor.calls_count} разів, "
              f"разом {self.pricing_functor.total_fees:.2f} UAH")
