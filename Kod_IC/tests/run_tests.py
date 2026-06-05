import os
import sys
import json
import time
from pathlib import Path
from datetime import datetime

# Добавляем src в path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

try:
    from config import OUTPUT_DIR, INPUT_DIR, TMP_DIR
    from transcription import process_audio
    from llm_client import LLMClient
    from processors.summary_gen import generate_summary
    from processors.protocol_gen import generate_protocol
    from processors.task_extractor import extract_tasks
    from processors.roles_marker import mark_roles
except Exception as e:
    print(f"Ошибка импорта: {e}")
    print("Убедись что находишься в папке проекта и активировал .venv")
    sys.exit(1)


class TestResult:
    def __init__(self, name):
        self.name = name
        self.status = "PASS"
        self.error = None
        self.duration = 0
        self.details = {}

    def fail(self, error):
        self.status = "FAIL"
        self.error = str(error)

    def to_dict(self):
        return {
            "name": self.name,
            "status": self.status,
            "error": self.error,
            "duration_sec": self.duration,
            "details": self.details
        }


def run_all_tests():
    results = []
    start_time = datetime.now()

    print("=" * 60)
    print("ТЕСТИРОВАНИЕ ЦИФРОВОГО АССИСТЕНТА")
    print(f"Время начала: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # === TC-001: Транскрибация ===
    print("\n[TC-001] Транскрибация аудио...")
    r1 = TestResult("TC-001: Транскрибация")
    t0 = time.time()
    try:
        test_files = list(INPUT_DIR.glob("*.mp3")) + list(INPUT_DIR.glob("*.mp4")) + list(INPUT_DIR.glob("*.wav"))
        if not test_files:
            r1.fail("Нет тестовых файлов в data/input/")
        else:
            test_file = test_files[0]
            print(f"  Используемый файл: {test_file.name}")
            text = process_audio(str(test_file))
            r1.details["text_length"] = len(text)
            r1.details["words_count"] = len(text.split())
            r1.details["file_used"] = test_file.name
            if len(text) < 50:
                r1.fail("Текст слишком короткий (<50 символов)")
            else:
                print(f"Распознано {len(text)} символов")
    except Exception as e:
        r1.fail(e)
        print(f"Ошибка: {e}")
    r1.duration = time.time() - t0
    results.append(r1)
    print(f"  Статус: {r1.status} ({r1.duration:.1f} сек)")

    # === TC-002: Распределение ролей ===
    print("\n[TC-002] Распределение ролей...")
    r2 = TestResult("TC-002: Распределение ролей")
    t0 = time.time()
    try:
        client = LLMClient()
        if not client.check_connection():
            r2.fail("LM Studio не доступен. Запусти сервер в LM Studio.")
        else:
            test_text = "Иванов: Давайте начнём совещание. Петров: Я согласен с повесткой. Сидоров: Нужно уточнить детали проекта."
            roles = mark_roles(test_text)
            r2.details["participants"] = len(roles.get("participants", []))
            if len(roles.get("participants", [])) == 0:
                r2.fail("Участники не определены")
            else:
                print(f"Найдено участников: {len(roles.get('participants', []))}")
    except Exception as e:
        r2.fail(e)
        print(f"Ошибка: {e}")
    r2.duration = time.time() - t0
    results.append(r2)
    print(f"  Статус: {r2.status} ({r2.duration:.1f} сек)")

    # === TC-003: Саммари ===
    print("\n[TC-003] Генерация саммари...")
    r3 = TestResult("TC-003: Генерация саммари")
    t0 = time.time()
    try:
        client = LLMClient()
        if not client.check_connection():
            r3.fail("LM Studio не доступен")
        else:
            test_text = "Обсуждали бюджет проекта на следующий квартал. Решили увеличить финансирование на 10%. Срок реализации до конца года."
            summary = generate_summary(test_text)
            r3.details["summary_length"] = len(summary)
            if len(summary) < 30:
                r3.fail("Саммари слишком короткое")
            else:
                print(f"Сгенерировано саммари: {len(summary)} символов")
    except Exception as e:
        r3.fail(e)
        print(f"Ошибка: {e}")
    r3.duration = time.time() - t0
    results.append(r3)
    print(f"  Статус: {r3.status} ({r3.duration:.1f} сек)")

    # === TC-004: Протокол ===
    print("\n[TC-004] Создание протокола...")
    r4 = TestResult("TC-004: Создание протокола")
    t0 = time.time()
    try:
        client = LLMClient()
        if not client.check_connection():
            r4.fail("LM Studio не доступен")
        else:
            test_text = "Иванов предложил увеличить бюджет. Петров поддержал инициативу. Решили голосовать за утверждение."
            protocol = generate_protocol(test_text)
            r4.details["protocol_length"] = len(protocol)
            if "ПРОТОКОЛ" not in protocol.upper() and len(protocol) < 50:
                r4.fail("Протокол не соответствует формату")
            else:
                print(f"Сгенерирован протокол: {len(protocol)} символов")
    except Exception as e:
        r4.fail(e)
        print(f"Ошибка: {e}")
    r4.duration = time.time() - t0
    results.append(r4)
    print(f"  Статус: {r4.status} ({r4.duration:.1f} сек)")

    # === TC-005: Задачи ===
    print("\n[TC-005] Извлечение задач...")
    r5 = TestResult("TC-005: Извлечение задач")
    t0 = time.time()
    try:
        client = LLMClient()
        if not client.check_connection():
            r5.fail("LM Studio не доступен")
        else:
            test_text = "Иванов сказал что нужно подготовить отчёт до пятницы. Петров возьмёт на себя презентацию для клиента к следующему понедельнику."
            tasks = extract_tasks(test_text)
            r5.details["tasks_count"] = tasks.get("total_tasks", 0)
            if tasks.get("total_tasks", 0) == 0:
                r5.fail("Задачи не извлечены")
            else:
                print(f"Извлечено задач: {tasks.get('total_tasks', 0)}")
    except Exception as e:
        r5.fail(e)
        print(f" Ошибка: {e}")
    r5.duration = time.time() - t0
    results.append(r5)
    print(f"  Статус: {r5.status} ({r5.duration:.1f} сек)")

    # === TC-006: Полный пайплайн ===
    print("\n[TC-006] Полный пайплайн (E2E)...")
    r6 = TestResult("TC-006: Полный пайплайн")
    t0 = time.time()
    try:
        test_files = list(INPUT_DIR.glob("*.mp3")) + list(INPUT_DIR.glob("*.mp4")) + list(INPUT_DIR.glob("*.wav"))
        if not test_files:
            r6.fail("Нет файлов для тестирования")
        else:
            # Импортируем main динамически
            import importlib.util
            main_path = Path(__file__).parent.parent / "src" / "main.py"
            spec = importlib.util.spec_from_file_location("main", main_path)
            main_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(main_module)

            test_file = test_files[0]
            result = main_module.process_meeting(str(test_file), "test_meeting_auto")
            r6.details["output_files"] = result
            print(
                f"Создано файлов в output: {len([f for f in Path(result['output_dir']).rglob('*') if f.is_file()])}")
    except Exception as e:
        r6.fail(e)
        print(f"Ошибка: {e}")
    r6.duration = time.time() - t0
    results.append(r6)
    print(f"  Статус: {r6.status} ({r6.duration:.1f} сек)")

    # === Итоги ===
    end_time = datetime.now()
    total_duration = (end_time - start_time).total_seconds()

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")

    print("\n" + "=" * 60)
    print("ИТОГИ ТЕСТИРОВАНИЯ")
    print("=" * 60)
    print(f"Всего тестов: {len(results)}")
    print(f"Пройдено: {passed}")
    print(f"Провалено: {failed}")
    if len(results) > 0:
        print(f"Успешность: {passed / len(results) * 100:.1f}%")
    print(f"Общее время: {total_duration:.1f} сек")
    print("=" * 60)

    # Сохраняем отчёт
    report = {
        "test_date": start_time.isoformat(),
        "total_tests": len(results),
        "passed": passed,
        "failed": failed,
        "success_rate": passed / len(results) * 100 if len(results) > 0 else 0,
        "total_duration_sec": total_duration,
        "results": [r.to_dict() for r in results]
    }

    tests_dir = Path(__file__).parent
    report_path = tests_dir / "test_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\nОтчёт сохранён: {report_path}")

    return report


if __name__ == "__main__":
    try:
        run_all_tests()
    except KeyboardInterrupt:
        print("\n\n⚠️  Тестирование прервано пользователем")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nКритическая ошибка: {e}")
        sys.exit(1)