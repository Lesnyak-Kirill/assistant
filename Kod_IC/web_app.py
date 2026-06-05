from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
import os
import sys
import json
from datetime import datetime
import threading
import time
import logging

try:
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
src_dir = os.path.join(BASE_DIR, 'src')
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

logger.info(f"BASE_DIR: {BASE_DIR}")
logger.info(f"src_dir: {src_dir}")

try:
    from main import process_meeting

    logger.info("Импорт process_meeting успешен")
except ImportError as e:
    logger.error(f"Ошибка импорта process_meeting: {e}")
    try:
        from src.main import process_meeting

        logger.info("Импорт через src.main успешен")
    except ImportError as e2:
        logger.error(f"Не удалось импортировать: {e2}")
        raise

try:
    from config import OUTPUT_DIR

    logger.info("Импорт config успешен")
except ImportError:
    OUTPUT_DIR = os.path.join(BASE_DIR, 'data', 'output')
    logger.warning(f"config не найден, используем OUTPUT_DIR по умолчанию: {OUTPUT_DIR}")

app = Flask(__name__, template_folder='templates')
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024
app.config['SECRET_KEY'] = 'dev-secret-key-change-in-prod'

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'web_uploads')
RESULTS_FOLDER = os.path.join(BASE_DIR, 'web_results')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

processing_status = {
    'active': False,
    'progress': 0,
    'message': 'Ожидание файла...',
    'result': None,
    'error': None
}


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'Нет файла'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400

    if file and file.filename.lower().endswith(('.mp3', '.wav', '.m4a', '.ogg')):
        filename = secure_filename(file.filename)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)

        logger.info(f"Файл сохранен: {filepath}")

        thread = threading.Thread(target=process_file, args=(filepath, filename), daemon=True)
        thread.start()

        return jsonify({
            'success': True,
            'message': 'Файл загружен. Начинаем обработку...',
            'filename': filename
        })
    else:
        return jsonify({'error': 'Неподдерживаемый формат. Используйте MP3, WAV, M4A или OGG'}), 400


@app.route('/status')
def get_status():
    return jsonify(processing_status)


@app.route('/download/<result_type>')
def download_result(result_type):
    if processing_status['result']:
        result_path = processing_status['result'].get(result_type)
        if result_path and os.path.exists(result_path):
            return send_file(result_path, as_attachment=True, download_name=f"{result_type}.txt")
    return jsonify({'error': 'Результат не найден'}), 404


@app.route('/download/word')
def download_word():
    if not DOCX_AVAILABLE:
        return jsonify({'error': 'Библиотека python-docx не установлена'}), 500

    if not processing_status['result']:
        return jsonify({'error': 'Нет результатов для экспорта'}), 400

    result = processing_status['result']

    doc = Document()

    style = doc.styles['Normal']
    font = style.font
    font.name = 'Times New Roman'
    font.size = Pt(14)

    title = doc.add_heading('ПРОТОКОЛ СОВЕЩАНИЯ', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.runs[0]
    title_run.font.name = 'Times New Roman'
    title_run.font.size = Pt(14)
    title_run.font.bold = True

    subtitle1 = doc.add_paragraph('Банк Уралсиб | Цифровой ассистент')
    subtitle1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle1.runs[0].font.name = 'Times New Roman'
    subtitle1.runs[0].font.size = Pt(12)

    subtitle2 = doc.add_paragraph(f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    subtitle2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle2.runs[0].font.name = 'Times New Roman'
    subtitle2.runs[0].font.size = Pt(12)

    doc.add_paragraph()

    heading1 = doc.add_heading('Краткое содержание встречи', level=1)
    heading1.runs[0].font.name = 'Times New Roman'
    heading1.runs[0].font.size = Pt(14)
    heading1.runs[0].font.bold = True

    if result.get('summary'):
        try:
            with open(result['summary'], 'r', encoding='utf-8') as f:
                summary_text = f.read()
            p = doc.add_paragraph(summary_text)
            p.runs[0].font.name = 'Times New Roman'
            p.runs[0].font.size = Pt(14)
        except:
            p = doc.add_paragraph('Саммари не доступно')
            p.runs[0].font.name = 'Times New Roman'
            p.runs[0].font.size = Pt(14)
    else:
        p = doc.add_paragraph('Саммари не сформировано')
        p.runs[0].font.name = 'Times New Roman'
        p.runs[0].font.size = Pt(14)

    doc.add_paragraph()

    heading2 = doc.add_heading('Поставленные задачи', level=1)
    heading2.runs[0].font.name = 'Times New Roman'
    heading2.runs[0].font.size = Pt(14)
    heading2.runs[0].font.bold = True

    if result.get('tasks'):
        try:
            with open(result['tasks'], 'r', encoding='utf-8') as f:
                tasks_data = json.load(f)

            tasks = tasks_data.get('tasks', []) if isinstance(tasks_data, dict) else tasks_data
            if tasks:
                table = doc.add_table(rows=1, cols=3)
                table.style = 'Table Grid'

                hdr_cells = table.rows[0].cells
                hdr_cells[0].text = 'Задача'
                hdr_cells[1].text = 'Ответственный'
                hdr_cells[2].text = 'Срок'

                for cell in hdr_cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.name = 'Times New Roman'
                            run.font.size = Pt(12)
                            run.font.bold = True

                for task in tasks:
                    row_cells = table.add_row().cells
                    row_cells[0].text = task.get('description', task.get('task', 'Без описания'))
                    row_cells[1].text = task.get('assignee', task.get('responsible', 'Не указан'))
                    row_cells[2].text = task.get('deadline', 'Не указан')

                    for cell in row_cells:
                        for paragraph in cell.paragraphs:
                            for run in paragraph.runs:
                                run.font.name = 'Times New Roman'
                                run.font.size = Pt(12)
            else:
                p = doc.add_paragraph('Задачи не извлечены')
                p.runs[0].font.name = 'Times New Roman'
                p.runs[0].font.size = Pt(14)
        except Exception as e:
            logger.error(f"Ошибка при чтении задач: {e}")
            p = doc.add_paragraph('Ошибка при формировании списка задач')
            p.runs[0].font.name = 'Times New Roman'
            p.runs[0].font.size = Pt(14)
    else:
        p = doc.add_paragraph('Задачи не сформированы')
        p.runs[0].font.name = 'Times New Roman'
        p.runs[0].font.size = Pt(14)

    doc.add_paragraph()

    if result.get('protocol'):
        heading3 = doc.add_heading('Дополнительная информация', level=1)
        heading3.runs[0].font.name = 'Times New Roman'
        heading3.runs[0].font.size = Pt(14)
        heading3.runs[0].font.bold = True

        try:
            with open(result['protocol'], 'r', encoding='utf-8') as f:
                protocol_text = f.read()
            p = doc.add_paragraph(protocol_text[:2000] + ('...' if len(protocol_text) > 2000 else ''))
            p.runs[0].font.name = 'Times New Roman'
            p.runs[0].font.size = Pt(14)
        except:
            pass

    word_path = os.path.join(RESULTS_FOLDER, f'protocol_{datetime.now().strftime("%Y%m%d_%H%M%S")}.docx')
    doc.save(word_path)

    logger.info(f"Word-документ сохранен: {word_path}")
    return send_file(word_path, as_attachment=True, download_name='protocol.docx')


def process_file(filepath, filename):
    global processing_status

    logger.info(f"Начинаем обработку: {filename}")

    try:
        processing_status['active'] = True
        processing_status['progress'] = 10
        processing_status['message'] = 'Транскрибация аудио...'
        processing_status['error'] = None

        result = process_meeting(filepath, filename)

        logger.info(f"Результат обработки: {result}")
        logger.info(f"transcript_path: {result.get('transcript_path')}")
        logger.info(f"summary_path: {result.get('summary_path')}")
        logger.info(f"tasks_path: {result.get('tasks_path')}")
        logger.info(f"protocol_path: {result.get('protocol_path')}")

        processing_status['progress'] = 100
        processing_status['message'] = 'Обработка завершена!'

        processing_status['result'] = {
            'transcript': result.get('transcript_path'),
            'summary': result.get('summary_path'),
            'tasks': result.get('tasks_path'),
            'protocol': result.get('protocol_path'),
        }

    except Exception as e:
        error_msg = f'Ошибка при обработке: {str(e)}'
        logger.error(error_msg, exc_info=True)
        processing_status['message'] = error_msg
        processing_status['error'] = str(e)

    finally:
        processing_status['active'] = False
        logger.info("Обработка завершена (статус обновлен)")


if __name__ == '__main__':
    print("Запуск веб-интерфейса...")
    print(f"Рабочая папка: {BASE_DIR}")
    print("Открой в браузере: http://localhost:5000")
    app.run(debug=True, host='127.0.0.1', port=5000)