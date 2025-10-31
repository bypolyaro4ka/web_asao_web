from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class BotConfig:
    token: str
    mini_app_url: str


def load_bot_config() -> BotConfig:
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        raise RuntimeError(
            'TELEGRAM_BOT_TOKEN environment variable is required to run the bot'
        )

    mini_app_url = settings.TELEGRAM_MINI_APP_URL
    return BotConfig(token=token, mini_app_url=mini_app_url)
