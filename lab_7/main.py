from pathlib import Path
import sys

LAB7_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = LAB7_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from lab_6.task1 import CinemaManager, LAB_CONFIG, choose_movie, ticket_menu


def main() -> None:
    print(f"--- {LAB_CONFIG['cinema_name']}: Система управління кінотеатром ---")
    manager = CinemaManager.load_lab_data()
    current_movie = None

    while True:
        print("\n" + "=" * 40)
        print("ГОЛОВНЕ МЕНЮ".center(40))
        print("=" * 40)
        print("1. Замовити квитки (Кошик клієнта)")
        print("2. Переглянути всі квитки журналу (Функтор)")
        print("3. Зберегти стан у бінарний файл (lab_data)")
        print("4. Експортувати звіт у CSV (lab_reports)")
        print("5. Вихід з програми")

        try:
            main_choice = input("Оберіть дію (1-5): ").strip()

            match main_choice:
                case "1":
                    current_movie = choose_movie(current_movie, manager)
                    ticket_menu(current_movie, manager)
                case "2":
                    manager.show_sorted_archive()
                case "3":
                    manager.save_lab_data()
                case "4":
                    manager.export_lab_reports()
                case "5":
                    manager.save_lab_data()
                    print("\nРоботу системи завершено. До зустрічі! 👋")
                    sys.exit(0)
                case _:
                    print("[ПОМИЛКА] Невірний вибір. Будь ласка, введіть число від 1 до 5.")
        except (EOFError, KeyboardInterrupt):
            print("\n[!] Введення перервано. Зберігаємо стан...")
            manager.save_lab_data()
            sys.exit(0)
        except ValueError as e:
            print(f"\n[ПОМИЛКА ВАЛІДАЦІЇ] {e}")
        except Exception as e:
            print(f"\n[ПОМИЛКА] Виникла непередбачувана ситуація: {e}")


if __name__ == "__main__":
    main()