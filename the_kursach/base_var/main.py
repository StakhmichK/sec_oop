"""CineCore CLI: точка входу. Запуск: python main.py"""
from config import CINEMA_NAME, CONFIG_NOTES
from menus import admin_panel, choose_movie, ticket_menu
from storage import load_manager, save_manager


def main() -> None:
    print(f"--- {CINEMA_NAME}: Система управління кінотеатром ---")
    for note in CONFIG_NOTES:
        print(f"[⚙️ JSON] {note}")
    manager = load_manager()
    current_movie = None

    while True:
        print("\n" + "=" * 40)
        print("ГОЛОВНЕ МЕНЮ".center(40))
        print("=" * 40)
        print("[1] Замовити квитки (Кошик клієнта)")
        print("[2] Увійти в панель адміністратора")
        print("[3] Вихід з програми")

        main_choice = input("Оберіть дію [1-3]: ").strip()

        try:
            if main_choice == "1":
                chosen = choose_movie(current_movie, manager)
                if chosen is not None:  # None = клієнт повернувся в головне меню
                    current_movie = chosen
                    ticket_menu(current_movie, manager)
            elif main_choice == "2":
                admin_panel(manager)  # Адмін-панель із захистом та підменю
            elif main_choice == "3":
                save_manager(manager)
                print("\nРоботу системи завершено. До зустрічі! 👋")
                break
            else:
                print("[ПОМИЛКА] Невірний вибір. Будь ласка, введіть число від 1 до 3.")
        except ValueError as e:
            print(f"\n[ПОМИЛКА ВАЛІДАЦІЇ] {e}")
        except Exception as e:
            print(f"\n[ПОМИЛКА] Виникла непередбачувана ситуація: {e}")


if __name__ == "__main__":
    main()