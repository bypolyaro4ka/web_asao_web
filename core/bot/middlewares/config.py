from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from core.bot.config import BotConfig


class ConfigMiddleware(BaseMiddleware):
    def __init__(self, config: BotConfig) -> None:
        super().__init__()
        self._config = config

    async def __call__(
            self,
            handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
            event: TelegramObject,
            data: Dict[str, Any],
    ) -> Any:
        data['config'] = self._config
        return await handler(event, data)
