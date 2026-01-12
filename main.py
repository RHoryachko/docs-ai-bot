import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from config import BOT_TOKEN
from database import init_database
from handlers import router

# Налаштування логування
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """Головна функція запуску бота"""
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN не встановлено! Додайте його до .env файлу.")
        return
    
    # Ініціалізуємо базу даних
    init_database()
    logger.info("База даних ініціалізована")
    
    # Створюємо бота та диспетчер
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    dp = Dispatcher()
    
    # Реєструємо роутер з handlers
    dp.include_router(router)
    
    # Запускаємо бота
    logger.info("Бот запущено")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот зупинено")
