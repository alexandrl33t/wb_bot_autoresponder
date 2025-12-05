# --- ДОБАВЬТЕ/ИЗМЕНИТЕ в файле src/keyboards/main.py ---

from telegram import ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from typing import List


class MainKeyboards:
    """Основные клавиатуры бота"""

    START_BOT = "🚀 Запустить бота"
    ADD_CABINET = "📂 Добавить кабинет"
    MY_CABINETS = "📋 Мои кабинеты"
    UPDATE_CABINET = "🔄 Обновить кабинет"
    ABOUT = "💡 О боте"
    CLOSE = "🚪 Закрыть"

    CANCEL = "❌ Отмена"
    BACK = "⬅️ Назад"

    BUY_RESPONSES = "💳 Купить ответы"

    CABINET_SETTINGS = "⚙️ Настройки"

    @staticmethod
    def get_start_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура для экрана запуска"""
        return ReplyKeyboardMarkup(
            [[MainKeyboards.START_BOT]], resize_keyboard=True, one_time_keyboard=True
        )

    @staticmethod
    def get_main_menu_keyboard() -> ReplyKeyboardMarkup:
        """Главное меню после запуска"""
        return ReplyKeyboardMarkup(
            [
                [
                    # MainKeyboards.BUY_RESPONSES, TODO: в будущем раскомментить как будет яснокак продаем
                    MainKeyboards.ADD_CABINET
                ],
                [MainKeyboards.MY_CABINETS],
                [MainKeyboards.ABOUT],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_cancel_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура с кнопкой отмены"""
        return ReplyKeyboardMarkup([[MainKeyboards.CANCEL]], resize_keyboard=True)

    @staticmethod
    def get_back_keyboard() -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup([[MainKeyboards.BACK]], resize_keyboard=True)


class PaymentKeyboards:
    """Клавиатуры для покупки пакетов ответов"""

    PACK_500 = "📦 500 ответов — 1000 ₽"
    PACK_3000 = "📦 3000 ответов — 4500 ₽"
    PACK_5000 = "📦 5000 ответов — 6000 ₽"
    PACK_20000 = "📦 20000 ответов — 15000 ₽"

    @staticmethod
    def get_response_packs_keyboard() -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            [
                [PaymentKeyboards.PACK_500],
                [PaymentKeyboards.PACK_3000],
                [PaymentKeyboards.PACK_5000],
                [PaymentKeyboards.PACK_20000],
                [MainKeyboards.CANCEL],
            ],
            resize_keyboard=True,
        )


class CabinetKeyboards:
    """Клавиатуры для кабинетов"""

    UPDATE_TOKEN = "🔑 Обновить токен"  # ← НОВОЕ

    @staticmethod
    def get_cabinet_actions_keyboard() -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            [
                [MainKeyboards.BUY_RESPONSES],
                [MainKeyboards.CABINET_SETTINGS],
                [MainKeyboards.BACK],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_update_actions_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура действий с выбранным кабинетом"""
        return ReplyKeyboardMarkup(
            [
                [CabinetKeyboards.UPDATE_TOKEN],
                [MainKeyboards.BACK, MainKeyboards.CANCEL],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_cabinets_list_keyboard(cabinets: List[dict]) -> List[InlineKeyboardMarkup]:
        keyboards = []
        for cabinet in cabinets:
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "➕ Добавить отзывы",
                            callback_data=f"add_reviews_{cabinet['id']}",
                        ),
                        InlineKeyboardButton(
                            "⚙️ Настройки",
                            callback_data=f"cabinet_settings_{cabinet['id']}",
                        ),
                    ]
                ]
            )
            keyboards.append(keyboard)
        return keyboards

    @staticmethod
    def controls(cabinet_id: int, active: bool, comments_enabled: bool):
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "🔑 Обновить токен",
                        callback_data=f"cab_update_token_{cabinet_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "⏸ Пауза" if active else "▶️ Возобновить",
                        callback_data=f"cab_toggle_pause_{cabinet_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"💬 Отвечать на отзывы только с комментариями: {'Да' if comments_enabled else 'Нет'}",
                        callback_data=f"cab_toggle_comments_{cabinet_id}",
                    )
                ],
            ]
        )


class DemoKeyboards:
    """Клавиатуры для демонстрации"""

    @staticmethod
    def get_demo_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура после демонстрации"""
        return ReplyKeyboardMarkup(
            [[MainKeyboards.ADD_CABINET]], resize_keyboard=True, one_time_keyboard=True
        )
