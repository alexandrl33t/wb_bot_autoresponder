from telegram import ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from typing import List, Optional


class MainKeyboards:
    """Основные клавиатуры бота"""

    # Кнопки главного меню
    START_BOT = "🚀 Запустить бота"
    ADD_CABINET = "📂 Добавить кабинет"
    MY_CABINETS = "📋 Мои кабинеты"
    ABOUT = "💡 О боте"
    CLOSE = "🚪 Закрыть"

    # Кнопки отмены
    CANCEL = "❌ Отмена"
    BACK = "⬅️ Назад"

    # Кнопки оплаты
    BUY_RESPONSES = "💳 Купить ответы"
    BUY_SUBSCRIPTION = "📅 Подписка"

    # Кнопки для кабинетов
    ADD_REVIEWS = "➕ Добавить отзывы"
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
                [MainKeyboards.ADD_CABINET, MainKeyboards.MY_CABINETS],
                [MainKeyboards.ABOUT, MainKeyboards.CLOSE],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_cancel_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура с кнопкой отмены"""
        return ReplyKeyboardMarkup([[MainKeyboards.CANCEL]], resize_keyboard=True)

    @staticmethod
    def get_back_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура с кнопкой назад"""
        return ReplyKeyboardMarkup([[MainKeyboards.BACK]], resize_keyboard=True)

    @staticmethod
    def get_payment_type_keyboard() -> ReplyKeyboardMarkup:
        """Выбор типа оплаты"""
        return ReplyKeyboardMarkup(
            [
                [MainKeyboards.BUY_RESPONSES],
                [MainKeyboards.BUY_SUBSCRIPTION],
                [MainKeyboards.BACK],
            ],
            resize_keyboard=True,
        )


class PaymentKeyboards:
    """Клавиатуры для оплаты"""

    # Пакеты ответов
    PACK_100 = "📦 100 ответов — 2000 ₽"
    PACK_500 = "📦 500 ответов — 8000 ₽"
    PACK_1000 = "📦 1000 ответов — 15000 ₽"

    # Подписки
    SUB_1M = "📅 1 месяц — 3000 ₽"
    SUB_3M = "📅 3 месяца — 7500 ₽"
    SUB_12M = "📅 12 месяцев — 30000 ₽"

    @staticmethod
    def get_response_packs_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура с пакетами ответов"""
        return ReplyKeyboardMarkup(
            [
                [PaymentKeyboards.PACK_100],
                [PaymentKeyboards.PACK_500],
                [PaymentKeyboards.PACK_1000],
                [MainKeyboards.BACK],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_subscription_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура с подписками"""
        return ReplyKeyboardMarkup(
            [
                [PaymentKeyboards.SUB_1M],
                [PaymentKeyboards.SUB_3M],
                [PaymentKeyboards.SUB_12M],
                [MainKeyboards.BACK],
            ],
            resize_keyboard=True,
        )


class CabinetKeyboards:
    """Клавиатуры для работы с кабинетами"""

    @staticmethod
    def get_cabinet_actions_keyboard() -> ReplyKeyboardMarkup:
        """Действия с кабинетом"""
        return ReplyKeyboardMarkup(
            [
                [MainKeyboards.ADD_REVIEWS],
                [MainKeyboards.CABINET_SETTINGS],
                [MainKeyboards.BACK],
            ],
            resize_keyboard=True,
        )

    @staticmethod
    def get_cabinets_list_keyboard(cabinets: List[dict]) -> List[InlineKeyboardMarkup]:
        """Список кабинетов с кнопками действий"""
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


class DemoKeyboards:
    """Клавиатуры для демонстрации"""

    @staticmethod
    def get_demo_keyboard() -> ReplyKeyboardMarkup:
        """Клавиатура после демонстрации"""
        return ReplyKeyboardMarkup(
            [[MainKeyboards.ADD_CABINET]], resize_keyboard=True, one_time_keyboard=True
        )
