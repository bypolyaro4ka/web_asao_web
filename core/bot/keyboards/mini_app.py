from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo


def build_mini_app_keyboard(mini_app_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text='Открыть АСАО',
                    web_app=WebAppInfo(url=mini_app_url),
                )
            ]
        ]
    )
