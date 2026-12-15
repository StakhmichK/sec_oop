"""Виведення: карта залу, зведений чек і CSV-звіт доходів."""
import csv
import os
import string
from datetime import datetime

from config import CSV_REPORT_PATH, REPORTS_DIR
from manager import CinemaManager, hall_layout
from models import Screening, StudentTicket, Ticket, TicketStatus, VIPTicket


def print_hall_map(screening: Screening, manager: CinemaManager) -> None:
    """Малює візуальну схему залу в терміналі з позначенням зайнятих місць [X]."""
    capacity = screening.movie.hall.capacity
    rows_count, seats_per_row = hall_layout(capacity)

    # Беремо вільні місця з генератора
    free_seats = set(manager.generate_free_seats(screening))

    print("\n" + "=== Е К Р А Н ===".center(seats_per_row * 4 + 4))
    print(("-" * (seats_per_row * 4)).center(seats_per_row * 4 + 4))

    alphabet = string.ascii_uppercase
    for r in range(rows_count):
        row_letter = alphabet[r]
        row_cells = []
        for num in range(1, seats_per_row + 1):
            seat_code = f"{row_letter}-{num}"
            if seat_code in free_seats:
                row_cells.append("[ ]")
            else:
                row_cells.append("[X]")
        print(f"{row_letter}  " + " ".join(row_cells))

    # Підпис номерів місць знизу
    col_numbers = "   " + " ".join(f"{n:^3}" for n in range(1, seats_per_row + 1))
    print(col_numbers)
    print(f"\nВільних місць: {len(free_seats)} із {capacity} | [ ] - вільно, [X] - зайнято")


def print_batch_receipt(screening: Screening, tickets: list[Ticket], total_due: float) -> None:
    subtotal = sum(tickets)
    time_str = screening.start_time.strftime("%d.%m.%Y %H:%M")
    primary_viewer = tickets[0].viewer

    print("\n" + "=" * 55)
    print("🎬 ФІНАЛЬНИЙ ЗВЕДЕНИЙ ЧЕК ЗАМОВЛЕННЯ 🎬".center(55))
    print("=" * 55)
    print(f" Замовник : {primary_viewer.full_name}")
    print(f" Фільм    : {screening.movie.title} ({screening.movie.genre.value})")
    print(f" Сеанс    : {time_str}")
    print(f" Зал      : {screening.movie.hall.name}")
    print("-" * 55)
    for ticket in tickets:
        print(f" > Місце {ticket.seat} | {ticket.get_type_label()} — {ticket.calculate_final_price():.2f} UAH")
    print("-" * 55)
    print(f" Сума квитків                     : {subtotal:.2f} UAH")
    print(f" Сервісний збір                   : {total_due - subtotal:.2f} UAH")
    print(f" ЗАГАЛЬНА СУМА ДО СПЛАТИ          : {total_due:.2f} UAH")
    print(f" Замовлення надіслано на номер    : {primary_viewer.phone}")
    print("=" * 55)


def export_revenue_csv(manager: CinemaManager) -> None:
    """Формує зведену матрицю доходів і відвідуваності (Дні x Фільми) у CSV."""
    paid_tickets = list(manager.get_paid_tickets())
    if not paid_tickets:
        print("\n[⚠️ CSV] Немає оплачених квитків для формування звіту.")
        return

    os.makedirs(REPORTS_DIR, exist_ok=True)

    # Збираємо унікальні фільми (алфавітно) та унікальні дати (хронологічно)
    movies = sorted({ticket.screening.movie.title for ticket in paid_tickets})
    dates = sorted({ticket.screening.start_time.date() for ticket in paid_tickets})

    # Словник для накопичення: (дата, назва_фільму) -> [сума_грн, кількість_квитків]
    stats = {}
    for ticket in paid_tickets:
        day = ticket.screening.start_time.date()
        title = ticket.screening.movie.title
        if (day, title) not in stats:
            stats[(day, title)] = [0.0, 0]
        stats[(day, title)][0] += ticket.calculate_final_price()
        stats[(day, title)][1] += 1

    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    # utf-8-sig, щоб Excel правильно прочитав кирилицю. Роздільник ","
    try:
        with open(CSV_REPORT_PATH, mode="w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, delimiter=",")

            # Рядок 1: Шапка звіту з часом оновлення
            writer.writerow([f"Доходи за фільмами (оновлено: {now_str})"])
            # Рядок 2: Заголовки стовпців
            header = ["Дні \\ Фільми"] + movies + ["Загальний дохід за день"]
            writer.writerow(header)
            # Накопичувачі для нижнього рядка "Загальний дохід"
            movie_totals = {title: [0.0, 0] for title in movies}
            grand_total_revenue = 0.0
            grand_total_tickets = 0
            # Рядки по кожній даті
            for day in dates:
                row = [day.strftime("%d.%m.%Y")]
                day_revenue = 0.0
                day_tickets = 0

                for title in movies:
                    rev, count = stats.get((day, title), (0.0, 0))
                    if count > 0:
                        row.append(f"{rev:.2f} грн ({count} кв.)")
                    else:
                        row.append("0.00 грн (0 кв.)")

                    day_revenue += rev
                    day_tickets += count
                    movie_totals[title][0] += rev
                    movie_totals[title][1] += count

                row.append(f"{day_revenue:.2f} грн ({day_tickets} кв.)")
                grand_total_revenue += day_revenue
                grand_total_tickets += day_tickets
                writer.writerow(row)
            # Нижній підсумковий рядок по всіх стовпцях
            footer = ["Загальний дохід"]
            for title in movies:
                m_rev, m_cnt = movie_totals[title]
                footer.append(f"{m_rev:.2f} грн ({m_cnt} кв.)")
            footer.append(f"{grand_total_revenue:.2f} грн ({grand_total_tickets} кв.)")
            writer.writerow(footer)
    except PermissionError:
        print("\n[❌ ПОМИЛКА] Файл звіту зараз відкритий в Excel! Закрийте його та спробуйте ще раз.")
        return

    print("\n[📊 CSV] Звіт успішно сформовано та збережено у файл:")
    print(f"         {CSV_REPORT_PATH}")


# --- Аналітика: екран статистики кінотеатру ---
TYPE_NAMES = {Ticket: "Звичайні", VIPTicket: "VIP", StudentTicket: "Студентські"}
STATUS_ORDER = [TicketStatus.PAID, TicketStatus.CANCELLED, TicketStatus.EXPIRED]


def percent(part: float, whole: float) -> float:
    return part / whole * 100 if whole else 0.0


def bar(part: float, whole: float, width: int = 20) -> str:
    filled = round(percent(part, whole) / 100 * width)
    return "█" * filled + "░" * (width - filled)


def print_statistics_header(stats: dict) -> None:
    """Шапка екрана та базова статистика."""
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    print("\n" + "=" * 55)
    print("СТАТИСТИКА КІНОТЕАТРУ CINECORE".center(55))
    print(f"станом на {now_str}".center(55))
    print("=" * 55)
    print(" БАЗОВА СТАТИСТИКА")
    print(f"  Усього записів у журналі : {stats['total']}")
    print(f"  Оплачених квитків        : {stats['paid_count']}")
    print(f"  Дохід від квитків        : {stats['revenue']:.2f} грн")
    print(f"  Збір з оплачених квитків : {stats['fees']:.2f} грн")
    print(f"  Середній чек             : {stats['average']:.2f} грн")
    if stats["by_movie"]:
        title, (_, count) = max(stats["by_movie"], key=lambda item: item[1][1])
        print(f"  Найпопулярніший фільм    : {title} ({count} кв.)")


def print_movie_revenue(stats: dict) -> None:
    print("\n" + "-" * 55)
    print(" ДОХОДИ ЗА ФІЛЬМАМИ (від найприбутковіших)")
    print("-" * 55)
    if not stats["by_movie"]:
        print(" Оплачених квитків поки немає.")
        return
    for place, (title, (revenue, count)) in enumerate(stats["by_movie"], 1):
        share = percent(revenue, stats["revenue"])
        print(f" {place:>2}. {title}")
        print(f"     {revenue:.2f} грн | {count} кв. | {share:.1f}% доходу")


def print_distribution(stats: dict) -> None:
    print("\n" + "-" * 55)
    print(" РОЗПОДІЛ КВИТКІВ ЗА СТАТУСОМ")
    print("-" * 55)
    for status in STATUS_ORDER:
        count = stats["by_status"].get(status, 0)
        print(f" {status.value:<14}{bar(count, stats['total'])} {count:>4} ({percent(count, stats['total']):.1f}%)")
    print("\n РОЗПОДІЛ ОПЛАЧЕНИХ ЗА ТИПОМ КВИТКА")
    print("-" * 55)
    paid = stats["paid_count"]
    for ticket_class, name in TYPE_NAMES.items():
        count = stats["by_type"].get(ticket_class, 0)
        print(f" {name:<14}{bar(count, paid)} {count:>4} ({percent(count, paid):.1f}%)")


def print_loss_rate(stats: dict) -> None:
    print("\n" + "-" * 55)
    print(" ВІДСОТОК СКАСУВАНЬ І ПРОСТРОЧЕНЬ")
    print("-" * 55)
    total = stats["total"]
    cancelled = stats["by_status"].get(TicketStatus.CANCELLED, 0)
    expired = stats["by_status"].get(TicketStatus.EXPIRED, 0)
    print(f" Скасовано            : {cancelled} з {total} ({percent(cancelled, total):.1f}%)")
    print(f" Прострочено (Expired): {expired} з {total} ({percent(expired, total):.1f}%)")
    print(f" Разом не дійшли до оплати: {cancelled + expired} ({percent(cancelled + expired, total):.1f}%)")
