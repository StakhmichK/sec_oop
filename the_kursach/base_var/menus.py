"""Консольний інтерфейс: меню клієнта й адміністратора."""
import getpass
from datetime import date, datetime
from typing import Optional

from config import (ADMIN_MOVIES_PER_PAGE, ADMIN_PASSWORD, ADMIN_USERNAME,
                    BOOKING_TIMEOUT_SEC, MAX_SEARCH_RESULTS, MOVIE_MAX_RUN_DAYS,
                    MOVIES_PER_PAGE, TIME_SLOTS_MAP, TimeSlot, YES_ANSWERS)
from iterators import AvailableScreeningsIterator, PaidTicketIterator
from manager import TICKET_SORTS, CinemaManager
from models import (GENRE_HALLS_MAP, Movie, MovieEditContext, MovieGenre, Screening,
                    StudentTicket, Ticket, TicketBookingContext, TicketStatus, Viewer,
                    VIPTicket)
from reports import (export_revenue_csv, print_batch_receipt, print_distribution, print_hall_map,
                     print_loss_rate, print_movie_revenue, print_statistics_header)
from storage import save_manager


# --- Допоміжні функції CLI ---
def ask_yes(prompt: str) -> bool:
    return input(prompt).strip().lower() in YES_ANSWERS


def pause() -> None:
    input("\nНатисніть Enter, щоб продовжити...")


# --- Сторінки: W — наступна, S — попередня (ц/і — ті самі клавіші в українській розкладці) ---
NEXT_PAGE_KEYS = ("w", "ц")
PREV_PAGE_KEYS = ("s", "і")


def count_pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size


def page_hints(page: int, pages: int) -> list[str]:
    """Підказки про клавіші сторінок, які зараз доступні."""
    hints = []
    if page < pages - 1:
        hints.append("[W] наступна сторінка")
    if page > 0:
        hints.append("[S] попередня сторінка")
    return hints


def turn_page(answer: str, page: int, pages: int) -> Optional[int]:
    """Нова сторінка, якщо введено W/S і така сторінка існує, інакше None."""
    if answer in NEXT_PAGE_KEYS and page < pages - 1:
        return page + 1
    if answer in PREV_PAGE_KEYS and page > 0:
        return page - 1
    return None


def parse_date(text: str) -> date:
    """Перетворює рядок ДД.ММ.РРРР на дату або кидає зрозумілу помилку."""
    try:
        return datetime.strptime(text.strip(), "%d.%m.%Y").date()
    except ValueError:
        raise ValueError("Некоректна дата! Введіть дійсну дату у форматі ДД.ММ.РРРР (наприклад, 12.12.2026).")


# --- Адміністратор ---
def check_admin_auth() -> bool:
    """Проста автентифікація адміністратора за логіном і паролем."""
    print("\n=== ВХІД ДО СИСТЕМИ АДМІНІСТРАЦІЇ ===")
    entered_user = input("Введіть логін адміна: ").strip()
    entered_pass = getpass.getpass("Введіть пароль: ").strip()

    if entered_user == ADMIN_USERNAME and entered_pass == ADMIN_PASSWORD:
        print("[🔐 SUCCESS] Вітаємо, пане адміністраторе!")
        return True
    print("[❌ ПОМИЛКА] Невірний логін або пароль! Доступ заборонено.")
    return False


# Підпункти фільтрів архіву: (підпис, значення)
STATUS_OPTIONS = [("Оплачені", TicketStatus.PAID),
                  ("Скасовані", TicketStatus.CANCELLED),
                  ("Прострочені (Expired)", TicketStatus.EXPIRED)]
TYPE_OPTIONS = [("Звичайні", Ticket), ("VIP", VIPTicket), ("Студентські", StudentTicket)]
SORT_OPTIONS = [(label, key) for key, (label, _, _) in TICKET_SORTS.items()]


def pick_option(title: str, options: list, current):
    """Показує підпункти ([0] = усі), повертає вибране значення або current при помилці."""
    print(f"\n{title}")
    print("[0] Усі")
    for number, (label, _) in enumerate(options, 1):
        print(f"[{number}] {label}")
    answer = input("Оберіть: ").strip()
    if answer == "0":
        return None
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1][1]
    print("[ПОМИЛКА] Невірний вибір, умову не змінено.")
    return current


def read_optional_date(prompt: str) -> Optional[date]:
    text = input(prompt).strip()
    return parse_date(text) if text else None


def label_of(options: list, value, default: str) -> str:
    return next((label for label, option in options if option == value), default)


def describe_filters(f: dict) -> str:
    if f["date_from"] or f["date_to"]:
        start = f["date_from"].strftime("%d.%m.%Y") if f["date_from"] else "..."
        end = f["date_to"].strftime("%d.%m.%Y") if f["date_to"] else "..."
        dates = f"{start} - {end}"
    else:
        dates = "будь-яка"
    return (f"статус: {label_of(STATUS_OPTIONS, f['status'], 'усі')} | "
            f"тип: {label_of(TYPE_OPTIONS, f['ticket_type'], 'усі')} | "
            f"дата сеансу: {dates} | глядач: {f['viewer'] or 'будь-який'} | "
            f"сортування: {TICKET_SORTS[f['sort_by']][0]}")


def show_ticket_list(manager: CinemaManager, tickets: list, page_size: int = 5) -> None:
    """Показує квитки сторінками (генератор) у вигляді карток, підсумок рахує ітератор."""
    if not tickets:
        print("\nЗа цими умовами квитків не знайдено.")
        return
    total_pages = (len(tickets) + page_size - 1) // page_size
    print(f"\nЗнайдено квитків: {len(tickets)}")
    for number, page in enumerate(manager.generate_tickets_by_pages(page_size, tickets), 1):
        print(f"\n--- Сторінка {number} з {total_pages} ---")
        for ticket in page:
            ticket.print_ticket_card()
        print("=" * 55)
        if number < total_pages and not ask_yes("\nПоказати наступну сторінку? (так/ні): "):
            break
    paid_total = sum(PaidTicketIterator(tickets))  # ітератор + __radd__
    print(f"\nСума оплачених серед знайдених: {paid_total:.2f} UAH")


def admin_ticket_filter(manager: CinemaManager) -> None:
    """Екран «Фільтр і сортування архіву»: умови поєднуються, результат за кнопкою [7]."""
    fresh = {"status": None, "ticket_type": None, "date_from": None, "date_to": None,
             "viewer": "", "sort_by": "price_desc"}
    f = dict(fresh)
    while True:
        print("\n" + "=" * 60)
        print("ФІЛЬТР І СОРТУВАННЯ АРХІВУ".center(60))
        print("=" * 60)
        print("Умови зараз: " + describe_filters(f))
        print("[1] Статус квитка")
        print("[2] Тип квитка")
        print("[3] Дата сеансу (від - до)")
        print("[4] Глядач (частина імені чи прізвища)")
        print("[5] Сортування")
        print("[6] Скинути всі умови")
        print("[7] Показати результат")
        print("[0] Назад")
        choice = input("Оберіть дію [0-7]: ").strip()

        if choice == "1":
            f["status"] = pick_option("Статус квитка:", STATUS_OPTIONS, f["status"])
        elif choice == "2":
            f["ticket_type"] = pick_option("Тип квитка:", TYPE_OPTIONS, f["ticket_type"])
        elif choice == "3":
            try:
                start = read_optional_date("Дата сеансу від (ДД.ММ.РРРР, Enter — без межі): ")
                end = read_optional_date("Дата сеансу до   (ДД.ММ.РРРР, Enter — без межі): ")
                if start and end and start > end:
                    raise ValueError("Початкова дата не може бути пізнішою за кінцеву!")
            except ValueError as e:
                print(f"\n[ПОМИЛКА] {e}")
                continue
            f["date_from"], f["date_to"] = start, end
        elif choice == "4":
            f["viewer"] = input("Частина імені чи прізвища (Enter — будь-який): ").strip()
        elif choice == "5":
            f["sort_by"] = pick_option("Сортувати:", SORT_OPTIONS, f["sort_by"]) or "price_desc"
        elif choice == "6":
            f = dict(fresh)
        elif choice == "7":
            show_ticket_list(manager, manager.filter_tickets(**f))
            pause()
        elif choice == "0":
            return
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 0 до 7.")


def admin_archive_menu(manager: CinemaManager) -> None:
    """Підменю архіву: увесь архів і фільтр із сортуванням (сторінками, карточками)."""
    while True:
        print("\n" + "#" * 45)
        print("АРХІВ КВИТКІВ (АДМІН-ПАНЕЛЬ)".center(45))
        print("#" * 45)
        print("[1] Увесь архів (усі статуси)")
        print("[2] Фільтр і сортування")
        print("[3] Повернутися назад в адмін-панель")

        sub_choice = input("Оберіть дію [1-3]: ").strip()

        if sub_choice == "1":
            if len(manager) == 0:
                print("\nЖурнал порожній. Ще не було жодної спроби бронювання.")
            else:
                counts = manager.count_by_status()
                summary = ", ".join(f"{label}: {counts[status]}" for label, status in STATUS_OPTIONS)
                print(f"\nУсього записів: {len(manager)} ({summary})")
                show_ticket_list(manager, manager.filter_tickets())
            pause()
        elif sub_choice == "2":
            admin_ticket_filter(manager)
        elif sub_choice == "3":
            break  # Вихід на один крок назад (в адмін-панель)
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 3.")


def show_ticket_pages(manager: CinemaManager) -> None:
    page_size = int(input("Введіть розмір сторінки (квитків на сторінку): "))
    page_number = 0
    for page in manager.generate_tickets_by_pages(page_size):
        page_number += 1
        print(f"\n--- Сторінка {page_number} ---")
        for ticket in page:
            print(f"  > {ticket}")
        if not ask_yes("\nПоказати наступну сторінку? (так/ні): "):
            return
    if page_number == 0:
        print("\nОплачених квитків поки немає.")
    else:
        print("\nЦе була остання сторінка.")


def show_screenings(manager: CinemaManager) -> None:
    titles = manager.get_movie_titles()
    if not titles:
        print("\nСеансів поки немає.")
        return
    print("\nФільми в журналі: " + ", ".join(titles))
    query = input("На який фільм показати сеанси? (частина назви, Enter = усі): ").strip()
    screenings = manager.get_screenings(query)
    if not screenings:
        print(f"\nСеансів для '{query}' не знайдено.")
    for s in screenings:
        print(f"  > {s}")


# --- Адміністратор: каталог фільмів ---
def admin_add_movie(manager: CinemaManager) -> None:
    print("\n=== Додати фільм у каталог ===")
    title = " ".join(input("Назва фільму: ").split())
    if not title:
        raise ValueError("Назва фільму не може бути порожньою!")

    existing = manager.find_movie(title)
    if existing is not None:
        print(f"\nФільм «{existing.title}» уже є в каталозі (статус: {existing.status_label()}).")
        print("Щоб повернути його в прокат чи змінити дату, відкрийте його у списку фільмів.")
        return

    genres = list(MovieGenre)
    print("Виберіть жанр:")
    for i, g in enumerate(genres, 1):
        print(f"[{i}] {g.value}")
    choice = input(f"Оберіть жанр [1-{len(genres)}]: ").strip()
    if not (choice.isdigit() and 1 <= int(choice) <= len(genres)):
        raise ValueError("Невірний вибір жанру!")
    genre = genres[int(choice) - 1]

    hall = GENRE_HALLS_MAP[genre]
    print(f"\n[АВТО-РОЗПОДІЛ] Фільм закріплено за залом: {hall.name}")
    print(f"Вайб залу: \"{hall.vibe_description}\"")

    try:
        duration = int(input("Введіть тривалість фільму (хв): "))
    except ValueError:
        raise ValueError("Тривалість має бути цілим числом хвилин!")

    today = date.today()
    end_date = parse_date(input("Показ до (ДД.ММ.РРРР, включно): "))
    if end_date < today:
        raise ValueError("Дата завершення прокату не може бути в минулому!")

    movie = Movie(title, genre, duration, hall, end_date, True, today)
    manager.add_movie(movie)
    save_manager(manager)
    print(f"\n[✅ КАТАЛОГ] Фільм «{movie.title}» додано. У прокаті до {movie.run_until_text()}.")
    if movie.effective_end < end_date:
        print(f"[ℹ️] Максимальний термін прокату {MOVIE_MAX_RUN_DAYS} днів, тому дату скорочено.")


def admin_edit_movie(manager: CinemaManager, movie: Movie) -> None:
    """Редагування даних фільму однією транзакцією: при помилці всі зміни скасовуються."""
    print(f"\n=== Редагування «{movie.title}» ===")
    print("Enter — залишити поточне значення. Якщо хоч одне значення некоректне, усі зміни буде скасовано.")
    try:
        with MovieEditContext(movie):
            # 1. Жанр (разом із ним змінюється зал)
            genres = list(MovieGenre)
            print(f"\nПоточний жанр: {movie.genre.value}")
            for number, genre in enumerate(genres, 1):
                print(f"[{number}] {genre.value}")
            answer = input(f"Новий жанр [1-{len(genres)}] (Enter — без змін): ").strip()
            if answer:
                if not (answer.isdigit() and 1 <= int(answer) <= len(genres)):
                    raise ValueError("Невірний вибір жанру!")
                manager.change_genre(movie, genres[int(answer) - 1])

            # 2. Назва
            answer = input(f"Нова назва [{movie.title}]: ")
            if answer.strip():
                manager.rename_movie(movie, answer)

            # 3. Тривалість
            answer = input(f"Нова тривалість у хвилинах [{movie.duration_min}]: ").strip()
            if answer:
                try:
                    minutes = int(answer)
                except ValueError:
                    raise ValueError("Тривалість має бути цілим числом хвилин!")
                movie.set_duration(minutes)

            # 4. Дата завершення прокату
            answer = input(f"Нова дата показу до [{movie.run_until_text()}] (ДД.ММ.РРРР): ").strip()
            if answer:
                movie.set_end_date(parse_date(answer))
    except ValueError as e:
        print(f"\n[ПОМИЛКА] {e}")
        return

    save_manager(manager)
    print(f"\n[✅] Зміни збережено: «{movie.title}» | {movie.genre.value} | {movie.duration_min} хв | "
          f"{movie.hall.name} | у прокаті до {movie.run_until_text()}.")


def admin_manage_movie(manager: CinemaManager, movie: Movie) -> None:
    """Деактивація/активація фільму та зміна дати «показ до»."""
    while True:
        print(f"\n--- «{movie.title}» | {movie.status_label()} | у прокаті до {movie.run_until_text()} ---")
        print(f"[1] {'Деактивувати' if movie.is_active else 'Активувати'}")
        print("[2] Змінити дату показу до")
        print("[3] Редагувати дані фільму")
        print("[4] Назад до списку")
        choice = input("Оберіть дію [1-4]: ").strip()

        if choice == "1":
            movie.is_active = not movie.is_active
            save_manager(manager)
            if movie.is_active:
                print(f"\n[✅] «{movie.title}» знову активовано.")
                if not movie.is_available():
                    print("[ℹ️] Термін прокату вже минув: змініть дату показу до, "
                          "щоб фільм з'явився у списку клієнта.")
            else:
                print(f"\n[✅] «{movie.title}» деактивовано й прибрано зі списку клієнта.")
        elif choice == "2":
            try:
                new_end = parse_date(input("Нова дата показу до (ДД.ММ.РРРР): "))
                if new_end < date.today():
                    raise ValueError("Дата не може бути в минулому!")
            except ValueError as e:
                print(f"\n[ПОМИЛКА] {e}")
                continue
            movie.end_date = new_end
            movie.added_on = date.today()  # ліміт прокату відлічується заново
            save_manager(manager)
            print(f"\n[✅] Тепер фільм у прокаті до {movie.run_until_text()}.")
            if movie.effective_end < new_end:
                print(f"[ℹ️] Максимальний термін прокату {MOVIE_MAX_RUN_DAYS} днів, тому дату скорочено.")
        elif choice == "3":
            admin_edit_movie(manager, movie)
        elif choice == "4":
            return
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 4.")


def admin_movies_list(manager: CinemaManager) -> None:
    """Каталог по сторінках (наскрізна нумерація). Після змін фільму лишаємось на тій самій сторінці."""
    page = 0
    while True:
        movies = manager.get_catalog()
        if not movies:
            print("\nКаталог порожній. Додайте перший фільм.")
            return

        pages = count_pages(len(movies), ADMIN_MOVIES_PER_PAGE)
        page = min(page, pages - 1)  # після деактивації сторінок може стати менше
        start = page * ADMIN_MOVIES_PER_PAGE

        print("\n" + "#" * 60)
        print(f"КАТАЛОГ ФІЛЬМІВ, сторінка {page + 1} з {pages}".center(60))
        print("(найближчі до завершення першими)".center(60))
        print("#" * 60)
        for number, movie in enumerate(movies[start:start + ADMIN_MOVIES_PER_PAGE], start + 1):
            print(f"{number}. {movie.title} | {movie.genre.value} | {movie.duration_min} хв | "
                  f"до {movie.run_until_text()} | {movie.status_label()}")

        hints = ["номер фільму — керувати", *page_hints(page, pages), "[0] назад"]
        choice = input("\n" + " | ".join(hints) + ": ").strip().lower()

        if choice == "0":
            return
        new_page = turn_page(choice, page, pages)
        if new_page is not None:
            page = new_page
        elif choice.isdigit() and 1 <= int(choice) <= len(movies):
            admin_manage_movie(manager, movies[int(choice) - 1])
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть номер фільму або W/S для сторінок.")


def admin_movies_menu(manager: CinemaManager) -> None:
    while True:
        print("\n" + "#" * 45)
        print("ОНОВЛЕННЯ ФІЛЬМІВ".center(45))
        print("#" * 45)
        print("[1] Додати новий фільм")
        print("[2] Список фільмів у каталозі")
        print("[3] Повернутися назад в адмін-панель")

        choice = input("Оберіть дію [1-3]: ").strip()
        if choice == "1":
            try:
                admin_add_movie(manager)
            except ValueError as e:
                print(f"\n[ПОМИЛКА] {e}")
        elif choice == "2":
            admin_movies_list(manager)
        elif choice == "3":
            break
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 3.")


def admin_statistics_menu(manager: CinemaManager) -> None:
    """Екран статистики: зверху базові показники, нижче кнопки докладних розрізів."""
    if len(manager) == 0:
        print("\nЖурнал порожній. Статистику буде видно після перших бронювань.")
        return
    while True:
        print_statistics_header(manager.get_statistics())
        print("\n[1] Показати доходи за фільмами")
        print("[2] Показати розподіл за статусом і типом квитка")
        print("[3] Показати відсоток скасувань і прострочень")
        print("[4] Назад")
        choice = input("Оберіть дію [1-4]: ").strip()

        if choice == "1":
            print_movie_revenue(manager.get_statistics())
            pause()
        elif choice == "2":
            print_distribution(manager.get_statistics())
            pause()
        elif choice == "3":
            print_loss_rate(manager.get_statistics())
            pause()
        elif choice == "4":
            return
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 4.")


def admin_panel(manager: CinemaManager) -> None:
    """Головне меню адміністратора з управління архівами, сторінками та звітами."""
    if not check_admin_auth():
        return

    while True:
        print("\n" + "=" * 45)
        print("ПАНЕЛЬ АДМІНІСТРАТОРА".center(45))
        print("=" * 45)
        print("[1] Управління архівом квитків")
        print("[2] Переглянути квитки сторінками (Генератор)")
        print("[3] Експортувати звіт за фільмами у CSV")
        print("[4] Розклад сеансів (за часом)")
        print("[5] Оновлення фільмів (каталог)")
        print("[6] Статистика кінотеатру")
        print("[7] Повернутися в головне меню")

        admin_choice = input("Оберіть дію [1-7]: ").strip()

        if admin_choice == "1":
            admin_archive_menu(manager)
        elif admin_choice == "2":
            show_ticket_pages(manager)
        elif admin_choice == "3":
            export_revenue_csv(manager)
            pause()
        elif admin_choice == "4":
            show_screenings(manager)
            pause()
        elif admin_choice == "5":
            admin_movies_menu(manager)
        elif admin_choice == "6":
            admin_statistics_menu(manager)
        elif admin_choice == "7":
            print("\n[🔐 SYSTEM] Вихід з панелі адміністратора...")
            break
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 7.")


# --- Клієнт ---
def print_movie_card(movie: Movie) -> None:
    print("\n" + "-" * 45)
    print(f" Фільм         : {movie.title}")
    print(f" Жанр          : {movie.genre.value}")
    print(f" Тривалість    : {movie.duration_min} хв")
    print(f" Зал           : {movie.hall.name}")
    print(f" У прокаті до  : {movie.run_until_text()}")
    print("-" * 45)


def browse_movies(manager: CinemaManager) -> Optional[Movie]:
    """Список активних фільмів по сторінках з наскрізною нумерацією. None = клієнт повернувся назад."""
    movies = manager.get_active_movies()
    if not movies:
        print("\nАктивних фільмів поки немає.")
        return None

    pages = count_pages(len(movies), MOVIES_PER_PAGE)
    page = 0
    while True:
        start = page * MOVIES_PER_PAGE
        print(f"\n--- Активні фільми, сторінка {page + 1} з {pages} ---")
        for number, movie in enumerate(movies[start:start + MOVIES_PER_PAGE], start + 1):
            print(f"{number}. {movie.title} | {movie.genre.value} | {movie.duration_min} хв | "
                  f"у прокаті до {movie.run_until_text()}")

        hints = ["номер фільму — обрати", *page_hints(page, pages), "[0] назад"]
        answer = input(" | ".join(hints) + ": ").strip().lower()

        if answer == "0":
            return None
        new_page = turn_page(answer, page, pages)
        if new_page is not None:
            page = new_page
        elif answer.isdigit() and 1 <= int(answer) <= len(movies):
            movie = movies[int(answer) - 1]
            print_movie_card(movie)
            return movie
        else:
            print("[ПОМИЛКА] Невірний вибір. Введіть номер фільму зі списку або W/S для сторінок.")


def enter_movie_manually(manager: CinemaManager) -> Optional[Movie]:
    """Пошук за назвою або будь-якими словами з неї. Один збіг — питаємо «це той?», кілька — даємо вибрати."""
    print("\n=== Пошук фільму ===")
    query = " ".join(input("Введіть назву або кілька слів із неї (Enter — назад): ").split())
    if not query:
        return None

    exact = manager.find_movie(query)
    matches = [exact] if exact is not None else manager.search_movies(query)
    available = [movie for movie in matches if movie.is_available()]

    if not available:
        if matches:
            names = ", ".join(f"«{movie.title}»" for movie in matches[:3])
            print(f"\n[ПОМИЛКА] Знайдено в каталозі ({names}), але зараз це не в прокаті.")
        else:
            print("\n[ПОМИЛКА] Нічого не знайдено. Спробуйте інше слово або перегляньте список активних фільмів.")
        return None

    if len(available) == 1:
        movie = available[0]
        print("\n[ЗНАЙДЕНО В КАТАЛОЗІ]")
        print_movie_card(movie)
        if ask_yes("Це той фільм, який ви мали на увазі? (так/ні): "):
            return movie
        print("\nГаразд. Спробуйте інші слова або перегляньте список активних фільмів.")
        return None

    shown = available[:MAX_SEARCH_RESULTS]
    print("\nЗнайдено кілька схожих фільмів:")
    for number, movie in enumerate(shown, 1):
        print(f"{number}. {movie.title} | {movie.genre.value} | {movie.duration_min} хв")
    if len(available) > len(shown):
        print(f"...і ще {len(available) - len(shown)}. Уточніть запит, щоб побачити їх.")

    answer = input("Який із фільмів ви мали на увазі? (номер, 0 — назад): ").strip()
    if answer.isdigit() and 1 <= int(answer) <= len(shown):
        movie = shown[int(answer) - 1]
        print_movie_card(movie)
        return movie
    print("\nГаразд. Спробуйте інші слова або перегляньте список активних фільмів.")
    return None


def choose_movie(current_movie: Optional[Movie], manager: CinemaManager) -> Optional[Movie]:
    """Підменю «Замовити квитки». None = клієнт повернувся в головне меню."""
    while True:
        can_continue = current_movie is not None and current_movie.is_available()

        print("\n=== Замовлення квитків ===")
        print("[1] Переглянути активні фільми")
        print("[2] Ввести назву фільму вручну")
        if can_continue:
            print(f"[3] Продовжити замовлення на фільм «{current_movie.title}»")
        print("[0] Назад у головне меню")

        choice = input("Оберіть опцію: ").strip()
        if choice == "1":
            movie = browse_movies(manager)
        elif choice == "2":
            movie = enter_movie_manually(manager)
        elif choice == "3" and can_continue:
            return current_movie
        elif choice == "0":
            return None
        else:
            print("[ПОМИЛКА] Невірний вибір.")
            continue

        if movie is not None:
            return movie


def check_date_for_movie(movie: Movie, chosen_date: date) -> None:
    """Дата сеансу не може бути в минулому чи пізніше за кінець прокату фільму."""
    if chosen_date < date.today():
        raise ValueError("Ця дата вже минула!")
    end = movie.effective_end
    if end is not None and chosen_date > end:
        raise ValueError(
            f"Неправильна дата: фільм у прокаті лише до {end:%d.%m.%Y}. Оберіть іншу дату."
        )


def choose_slot(movie: Movie, manager: CinemaManager, chosen_date: date) -> TimeSlot:
    """Показує вільні слоти на дату (через ітератор) і повертає обраний."""
    print("\nОберіть час сеансу (доступні актуальні слоти):")

    available = {}
    for slot in AvailableScreeningsIterator(TIME_SLOTS_MAP, chosen_date):
        slot_datetime = datetime.combine(chosen_date, slot.time)
        if manager.is_slot_taken(movie.hall.name, slot_datetime, movie.title):
            continue
        print(slot.label)
        available[slot.key] = slot

    if not available:
        raise ValueError(
            "На цю дату немає вільних сеансів (час минув або зал зайнятий іншим фільмом)!"
        )

    slot = available.get(input("Оберіть час (введіть номер із доступних): ").strip())
    if slot is None:
        raise ValueError("Невірний або вже недоступний час сеансу!")
    return slot


def select_screening(movie: Movie, manager: CinemaManager) -> Optional[Screening]:
    """Запитує дату й час. Після помилки повертає на крок «введіть дату». None = клієнт вийшов."""
    print("\n=== Вибір дати та часу сеансу ===")
    print(f"Фільм «{movie.title}» у прокаті до {movie.run_until_text()}.")

    while True:
        date_str = input("Введіть дату сеансу (ДД.ММ.РРРР, Enter — назад): ").strip()
        if not date_str:
            return None
        try:
            chosen_date = parse_date(date_str)
            check_date_for_movie(movie, chosen_date)
            slot = choose_slot(movie, manager, chosen_date)
        except ValueError as e:
            print(f"\n[ПОМИЛКА] {e}")
            continue

        full_datetime = datetime.combine(chosen_date, slot.time)
        screening_id = f"S-{movie.hall.name}-{full_datetime.strftime('%d%m%H%M')}"
        return Screening(screening_id, movie, full_datetime, slot.price)


def create_ticket(choice: str, screening: Screening, manager: CinemaManager, viewer: Viewer) -> Ticket:
    # 1. Малюємо карту залу перед вибором місця
    print_hall_map(screening, manager)

    # Є хоча б одне вільне місце? Генератор віддасть лише перше.
    if next(manager.generate_free_seats(screening), None) is None:
        raise ValueError("На цей сеанс більше немає вільних місць!")

    seat = input("\nВведіть номер вільного місця (наприклад, A-5): ").strip().upper()

    # Перевірка, що обране місце є серед вільних
    if seat not in manager.generate_free_seats(screening):
        raise ValueError(f"Місце '{seat}' вже зайняте або не існує в цьому залі!")

    price = screening.base_price

    if choice == "1":
        return Ticket(screening, price, seat, viewer)
    if choice == "2":
        lounge = ask_yes("Бажаєте доступ до лаунж-зони? (так/ні): ")
        return VIPTicket(screening, price, seat, viewer, lounge)
    student_id = input("Введіть номер студентського квитка: ")
    return StudentTicket(screening, price, seat, viewer, student_id)


def read_ticket_choice(screening: Screening) -> str:
    time_str = screening.start_time.strftime("%d.%m.%Y %H:%M")
    print("\n=== Меню оформлення квитка ===")
    print(f"Поточний сеанс: {screening.movie.title} | {screening.movie.hall.name} | {time_str}")
    print("[1] Звичайний квиток (Standard)")
    print("[2] ВІП-квиток (VIP)")
    print("[3] Студентський квиток (Student)")
    print("[4] Завершити замовлення та отримати чек")

    while True:
        choice = input("Оберіть опцію [1-4]: ").strip()
        if choice in ("1", "2", "3", "4"):
            return choice
        print("[ПОМИЛКА] Невірний вибір. Введіть число від 1 до 4.")


def book_ticket(screening: Screening, manager: CinemaManager, viewer: Viewer) -> Optional[Ticket]:
    """Одна сесія бронювання під таймером."""
    with TicketBookingContext(BOOKING_TIMEOUT_SEC) as booking:
        choice = read_ticket_choice(screening)
        if choice == "4":
            return None

        booking.ticket = create_ticket(choice, screening, manager, viewer)
        paid = ask_yes("Підтвердити оплату? (так/ні): ")
        booking.ticket.status = TicketStatus.PAID if paid else TicketStatus.CANCELLED
    return booking.ticket


def ask_valid(prompt: str, cleaner) -> Optional[str]:
    """Питає значення, доки воно не пройде перевірку. Порожній ввід (Enter) = None (назад)."""
    while True:
        text = input(prompt).strip()
        if not text:
            return None
        try:
            return cleaner(text)
        except ValueError as e:
            print(f"\n[ПОМИЛКА ВАЛІДАЦІЇ] {e}\n")


def ticket_menu(movie: Movie, manager: CinemaManager) -> None:
    # Спочатку обираємо дату й час сеансу для цього фільму
    screening = select_screening(movie, manager)
    if screening is None:  # клієнт натиснув Enter замість дати й повернувся назад
        return

    # Запитуємо дані покупця ОДИН РАЗ на початку сеансу; кожне поле перевіряється одразу
    print("\n--- Дані покупця (Enter — назад) ---")
    full_name = ask_valid("Введіть ваше ім'я та прізвище (напр., Ілля Бабкін): ", Viewer.clean_name)
    if full_name is None:
        return
    phone = ask_valid("Введіть номер телефону у форматі +380XXXXXXXXX: ", Viewer.clean_phone)
    if phone is None:
        return
    viewer = Viewer(full_name=full_name, phone=phone)

    session_tickets = []
    session_total = 0.0

    while True:
        try:
            ticket = book_ticket(screening, manager, viewer)
            if ticket is None:
                break
            manager.add_ticket(ticket)
            if ticket.status == TicketStatus.PAID:
                amount_due = manager.pricing_functor(ticket)
                session_tickets.append(ticket)
                session_total += amount_due
                print(f"[OK] Додано до замовлення: {ticket} | З урахуванням збору: {amount_due:.2f} UAH")
            else:
                print(f"[!] Квиток не оплачено. Статус: {ticket.status.value}")
        except ValueError as e:
            print(f"\n[ПОМИЛКА ВАЛІДАЦІЇ] {e}")

        if not ask_yes("\nБажаєте оформити ще квиток на цей сеанс? (так/ні): "):
            break

    if session_tickets:
        print_batch_receipt(screening, session_tickets, session_total)
        save_manager(manager)
        print("\nДякуємо за покупку! Приємного перегляду 🍿🎬")
    else:
        print("\nЗамовлення завершено без оплачених квитків.")
