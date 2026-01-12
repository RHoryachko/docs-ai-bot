import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot Token
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# OpenAI API Key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Google Docs API
GOOGLE_DOCS_API_KEY = os.getenv("GOOGLE_DOCS_API_KEY", "")

# Admin Telegram User ID (для команди /addtemplate)
ADMIN_USER_ID = os.getenv("ADMIN_USER_ID", "")

# Database
DATABASE_PATH = "templates.db"
