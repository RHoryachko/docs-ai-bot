from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, BufferedInputFile
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database import (
    init_database, add_template, get_templates_for_user, 
    get_template_by_id, get_template_by_name,
    create_group, add_group_admin, add_group_member,
    is_group_admin, is_group_member, get_user_groups,
    get_group_by_id, DATABASE_PATH,
    create_group_invite, use_invite_code, get_group_invites
)
import sqlite3
from google_docs import extract_doc_id_from_url, get_document_content, extract_template_structure, extract_structure_from_template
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
/mygroups - Мої групи
/creategroup - Створити групу
/joingroup - Приєднатися до групи (за кодом)
/createinvite - Створити код запрошення (для адмінів)
/invites - Переглянути активні запрошення

Щоб почати, використайте команду /report
"""
    await message.answer(welcome_text)


@router.message(Command("templates"))
async def cmd_templates(message: Message):
    """Обробник команди /templates - показує список шаблонів"""
    user_id = str(message.from_user.id)
    templates = get_templates_for_user(user_id)
    
    if not templates:
        await message.answer(
            "📝 Шаблони ще не додані.\n\n"
            "Щоб додати шаблон:\n"
            "1. Створіть групу через /creategroup\n"
            "2. Додайте шаблон через /addtemplate"
        )
        return
    
    text = "📋 Доступні шаблони звітів:\n\n"
    for template_id, name, _, group_id in templates:
        if group_id:
            group = get_group_by_id(group_id)
            if group:
                text += f"• {name} ({group[1]})\n"
            else:
                text += f"• {name}\n"
        else:
            text += f"• {name}\n"
    
    await message.answer(text)


@router.message(Command("report"))
async def cmd_report(message: Message):
    """Обробник команди /report - показує кнопки з шаблонами"""
    user_id = str(message.from_user.id)
    templates = get_templates_for_user(user_id)
    
    if not templates:
        await message.answer(
            "❌ Немає доступних шаблонів.\n"
            "Спочатку додайте шаблон через команду /addtemplate або приєднайтеся до групи"
        )
        return
    
    # Створюємо кнопки з шаблонами
    builder = InlineKeyboardBuilder()
    for template_id, name, _, group_id in templates:
        template_text = name
        if group_id:
            group = get_group_by_id(group_id)
            if group:
                template_text = f"{name} ({group[1]})"
        builder.button(text=template_text, callback_data=f"template_{template_id}")
    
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
    
    _, template_name, google_doc_id, _ = template
    
    # Отримуємо структуру шаблону
    template_content = get_document_content(google_doc_id)
    structure_text = ""
    
    if template_content:
        structure = extract_template_structure(template_content)
        if structure and structure != "Структура шаблону не знайдена":
            structure_text = f"\n\n📋 <b>Структура шаблону:</b>\n{structure}\n"
    
    # Зберігаємо вибраний шаблон у стані
    await state.update_data(template_id=template_id, template_name=template_name)
    await state.set_state(ReportStates.waiting_for_draft)
    
    await callback.message.edit_text(
        f"✅ Обрано шаблон: <b>{template_name}</b>{structure_text}\n\n"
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
    
    _, _, google_doc_id, _ = template
    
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
    
    # Витягуємо тільки структуру з шаблону (частина 2)
    template_structure = extract_structure_from_template(template_content)
    
    # Генеруємо звіт через AI (передаємо тільки структуру, постійні інструкції вже в AI)
    report = await generate_report(template_structure, draft_text)
    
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
async def cmd_addtemplate(message: Message, state: FSMContext):
    """Обробник команди /addtemplate - додає новий шаблон"""
    user_id = str(message.from_user.id)
    
    # Перевіряємо, чи користувач є адміністратором хоча б однієї групи
    user_groups = get_user_groups(user_id)
    admin_groups = [g for g in user_groups if is_group_admin(g[0], user_id)]
    
    # Якщо немає груп, де користувач адмін, перевіряємо глобального адміна
    if not admin_groups:
        if ADMIN_USER_ID and user_id != ADMIN_USER_ID:
            await message.answer(
                "❌ У вас немає прав для виконання цієї команди.\n"
                "Створіть групу або станьте адміністратором групи."
            )
            return
    
    # Парсимо команду: /addtemplate <name> <url> [group_name]
    # Шукаємо URL в тексті (починається з http:// або https://)
    import re
    text_after_command = message.text[len("/addtemplate"):].strip()
    
    if not text_after_command:
        help_text = "📝 Використання: /addtemplate &lt;назва&gt; &lt;посилання_на_google_doc&gt; [група]\n\n"
        help_text += "Примітка: Шаблони можуть бути тільки в групах.\n\n"
        if admin_groups:
            if len(admin_groups) == 1:
                help_text += f"Приклад (група '{admin_groups[0][1]}' буде використана автоматично):\n"
                help_text += f"/addtemplate Weekly Ops Report https://docs.google.com/document/d/ABC123/edit\n\n"
            else:
                help_text += "Приклад:\n"
                help_text += f"/addtemplate Weekly Ops Report https://docs.google.com/document/d/ABC123/edit {admin_groups[0][1]}\n\n"
            help_text += "Ваші групи:\n"
            for gid, gname in admin_groups:
                help_text += f"• {gname}\n"
        else:
            help_text += "Спочатку створіть групу через /creategroup"
        await message.answer(help_text)
        return
    
    # Знаходимо URL (починається з http:// або https://)
    url_pattern = r'https?://[^\s]+'
    url_match = re.search(url_pattern, text_after_command)
    
    if not url_match:
        await message.answer(
            "❌ Не знайдено посилання на Google Doc.\n"
            "Переконайтеся, що посилання починається з http:// або https://"
        )
        return
    
    google_doc_url = url_match.group(0)
    url_start = url_match.start()
    url_end = url_match.end()
    
    # Назва шаблону - все перед URL
    template_name = text_after_command[:url_start].strip()
    
    # Назва групи - все після URL (якщо є)
    group_name = text_after_command[url_end:].strip() if url_end < len(text_after_command) else None
    
    if not template_name:
        await message.answer(
            "❌ Не вказано назву шаблону.\n"
            "Використання: /addtemplate &lt;назва&gt; &lt;посилання&gt; [група]"
        )
        return
    
    # Визначаємо group_id (обов'язковий - шаблони тільки в групах)
    group_id = None
    if group_name:
        # Шукаємо групу за назвою, де користувач адмін
        for gid, gname in admin_groups:
            if gname.lower() == group_name.lower():
                group_id = gid
                break
        
        if not group_id:
            await message.answer(
                f"❌ Група '{group_name}' не знайдена або у вас немає прав адміністратора в ній."
            )
            return
    elif len(admin_groups) == 1:
        # Якщо тільки одна група, використовуємо її
        group_id = admin_groups[0][0]
    else:
        # Якщо кілька груп або немає груп - потрібно вказати групу
        if len(admin_groups) > 1:
            groups_list = "\n".join([f"• {gname}" for _, gname in admin_groups])
            await message.answer(
                f"❌ У вас кілька груп. Вкажіть групу:\n\n{groups_list}\n\n"
                f"Використання: /addtemplate {template_name} {google_doc_url} &lt;назва_групи&gt;"
            )
            return
        else:
            await message.answer(
                "❌ Шаблони можуть бути тільки в групах.\n\n"
                "Спочатку створіть групу через /creategroup"
            )
            return
    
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
    
    # Додаємо шаблон до бази даних (group_id обов'язковий)
    if not group_id:
        await message.answer(
            "❌ Помилка: не вказано групу. Шаблони можуть бути тільки в групах."
        )
        return
    
    success = add_template(template_name, doc_id, group_id)
    
    if success:
        group = get_group_by_id(group_id)
        group_name = group[1] if group else "невідома група"
        await message.answer(
            f"✅ Шаблон '{template_name}' успішно додано до групи '{group_name}'!\n"
            f"Тепер він доступний у списку шаблонів."
        )
    else:
        await message.answer(
            f"❌ Помилка: шаблон з назвою '{template_name}' вже існує в цій групі."
        )


# ========== КОМАНДИ ДЛЯ УПРАВЛІННЯ ГРУПАМИ ==========

@router.message(Command("creategroup"))
async def cmd_creategroup(message: Message):
    """Створює нову групу та робить користувача її адміністратором"""
    command_parts = message.text.split(maxsplit=1)
    
    if len(command_parts) < 2:
        await message.answer(
            "📝 Використання: /creategroup &lt;назва_групи&gt;\n\n"
            "Приклад:\n"
            "/creategroup Команда продажів"
        )
        return
    
    group_name = command_parts[1].strip()
    user_id = str(message.from_user.id)
    
    # Створюємо групу
    group_id = create_group(group_name)
    
    if not group_id:
        await message.answer(
            f"❌ Група з назвою '{group_name}' вже існує."
        )
        return
    
    # Робимо користувача адміністратором та членом групи
    add_group_admin(group_id, user_id)
    add_group_member(group_id, user_id)
    
    await message.answer(
        f"✅ Група '{group_name}' успішно створена!\n"
        f"Ви стали її адміністратором.\n\n"
        f"Тепер ви можете додавати шаблони для цієї групи через /addtemplate"
    )


@router.message(Command("mygroups"))
async def cmd_mygroups(message: Message):
    """Показує список груп користувача"""
    user_id = str(message.from_user.id)
    groups = get_user_groups(user_id)
    
    if not groups:
        await message.answer(
            "📭 Ви не є членом жодної групи.\n\n"
            "Створіть групу через /creategroup або приєднайтеся до існуючої через /joingroup"
        )
        return
    
    text = "📋 Ваші групи:\n\n"
    for group_id, group_name in groups:
        is_admin = is_group_admin(group_id, user_id)
        admin_text = " (адміністратор)" if is_admin else ""
        text += f"• {group_name}{admin_text}\n"
    
    await message.answer(text)


@router.message(Command("joingroup"))
async def cmd_joingroup(message: Message):
    """Приєднує користувача до групи за кодом запрошення"""
    command_parts = message.text.split(maxsplit=1)
    
    if len(command_parts) < 2:
        await message.answer(
            "📝 Використання: /joingroup &lt;код_запрошення&gt;\n\n"
            "Приклад:\n"
            "/joingroup ABC123XY\n\n"
            "Примітка: Код запрошення можна отримати від адміністратора групи через команду /createinvite"
        )
        return
    
    invite_code = command_parts[1].strip().upper()
    user_id = str(message.from_user.id)
    
    # Використовуємо код запрошення
    group_id = use_invite_code(invite_code, user_id)
    
    if group_id:
        group = get_group_by_id(group_id)
        group_name = group[1] if group else "невідома група"
        await message.answer(
            f"✅ Ви успішно приєдналися до групи '{group_name}'!\n"
            f"Тепер ви можете використовувати шаблони цієї групи."
        )
    else:
        await message.answer(
            "❌ Невірний або неактивний код запрошення.\n\n"
            "Можливі причини:\n"
            "• Код не існує\n"
            "• Код закінчився\n"
            "• Досягнуто максимальну кількість використань\n"
            "• Ви вже є членом цієї групи"
        )


@router.message(Command("addgroupadmin"))
async def cmd_addgroupadmin(message: Message):
    """Додає адміністратора до групи (тільки для адмінів груп)"""
    command_parts = message.text.split(maxsplit=2)
    user_id = str(message.from_user.id)
    
    if len(command_parts) < 3:
        await message.answer(
            "📝 Використання: /addgroupadmin &lt;назва_групи&gt; &lt;user_id&gt;\n\n"
            "Приклад:\n"
            "/addgroupadmin Команда продажів 123456789\n\n"
            "Примітка: Ви повинні бути адміністратором групи."
        )
        return
    
    group_name = command_parts[1].strip()
    new_admin_id = command_parts[2].strip()
    
    # Шукаємо групу за назвою
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM groups WHERE name = ?", (group_name,))
    group = cursor.fetchone()
    conn.close()
    
    if not group:
        await message.answer(f"❌ Група '{group_name}' не знайдена.")
        return
    
    group_id, _ = group
    
    # Перевіряємо права
    if not is_group_admin(group_id, user_id):
        await message.answer("❌ У вас немає прав адміністратора в цій групі.")
        return
    
    # Додаємо адміністратора
    success = add_group_admin(group_id, new_admin_id)
    
    if success:
        # Також додаємо як члена, якщо ще не є
        add_group_member(group_id, new_admin_id)
        await message.answer(
            f"✅ Користувач {new_admin_id} тепер адміністратор групи '{group_name}'."
        )
    else:
        await message.answer(
            f"ℹ️ Користувач {new_admin_id} вже є адміністратором цієї групи."
        )


@router.message(Command("createinvite"))
async def cmd_createinvite(message: Message):
    """Створює код запрошення для групи"""
    command_parts = message.text.split(maxsplit=2)
    user_id = str(message.from_user.id)
    
    if len(command_parts) < 2:
        await message.answer(
            "📝 Використання: /createinvite &lt;назва_групи&gt; [кількість_використань] [дні_дії]\n\n"
            "Приклад:\n"
            "/createinvite Команда продажів\n"
            "/createinvite Команда продажів 5 7\n\n"
            "Параметри:\n"
            "• кількість_використань - скільки разів можна використати (за замовчуванням 10)\n"
            "• дні_дії - через скільки днів закінчиться (за замовчуванням 30)"
        )
        return
    
    group_name = command_parts[1].strip()
    max_uses = 10
    expires_days = 30
    
    if len(command_parts) >= 3:
        try:
            max_uses = int(command_parts[2])
        except ValueError:
            pass
    
    if len(command_parts) >= 4:
        try:
            expires_days = int(command_parts[3])
        except ValueError:
            pass
    
    # Шукаємо групу
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM groups WHERE name = ?", (group_name,))
    group = cursor.fetchone()
    conn.close()
    
    if not group:
        await message.answer(f"❌ Група '{group_name}' не знайдена.")
        return
    
    group_id, _ = group
    
    # Перевіряємо права
    if not is_group_admin(group_id, user_id):
        await message.answer("❌ У вас немає прав адміністратора в цій групі.")
        return
    
    # Створюємо запрошення
    invite_code = create_group_invite(group_id, user_id, max_uses, expires_days)
    
    if invite_code:
        await message.answer(
            f"✅ Код запрошення створено!\n\n"
            f"📋 Група: {group_name}\n"
            f"🔑 Код: <code>{invite_code}</code>\n"
            f"📊 Максимум використань: {max_uses}\n"
            f"⏰ Дійсний: {expires_days} днів\n\n"
            f"Надішліть цей код користувачу:\n"
            f"<code>/joingroup {invite_code}</code>",
            parse_mode="HTML"
        )
    else:
        await message.answer("❌ Помилка при створенні коду запрошення.")


@router.message(Command("invites"))
async def cmd_invites(message: Message):
    """Показує активні запрошення для груп користувача"""
    command_parts = message.text.split(maxsplit=1)
    user_id = str(message.from_user.id)
    
    group_name = command_parts[1].strip() if len(command_parts) > 1 else None
    
    if group_name:
        # Показуємо запрошення для конкретної групи
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT id, name FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()
        conn.close()
        
        if not group:
            await message.answer(f"❌ Група '{group_name}' не знайдена.")
            return
        
        group_id, _ = group
        
        if not is_group_admin(group_id, user_id):
            await message.answer("❌ У вас немає прав адміністратора в цій групі.")
            return
        
        invites = get_group_invites(group_id)
        
        if not invites:
            await message.answer(f"📭 Немає активних запрошень для групи '{group_name}'.")
            return
        
        text = f"📋 Активні запрошення для групи '{group_name}':\n\n"
        for invite_code, created_by, max_uses, current_uses, expires_at_str in invites:
            remaining = max_uses - current_uses
            text += f"🔑 <code>{invite_code}</code>\n"
            text += f"   Використано: {current_uses}/{max_uses} (залишилось: {remaining})\n"
            if expires_at_str:
                import datetime
                expires_at = datetime.datetime.fromisoformat(expires_at_str)
                text += f"   Дійсний до: {expires_at.strftime('%d.%m.%Y %H:%M')}\n"
            text += "\n"
        
        await message.answer(text, parse_mode="HTML")
    else:
        # Показуємо запрошення для всіх груп користувача, де він адмін
        user_groups = get_user_groups(user_id)
        admin_groups = [g for g in user_groups if is_group_admin(g[0], user_id)]
        
        if not admin_groups:
            await message.answer(
                "❌ Ви не є адміністратором жодної групи.\n\n"
                "Використання: /invites &lt;назва_групи&gt;"
            )
            return
        
        text = "📋 Активні запрошення:\n\n"
        has_invites = False
        
        for group_id, group_name in admin_groups:
            invites = get_group_invites(group_id)
            if invites:
                has_invites = True
                text += f"📌 {group_name}:\n"
                for invite_code, created_by, max_uses, current_uses, expires_at_str in invites:
                    remaining = max_uses - current_uses
                    text += f"  🔑 <code>{invite_code}</code> ({current_uses}/{max_uses})\n"
                text += "\n"
        
        if not has_invites:
            text = "📭 Немає активних запрошень.\n\nСтворіть запрошення через /createinvite"
        
        await message.answer(text, parse_mode="HTML")
