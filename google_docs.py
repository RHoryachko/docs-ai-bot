import re
import requests
from typing import Optional
from config import GOOGLE_DOCS_API_KEY


def extract_doc_id_from_url(url: str) -> Optional[str]:
    """Витягує ID документа з Google Docs URL"""
    # Формати URL:
    # https://docs.google.com/document/d/DOC_ID/edit
    # https://docs.google.com/document/d/DOC_ID
    pattern = r'/document/d/([a-zA-Z0-9-_]+)'
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    return None


def get_document_content(doc_id: str) -> Optional[str]:
    """
    Отримує текст документа з Google Docs через API
    Документ має бути доступний для всіх з посиланням (Anyone with the link)
    """
    if not GOOGLE_DOCS_API_KEY:
        # Якщо API ключ не налаштований, використовуємо експорт через HTML
        return get_document_content_fallback(doc_id)
    
    try:
        # Використовуємо Google Docs API
        url = f"https://docs.googleapis.com/v1/documents/{doc_id}"
        params = {"key": GOOGLE_DOCS_API_KEY}
        
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        # Витягуємо текст з документа
        content_parts = []
        if "body" in data and "content" in data["body"]:
            for element in data["body"]["content"]:
                if "paragraph" in element:
                    paragraph = element["paragraph"]
                    if "elements" in paragraph:
                        for elem in paragraph["elements"]:
                            if "textRun" in elem and "content" in elem["textRun"]:
                                content_parts.append(elem["textRun"]["content"])
        
        return "".join(content_parts).strip()
    except Exception as e:
        print(f"Помилка при отриманні документа через API: {e}")
        # Fallback до HTML експорту
        return get_document_content_fallback(doc_id)


def get_document_content_fallback(doc_id: str) -> Optional[str]:
    """
    Альтернативний спосіб отримання тексту через експорт у форматі txt
    Працює для документів, доступних за посиланням
    """
    try:
        export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
        response = requests.get(export_url, timeout=10)
        response.raise_for_status()
        return response.text.strip()
    except Exception as e:
        print(f"Помилка при отриманні документа через експорт: {e}")
        return None


def extract_structure_from_template(template_content: str) -> str:
    """
    Витягує тільки структуру фінального звіту (частина 2) з шаблону
    Якщо шаблон містить всі 3 частини, витягує тільки структуру
    Якщо шаблон містить тільки структуру - повертає як є
    """
    lines = template_content.split('\n')
    structure_lines = []
    in_structure_section = False
    structure_started = False
    
    # Шукаємо секцію "СТРУКТУРА" або "СТРУКТУРА ФІНАЛЬНОГО ЗВІТУ"
    for i, line in enumerate(lines):
        line_upper = line.upper().strip()
        
        # Початок секції структури
        if 'СТРУКТУРА' in line_upper and ('ФІНАЛЬНОГО' in line_upper or 'ЗВІТУ' in line_upper):
            in_structure_section = True
            structure_started = True
            continue
        
        # Якщо знайшли інші секції після структури (МЕТА, ТОН, ПРАВИЛА, ФОРМАТ) - зупиняємося
        if structure_started and (
            line_upper.startswith('МЕТА') or 
            line_upper.startswith('ТОН') or 
            'ПРАВИЛА' in line_upper or 
            'ФОРМАТ' in line_upper or
            'ОБОВ\'ЯЗКОВО' in line_upper
        ):
            break
        
        # Збираємо рядки структури
        if in_structure_section:
            structure_lines.append(line)
    
    # Якщо знайшли секцію структури - повертаємо її
    if structure_lines:
        return '\n'.join(structure_lines).strip()
    
    # Якщо не знайшли окрему секцію, але є заголовки - повертаємо весь контент
    # (припускаємо, що шаблон містить тільки структуру)
    has_headings = any(line.strip().startswith('#') or line.strip().startswith('1.') for line in lines)
    if has_headings:
        return template_content.strip()
    
    # Якщо нічого не знайдено - повертаємо весь контент
    return template_content.strip()


def extract_template_structure(template_content: str) -> str:
    """
    Витягує структуру шаблону (заголовки та основні пункти) для показу користувачу
    """
    lines = template_content.split('\n')
    structure = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Заголовки (# ## ###)
        if line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            text = line.lstrip('#').strip()
            if text:
                structure.append(('heading', level, text))
        # Марковані списки на верхньому рівні
        elif line.startswith('- ') or line.startswith('* '):
            text = line[2:].strip()
            if text and len(structure) > 0 and structure[-1][0] == 'heading':
                # Додаємо тільки перші кілька пунктів списку після заголовка
                if text not in [item[2] for item in structure if item[0] == 'list_item']:
                    structure.append(('list_item', text))
        # Нумеровані списки на верхньому рівні
        elif re.match(r'^\d+\.\s', line):
            text = re.sub(r'^\d+\.\s', '', line).strip()
            if text and len(structure) > 0 and structure[-1][0] == 'heading':
                if text not in [item[2] for item in structure if item[0] == 'list_item']:
                    structure.append(('list_item', text))
    
    # Формуємо текст структури
    result = []
    for item in structure:
        if item[0] == 'heading':
            level, text = item[1], item[2]
            prefix = '  ' * (level - 1) + '📌' if level <= 3 else '  ' * (level - 1) + '•'
            result.append(f"{prefix} {text}")
        elif item[0] == 'list_item':
            result.append(f"  • {item[1]}")
    
    return '\n'.join(result) if result else "Структура шаблону не знайдена"
