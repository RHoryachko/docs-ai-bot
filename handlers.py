from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, BufferedInputFile
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database import (
    init_database, add_template, get_all_templates, 
    get_template_by_id, get_template_by_name
)
from google_docs import extract_doc_id_from_url, get_document_content
from ai_service import generate_report
from docx_generator import markdown_to_docx
from config import ADMIN_USER_ID
from datetime import datetime

router = Router()


class ReportStates(StatesGroup):
    waiting_for_draft = State()


@router.message(Command("start"))
async def cmd_start(message: Message):
    """Обробник команди /start"""
    welcome_text = """
🤖 Вітаю! Я бот для створення менеджерських звітів.

Я допомагаю перетворювати хаотичні чернетки у структуровані звіти за шаблонами.

📋 Доступні команди:
/report - Створити новий звіт
/templates - Переглянути список шаблонів

Щоб почати, використайте команду /report
"""
    await message.answer(welcome_text)


@router.message(Command("templates"))
async def cmd_templates(message: Message):
    """Обробник команди /templates - показує список шаблонів"""
    templates = get_all_templates()
    
    if not templates:
        await message.answer("📝 Шаблони ще не додані. Використайте /addtemplate для додавання.")
        return
    
    text = "📋 Доступні шаблони звітів:\n\n"
    for template_id, name, _ in templates:
        text += f"• {name}\n"
    
    await message.answer(text)


@router.message(Command("report"))
async def cmd_report(message: Message):
    """Обробник команди /report - показує кнопки з шаблонами"""
    templates = get_all_templates()
    
    if not templates:
        await message.answer(
            "❌ Немає доступних шаблонів.\n"
            "Спочатку додайте шаблон через команду /addtemplate"
        )
        return
    
    # Створюємо кнопки з шаблонами
    builder = InlineKeyboardBuilder()
    for template_id, name, _ in templates:
        builder.button(text=name, callback_data=f"template_{template_id}")
    
    builder.adjust(1)  # По одній кнопці в рядку
    
    await message.answer(
        "📝 Оберіть шаблон звіту:",
        reply_markup=builder.as_markup()
    )


@router.callback_query(F.data.startswith("template_"))
async def process_template_selection(callback: CallbackQuery, state: FSMContext):
    """Обробник вибору шаблону"""
    template_id = int(callback.data.split("_")[1])
    template = get_template_by_id(template_id)
    
    if not template:
        await callback.answer("❌ Шаблон не знайдено", show_alert=True)
        return
    
    _, template_name, _ = template
    
    # Зберігаємо вибраний шаблон у стані
    await state.update_data(template_id=template_id, template_name=template_name)
    await state.set_state(ReportStates.waiting_for_draft)
    
    await callback.message.edit_text(
        f"✅ Обрано шаблон: {template_name}\n\n"
        "📝 Вставте чернетку звіту:"
    )
    await callback.answer()


@router.message(ReportStates.waiting_for_draft)
async def process_draft(message: Message, state: FSMContext):
    """Обробник чернетки звіту"""
    draft_text = message.text
    
    if not draft_text or len(draft_text.strip()) < 10:
        await message.answer("❌ Чернетка занадто коротка. Будь ласка, вставте повний текст.")
        return
    
    # Отримуємо дані про шаблон
    data = await state.get_data()
    template_id = data.get("template_id")
    template_name = data.get("template_name")
    
    if not template_id:
        await message.answer("❌ Помилка: шаблон не знайдено. Почніть з /report")
        await state.clear()
        return
    
    template = get_template_by_id(template_id)
    if not template:
        await message.answer("❌ Помилка: шаблон не знайдено")
        await state.clear()
        return
    
    _, _, google_doc_id = template
    
    # Відправляємо повідомлення про обробку
    processing_msg = await message.answer("⏳ Обробляю чернетку та генерую звіт...")
    
    # Отримуємо контент шаблону з Google Docs
    template_content = get_document_content(google_doc_id)
    
    if not template_content:
        await processing_msg.edit_text(
            "❌ Помилка: не вдалося отримати шаблон з Google Docs.\n"
            "Перевірте, що документ доступний за посиланням (Anyone with the link)."
        )
        await state.clear()
        return
    
    # Генеруємо звіт через AI
    report = await generate_report(template_content, draft_text)
    
    if not report or report.startswith("Помилка"):
        await processing_msg.edit_text(
            f"❌ {report}\n"
            "Спробуйте ще раз або зверніться до адміністратора."
        )
        await state.clear()
        return
    
    # Створюємо DOCX файл зі звітом (з форматуванням)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"report_{template_name.replace(' ', '_')}_{timestamp}.docx"
    
    # Конвертуємо Markdown звіт у DOCX з форматуванням
    try:
        docx_content = markdown_to_docx(report, template_name)
        
        # Створюємо BufferedInputFile для відправки файлу
        file_buffer = BufferedInputFile(
            docx_content,
            filename=filename
        )
        
        # Відправляємо файл
        await processing_msg.delete()  # Видаляємо повідомлення про обробку
        await message.answer_document(
            document=file_buffer,
            caption=f"✅ <b>Звіт за шаблоном: {template_name}</b>"
        )
    except Exception as e:
        # Якщо помилка при створенні DOCX, відправляємо як текст
        await processing_msg.edit_text(
            f"⚠️ Помилка при створенні DOCX файлу: {str(e)}\n\n"
            f"✅ <b>Звіт за шаблоном: {template_name}</b>\n\n"
            f"{report}"
        )
    
    await state.clear()


@router.message(Command("addtemplate"))
async def cmd_addtemplate(message: Message):
    """Обробник команди /addtemplate - додає новий шаблон"""
    # Перевірка прав адміністратора (якщо налаштовано)
    if ADMIN_USER_ID and str(message.from_user.id) != ADMIN_USER_ID:
        await message.answer("❌ У вас немає прав для виконання цієї команди.")
        return
    
    # Парсимо команду: /addtemplate <name> <url>
    command_parts = message.text.split(maxsplit=2)
    
    if len(command_parts) < 3:
        await message.answer(
            "📝 Використання: /addtemplate &lt;назва&gt; &lt;посилання_на_google_doc&gt;\n\n"
            "Приклад:\n"
            "/addtemplate Weekly Ops Report https://docs.google.com/document/d/ABC123/edit"
        )
        return
    
    template_name = command_parts[1]
    google_doc_url = command_parts[2]
    
    # Витягуємо ID документа з URL
    doc_id = extract_doc_id_from_url(google_doc_url)
    
    if not doc_id:
        await message.answer(
            "❌ Не вдалося витягти ID документа з URL.\n"
            "Переконайтеся, що посилання правильне."
        )
        return
    
    # Перевіряємо, чи можна отримати документ
    test_content = get_document_content(doc_id)
    if not test_content:
        await message.answer(
            "❌ Не вдалося отримати документ.\n"
            "Перевірте, що документ доступний за посиланням:\n"
            "Share → Anyone with the link → Viewer"
        )
        return
    
    # Додаємо шаблон до бази даних
    success = add_template(template_name, doc_id)
    
    if success:
        await message.answer(
            f"✅ Шаблон '{template_name}' успішно додано!\n"
            f"Тепер він доступний у списку шаблонів."
        )
    else:
        await message.answer(
            f"❌ Помилка: шаблон з назвою '{template_name}' вже існує."
        )
