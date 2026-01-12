import sqlite3
from typing import List, Tuple, Optional
from config import DATABASE_PATH


def init_database():
    """Ініціалізує базу даних та створює таблицю шаблонів"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            google_doc_id TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.commit()
    conn.close()


def add_template(name: str, google_doc_id: str) -> bool:
    """Додає новий шаблон до бази даних"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO templates (name, google_doc_id) VALUES (?, ?)",
            (name, google_doc_id)
        )
        
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False  # Шаблон з такою назвою вже існує


def get_all_templates() -> List[Tuple[int, str, str]]:
    """Повертає список всіх шаблонів"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name, google_doc_id FROM templates ORDER BY name")
    templates = cursor.fetchall()
    
    conn.close()
    return templates


def get_template_by_id(template_id: int) -> Optional[Tuple[int, str, str]]:
    """Повертає шаблон за ID"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, name, google_doc_id FROM templates WHERE id = ?",
        (template_id,)
    )
    template = cursor.fetchone()
    
    conn.close()
    return template


def get_template_by_name(name: str) -> Optional[Tuple[int, str, str]]:
    """Повертає шаблон за назвою"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, name, google_doc_id FROM templates WHERE name = ?",
        (name,)
    )
    template = cursor.fetchone()
    
    conn.close()
    return template
