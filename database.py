import sqlite3
from typing import List, Tuple, Optional
from config import DATABASE_PATH


def init_database():
    """Ініціалізує базу даних та створює всі необхідні таблиці"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Таблиця груп
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Таблиця адміністраторів груп
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_admins (
            group_id INTEGER NOT NULL,
            user_id TEXT NOT NULL,
            PRIMARY KEY (group_id, user_id),
            FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
        )
    """)
    
    # Таблиця членів груп
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_members (
            group_id INTEGER NOT NULL,
            user_id TEXT NOT NULL,
            PRIMARY KEY (group_id, user_id),
            FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
        )
    """)
    
    # Таблиця запрошень до груп
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_invites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            invite_code TEXT NOT NULL UNIQUE,
            created_by TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP,
            max_uses INTEGER DEFAULT 1,
            current_uses INTEGER DEFAULT 0,
            FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
        )
    """)
    
    # Створюємо таблицю шаблонів (якщо не існує)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            google_doc_id TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Міграція: додаємо колонку group_id, якщо її немає
    try:
        cursor.execute("ALTER TABLE templates ADD COLUMN group_id INTEGER")
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_templates_group_id 
            ON templates(group_id)
        """)
    except sqlite3.OperationalError:
        # Колонка вже існує, пропускаємо
        pass
    
    # Міграція: оновлюємо обмеження унікальності
    # Спочатку перевіряємо, чи існує старе обмеження
    cursor.execute("""
        SELECT sql FROM sqlite_master 
        WHERE type='table' AND name='templates'
    """)
    table_sql = cursor.fetchone()
    
    if table_sql and 'UNIQUE(name, group_id)' not in table_sql[0]:
        # Видаляємо старе обмеження UNIQUE на name, якщо воно є
        try:
            # SQLite не підтримує DROP CONSTRAINT, тому створюємо нову таблицю
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS templates_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    google_doc_id TEXT NOT NULL,
                    group_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE,
                    UNIQUE(name, group_id)
                )
            """)
            
            # Копіюємо дані
            cursor.execute("""
                INSERT INTO templates_new (id, name, google_doc_id, created_at, group_id)
                SELECT id, name, google_doc_id, created_at, group_id 
                FROM templates
            """)
            
            # Видаляємо стару таблицю
            cursor.execute("DROP TABLE templates")
            
            # Перейменовуємо нову таблицю
            cursor.execute("ALTER TABLE templates_new RENAME TO templates")
        except sqlite3.OperationalError as e:
            # Якщо щось пішло не так, просто продовжуємо
            print(f"Міграція таблиці templates: {e}")
    
    conn.commit()
    conn.close()


# ========== ФУНКЦІЇ ДЛЯ РОБОТИ З ГРУПАМИ ==========

def create_group(name: str) -> Optional[int]:
    """Створює нову групу та повертає її ID"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("INSERT INTO groups (name) VALUES (?)", (name,))
        group_id = cursor.lastrowid
        
        conn.commit()
        conn.close()
        return group_id
    except sqlite3.IntegrityError:
        return None  # Група з такою назвою вже існує


def add_group_admin(group_id: int, user_id: str) -> bool:
    """Додає адміністратора до групи"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO group_admins (group_id, user_id) VALUES (?, ?)",
            (group_id, str(user_id))
        )
        
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False  # Адміністратор вже існує


def add_group_member(group_id: int, user_id: str) -> bool:
    """Додає користувача до групи"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO group_members (group_id, user_id) VALUES (?, ?)",
            (group_id, str(user_id))
        )
        
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False  # Користувач вже в групі


def is_group_admin(group_id: int, user_id: str) -> bool:
    """Перевіряє, чи є користувач адміністратором групи"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT 1 FROM group_admins WHERE group_id = ? AND user_id = ?",
        (group_id, str(user_id))
    )
    result = cursor.fetchone()
    
    conn.close()
    return result is not None


def is_group_member(group_id: int, user_id: str) -> bool:
    """Перевіряє, чи є користувач членом групи"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
        (group_id, str(user_id))
    )
    result = cursor.fetchone()
    
    conn.close()
    return result is not None


def get_user_groups(user_id: str) -> List[Tuple[int, str]]:
    """Повертає список груп, до яких належить користувач"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT DISTINCT g.id, g.name 
        FROM groups g
        INNER JOIN group_members gm ON g.id = gm.group_id
        WHERE gm.user_id = ?
        ORDER BY g.name
    """, (str(user_id),))
    
    groups = cursor.fetchall()
    conn.close()
    return groups


def get_group_by_id(group_id: int) -> Optional[Tuple[int, str]]:
    """Повертає групу за ID"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name FROM groups WHERE id = ?", (group_id,))
    group = cursor.fetchone()
    
    conn.close()
    return group


# ========== ФУНКЦІЇ ДЛЯ РОБОТИ З ШАБЛОНАМИ ==========

def add_template(name: str, google_doc_id: str, group_id: int) -> bool:
    """Додає новий шаблон до бази даних (обов'язково прив'язаний до групи)"""
    if group_id is None:
        return False  # Шаблони можуть бути тільки в групах
    
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO templates (name, google_doc_id, group_id) VALUES (?, ?, ?)",
            (name, google_doc_id, group_id)
        )
        
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False  # Шаблон з такою назвою вже існує в цій групі


def get_all_templates(group_id: Optional[int] = None) -> List[Tuple[int, str, str, Optional[int]]]:
    """Повертає список шаблонів (для конкретної групи або всі з груп)"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    if group_id is not None:
        cursor.execute(
            "SELECT id, name, google_doc_id, group_id FROM templates WHERE group_id = ? ORDER BY name",
            (group_id,)
        )
    else:
        # Повертаємо всі шаблони з груп (шаблони тільки в групах)
        cursor.execute(
            "SELECT id, name, google_doc_id, group_id FROM templates WHERE group_id IS NOT NULL ORDER BY name"
        )
    
    templates = cursor.fetchall()
    conn.close()
    return templates


def get_templates_for_user(user_id: str) -> List[Tuple[int, str, str, Optional[int]]]:
    """Повертає список шаблонів, доступних користувачу (тільки з його груп)"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT DISTINCT t.id, t.name, t.google_doc_id, t.group_id
        FROM templates t
        INNER JOIN group_members gm ON t.group_id = gm.group_id
        WHERE gm.user_id = ?
        ORDER BY t.name
    """, (str(user_id),))
    
    templates = cursor.fetchall()
    conn.close()
    return templates


def get_template_by_id(template_id: int) -> Optional[Tuple[int, str, str, Optional[int]]]:
    """Повертає шаблон за ID"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, name, google_doc_id, group_id FROM templates WHERE id = ?",
        (template_id,)
    )
    template = cursor.fetchone()
    
    conn.close()
    return template


def get_template_by_name(name: str, group_id: Optional[int] = None) -> Optional[Tuple[int, str, str, Optional[int]]]:
    """Повертає шаблон за назвою (в межах групи або глобальний)"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, name, google_doc_id, group_id FROM templates WHERE name = ? AND (group_id = ? OR (? IS NULL AND group_id IS NULL))",
        (name, group_id, group_id)
    )
    template = cursor.fetchone()
    
    conn.close()
    return template


# ========== ФУНКЦІЇ ДЛЯ РОБОТИ З ЗАПРОШЕННЯМИ ==========

def create_group_invite(group_id: int, created_by: str, max_uses: int = 10, expires_days: int = 30) -> Optional[str]:
    """Створює код запрошення для групи"""
    import secrets
    import datetime
    
    # Генеруємо унікальний код (8 символів)
    invite_code = secrets.token_urlsafe(6).upper()[:8]
    
    # Обчислюємо дату закінчення
    expires_at = datetime.datetime.now() + datetime.timedelta(days=expires_days)
    
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO group_invites (group_id, invite_code, created_by, expires_at, max_uses)
            VALUES (?, ?, ?, ?, ?)
        """, (group_id, invite_code, str(created_by), expires_at.isoformat(), max_uses))
        
        conn.commit()
        conn.close()
        return invite_code
    except sqlite3.IntegrityError:
        # Якщо код вже існує, генеруємо новий
        return create_group_invite(group_id, created_by, max_uses, expires_days)


def use_invite_code(invite_code: str, user_id: str) -> Optional[int]:
    """
    Використовує код запрошення та додає користувача до групи
    Повертає group_id якщо успішно, None якщо помилка
    """
    import datetime
    
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Знаходимо запрошення
    cursor.execute("""
        SELECT id, group_id, expires_at, max_uses, current_uses
        FROM group_invites
        WHERE invite_code = ?
    """, (invite_code.upper(),))
    
    invite = cursor.fetchone()
    
    if not invite:
        conn.close()
        return None
    
    invite_id, group_id, expires_at_str, max_uses, current_uses = invite
    
    # Перевіряємо термін дії
    if expires_at_str:
        expires_at = datetime.datetime.fromisoformat(expires_at_str)
        if datetime.datetime.now() > expires_at:
            conn.close()
            return None
    
    # Перевіряємо кількість використань
    if current_uses >= max_uses:
        conn.close()
        return None
    
    # Перевіряємо, чи користувач вже в групі
    if is_group_member(group_id, user_id):
        conn.close()
        return None
    
    # Додаємо користувача до групи
    if add_group_member(group_id, user_id):
        # Оновлюємо лічильник використань
        cursor.execute("""
            UPDATE group_invites
            SET current_uses = current_uses + 1
            WHERE id = ?
        """, (invite_id,))
        
        conn.commit()
        conn.close()
        return group_id
    
    conn.close()
    return None


def get_group_invites(group_id: int) -> List[Tuple[str, str, int, int, str]]:
    """Повертає список активних запрошень для групи"""
    import datetime
    
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT invite_code, created_by, max_uses, current_uses, expires_at
        FROM group_invites
        WHERE group_id = ?
        ORDER BY created_at DESC
    """, (group_id,))
    
    invites = cursor.fetchall()
    conn.close()
    
    # Фільтруємо за терміном дії
    active_invites = []
    now = datetime.datetime.now()
    
    for invite in invites:
        invite_code, created_by, max_uses, current_uses, expires_at_str = invite
        if expires_at_str:
            expires_at = datetime.datetime.fromisoformat(expires_at_str)
            if now > expires_at:
                continue
        
        if current_uses >= max_uses:
            continue
        
        active_invites.append(invite)
    
    return active_invites
