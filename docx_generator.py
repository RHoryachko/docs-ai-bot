from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import re
from typing import List


def markdown_to_docx(markdown_text: str, template_name: str) -> bytes:
    """
    Конвертує Markdown текст у DOCX документ з форматуванням
    """
    doc = Document()
    
    # Додаємо заголовок
    title = doc.add_heading(f'Звіт за шаблоном: {template_name}', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Розбиваємо текст на рядки
    lines = markdown_text.split('\n')
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        
        # Пропускаємо порожні рядки
        if not line:
            doc.add_paragraph()
            i += 1
            continue
        
        # Заголовки (# ## ###)
        if line.startswith('###'):
            text = line[3:].strip()
            doc.add_heading(text, level=3)
        elif line.startswith('##'):
            text = line[2:].strip()
            doc.add_heading(text, level=2)
        elif line.startswith('#'):
            text = line[1:].strip()
            doc.add_heading(text, level=1)
        
        # Марковані списки (- або *)
        elif line.startswith('- ') or line.startswith('* '):
            items = []
            while i < len(lines) and (lines[i].strip().startswith('- ') or lines[i].strip().startswith('* ')):
                item_text = lines[i].strip()[2:].strip()
                items.append(item_text)
                i += 1
            i -= 1  # Повертаємося на один крок назад
            
            for item in items:
                p = doc.add_paragraph(style='List Bullet')
                # Обробляємо жирний текст в елементах списку
                format_text_in_paragraph(p, item)
        
        # Нумеровані списки (1. 2. тощо)
        elif re.match(r'^\d+\.\s', line):
            items = []
            while i < len(lines) and re.match(r'^\d+\.\s', lines[i].strip()):
                item_text = re.sub(r'^\d+\.\s', '', lines[i].strip())
                items.append(item_text)
                i += 1
            i -= 1  # Повертаємося на один крок назад
            
            for item in items:
                p = doc.add_paragraph(style='List Number')
                # Обробляємо жирний текст в елементах списку
                format_text_in_paragraph(p, item)
        
        # Звичайний текст
        else:
            p = doc.add_paragraph()
            format_text_in_paragraph(p, line)
        
        i += 1
    
    # Зберігаємо документ у байтах
    import io
    docx_bytes = io.BytesIO()
    doc.save(docx_bytes)
    docx_bytes.seek(0)
    return docx_bytes.getvalue()


def format_text_in_paragraph(paragraph, text: str):
    """
    Додає форматування до параграфу (жирний текст, курсив)
    """
    # Видаляємо існуючий текст
    paragraph.clear()
    
    if not text:
        return paragraph
    
    # Використовуємо регулярні вирази для знаходження форматування
    # Спочатку обробляємо жирний текст **текст**
    parts = []
    last_pos = 0
    
    # Знаходимо всі жирні фрагменти
    bold_matches = list(re.finditer(r'\*\*(.*?)\*\*', text))
    
    if bold_matches:
        for match in bold_matches:
            # Додаємо текст до жирного фрагменту
            if last_pos < match.start():
                normal_text = text[last_pos:match.start()]
                if normal_text:
                    parts.append(('normal', normal_text))
            
            # Додаємо жирний текст
            bold_text = match.group(1)
            parts.append(('bold', bold_text))
            last_pos = match.end()
        
        # Додаємо залишок тексту після останнього жирного фрагменту
        if last_pos < len(text):
            normal_text = text[last_pos:]
            if normal_text:
                parts.append(('normal', normal_text))
    else:
        # Якщо немає жирного тексту, перевіряємо курсив
        italic_matches = list(re.finditer(r'(?<!\*)\*(?!\*)(.*?)(?<!\*)\*(?!\*)', text))
        
        if italic_matches:
            for match in italic_matches:
                if last_pos < match.start():
                    normal_text = text[last_pos:match.start()]
                    if normal_text:
                        parts.append(('normal', normal_text))
                
                italic_text = match.group(1)
                parts.append(('italic', italic_text))
                last_pos = match.end()
            
            if last_pos < len(text):
                normal_text = text[last_pos:]
                if normal_text:
                    parts.append(('normal', normal_text))
        else:
            # Немає форматування
            parts = [('normal', text)]
    
    # Додаємо частини до параграфу
    for part_type, part_text in parts:
        if part_text:  # Перевіряємо, що текст не порожній
            run = paragraph.add_run(part_text)
            if part_type == 'bold':
                run.bold = True
            elif part_type == 'italic':
                run.italic = True
    
    return paragraph
