from telegram import Update
from telegram.ext import ContextTypes
from src.keyboards.main import MainKeyboards, DemoKeyboards
from src.services.cabinet_service import CabinetService
from src.services.user_service import UserService
from src.utils.database import get_db_session
import logging

logger = logging.getLogger(__name__)


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    chat = update.effective_chat

    # Получаем или создаем пользователя
    db = get_db_session()
    try:
        user_service = UserService(db)
        db_user = user_service.get_or_create_user(
            telegram_user_id=user.id,
            full_name=user.full_name or "Пользователь",
            username=user.username,
        )

        # Проверяем, есть ли у пользователя кабинеты
        cabinets = user_service.get_user_cabinets(db_user.id)

        if not cabinets:
            # Показываем оффер и демонстрацию
            await show_start_offer(update, context)
        else:
            # Показываем главное меню
            await show_main_menu(update, context)

    except Exception as e:
        logger.error(f"Error in start handler: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте позже.",
            reply_markup=MainKeyboards.get_start_keyboard(),
        )
    finally:
        db.close()


async def show_start_offer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать оффер и демонстрацию"""
    offer_text = (
        "🎉 *Добро пожаловать в WB Autoresponder Bot!*\n\n"
        "🤖 Автоматические ответы на отзывы к вашим товарам на Wildberries\n\n"
        "Нажмите кнопку ниже, чтобы увидеть, как это работает 👇"
    )

    await update.message.reply_text(
        offer_text,
        parse_mode="Markdown",
        reply_markup=MainKeyboards.get_start_keyboard(),
    )


async def handle_start_bot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик кнопки '🚀 Запустить бота'"""
    user = update.effective_user
    db = get_db_session()

    try:
        user_service = UserService(db)
        cabinet_service = CabinetService(db)

        db_user = user_service.get_user(user.id)

        # если юзер не найден, создаем
        if not db_user:
            db_user = user_service.get_or_create_user(
                telegram_user_id=user.id,
                full_name=user.full_name or "Пользователь",
                username=user.username,
            )
            logger.info(f"Создан новый пользователь: {db_user.id}")

        # проверяем, есть ли у него хотя бы один активный кабинет
        user_cabinets = cabinet_service.get_user_cabinets(db_user.id)

        if user_cabinets:
            # уже есть кабинет — показываем главное меню
            await update.message.reply_text(
                "✅ У вас уже есть активный кабинет.\n"
                "Вы можете продолжить работу ниже:",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
        else:
            # кабинетов нет — показываем демонстрацию
            await show_demo(update, context)

    except Exception as e:
        logger.error(f"Error in handle_start_bot: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка при запуске. Попробуйте позже.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        db.close()


async def show_demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать демонстрацию работы бота"""
    # Пример отзыва клиента
    review_text = (
        "📝 *Пример отзыва клиента:*\n\n"
        "«Товар пришел быстро, качество отличное! "
        "Рекомендую всем, кто ищет надежную вещь. "
        "Спасибо продавцу за быструю доставку!» ⭐⭐⭐⭐⭐"
    )

    await update.message.reply_text(review_text, parse_mode="Markdown")

    # Пример ответа бота
    response_text = (
        "🤖 *Пример ответа нашего бота:*\n\n"
        "«Спасибо за ваш отзыв! 😊\n\n"
        "Мы рады, что товар оправдал ваши ожидания! "
        "Если у вас есть вопросы по артикулу 12345678, "
        "обращайтесь — всегда поможем! 🙌\n\n"
        "Удачных покупок! 🛍️»"
    )

    await update.message.reply_text(response_text, parse_mode="Markdown")

    # Кнопка добавления кабинета
    await update.message.reply_text(
        "✨ *Вот так работает наш бот!*\n\n"
        "Теперь добавьте свой кабинет и начните получать автоматические ответы на отзывы:",
        parse_mode="Markdown",
        reply_markup=DemoKeyboards.get_demo_keyboard(),
    )


async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать главное меню"""
    menu_text = "🏠 *Главное меню*\n\nВыберите нужное действие:"

    await update.message.reply_text(
        menu_text,
        parse_mode="Markdown",
        reply_markup=MainKeyboards.get_main_menu_keyboard(),
    )


async def handle_about(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик кнопки 'О боте'"""
    about_text = (
        "🤖 *WB Autoresponder Bot*\n\n"
        "Автоматические ответы на отзывы к вашим товарам на Wildberries.\n\n"
        "✨ *Возможности:*\n"
        "• Автоматические ответы на отзывы\n"
        "• Персонализированные ответы\n"
        "• Рекомендации товаров\n"
        "• Аналитика в Google Таблицах\n\n"
    )

    await update.message.reply_text(
        about_text,
        # parse_mode="Markdown",
        reply_markup=MainKeyboards.get_main_menu_keyboard(),
    )


async def handle_close(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик кнопки 'Закрыть'"""
    await update.message.reply_text(
        "Клавиатура закрыта. Для открытия меню введите /menu", reply_markup=None
    )


async def handle_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = get_db_session()
    user_service = UserService(db)
    tg_id = update.effective_user.id
    user = user_service.get_user(tg_id)

    await update.message.reply_text(
        "Выберите действие",
        reply_markup=MainKeyboards.get_main_menu_keyboard(
            is_admin=user.is_admin if user else False
        ),
    )
