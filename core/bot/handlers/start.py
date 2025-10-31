from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from core.bot.config import BotConfig
from core.bot.keyboards.mini_app import build_mini_app_keyboard

router = Router(name='start')

WELCOME_MESSAGE = (
    '👋 Добро пожаловать в АСАО!\n'
    'Нажмите кнопку ниже, чтобы открыть мини-приложение и продолжить работу.'
)


@router.message(CommandStart())
async def handle_start(message: Message, config: BotConfig) -> None:
    await message.answer(
        WELCOME_MESSAGE,
        reply_markup=build_mini_app_keyboard(config.mini_app_url),
    )
