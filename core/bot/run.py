import asyncio
import logging
import os

import django
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from core.bot.config import BotConfig, load_bot_config
from core.bot.handlers import register_handlers
from core.bot.middlewares.config import ConfigMiddleware


def setup_django() -> None:
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'web_asao_web.settings')
    django.setup()


async def start_bot(token: str) -> None:
    config = load_bot_config()

    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )

    dp = Dispatcher()

    register_handlers(dp)
    dp.message.middleware(ConfigMiddleware(config))

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    )

    setup_django()

    cfg: BotConfig = load_bot_config()
    asyncio.run(start_bot(cfg.token))


if __name__ == '__main__':
    main()
