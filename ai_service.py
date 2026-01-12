from openai import AsyncOpenAI
import httpx
from config import OPENAI_API_KEY
from typing import Optional


async def generate_report(template_content: str, draft_text: str) -> Optional[str]:
    """
    Генерує структурований звіт на основі шаблону та чернетки
    """
    if not OPENAI_API_KEY:
        return "Помилка: OpenAI API ключ не налаштований"
    
    # Створюємо асинхронний httpx клієнт явно, щоб уникнути проблем з proxies
    http_client = httpx.AsyncClient(timeout=60.0)
    client = AsyncOpenAI(api_key=OPENAI_API_KEY, http_client=http_client)
    
    system_prompt = """Ти - професійний асистент, який перетворює хаотичні чернетки звітів у структуровані менеджерські звіти.

Твоя задача:
1. Прочитати шаблон звіту (інструкцію)
2. Проаналізувати чернетку користувача
3. Сформувати фінальний звіт строго за структурою шаблону
4. Дотримуватися тону, вказаного в шаблоні
5. НЕ вигадувати цифри або факти
6. Явно позначати відсутні дані
7. Узагальнювати та структурувати хаотичний текст

Важливо:
- Строго дотримуйся структури з шаблону
- Використовуй тільки інформацію з чернетки
- Не додавай інформацію, якої немає в чернетці
- Якщо щось відсутнє, явно вкажи це"""

    user_prompt = f"""ШАБЛОН ЗВІТУ:
{template_content}

ЧЕРНЕТКА КОРИСТУВАЧА:
{draft_text}

Створи структурований звіт за шаблоном вище.

ВАЖЛИВО: Поверни звіт у форматі Markdown з форматуванням:
- Використовуй заголовки (# ## ###) для секцій
- Використовуй марковані списки (- або *) для пунктів
- Використовуй жирний текст (**текст**) для важливих моментів
- Використовуй нумеровані списки (1. 2. 3.) для послідовностей
- Додавай порожні рядки між секціями для читабельності"""
    
    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",  # Використовуємо більш доступну модель
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.3,  # Низька температура для більш структурованих результатів
            max_tokens=2000
        )
        
        result = response.choices[0].message.content
        await http_client.aclose()  # Закриваємо клієнт
        return result
    except Exception as e:
        await http_client.aclose()  # Закриваємо клієнт навіть при помилці
        return f"Помилка при генерації звіту: {str(e)}"
