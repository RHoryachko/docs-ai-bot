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
