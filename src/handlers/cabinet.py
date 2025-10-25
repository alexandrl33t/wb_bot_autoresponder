from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler
from src.keyboards.main import MainKeyboards
from src.services.user_service import UserService
from src.services.cabinet_service import CabinetService
from src.database.connection import get_db_session
from src.utils import safe_strip
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

# Состояния диалога
ASK_LEGAL_ENTITY, ASK_WB_TOKEN = range(2)


async def handle_add_cabinet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начать процесс добавления кабинета"""
    await update.message.reply_text(
        "📂 *Добавление кабинета*\n\nВведите название юридического лица (ИП или ООО):",
        parse_mode="Markdown",
        reply_markup=MainKeyboards.get_cancel_keyboard(),
    )
    return ASK_LEGAL_ENTITY


async def handle_legal_entity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ввода юридического лица"""
    legal_entity = safe_strip(update.message.text)

    if legal_entity == MainKeyboards.CANCEL or not legal_entity:
        return await cancel_cabinet_setup(update, context)

    context.user_data["legal_entity"] = legal_entity

    await update.message.reply_text(
        "🔑 *Введите WB API токен*\n\n"
        "Требования к токену:\n"
        "• Категории «Контент» и «Отзывы и вопросы» — на запись\n"
        "• Токен должен быть действительным\n\n"
        "Отправьте токен:",
        parse_mode="Markdown",
        reply_markup=MainKeyboards.get_cancel_keyboard(),
    )
    return ASK_WB_TOKEN


async def handle_wb_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ввода WB токена"""
    wb_token = safe_strip(update.message.text)

    if wb_token == MainKeyboards.CANCEL or not wb_token:
        return await cancel_cabinet_setup(update, context)

    # Получаем пользователя
    user = update.effective_user
    db = get_db_session()

    try:
        user_service = UserService(db)
        cabinet_service = CabinetService(db)

        db_user = user_service.get_or_create_user(
            telegram_user_id=user.id,
            full_name=user.full_name or "Пользователь",
            username=user.username,
        )

        # Проверяем доступ
        access_info = user_service.check_user_access(db_user.id)
        if not access_info["has_access"]:
            await update.message.reply_text(
                f"❌ {access_info['message']}\n\n"
                "Обратитесь в поддержку для активации подписки.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return ConversationHandler.END

        # Создаем кабинет
        legal_entity = context.user_data.get("legal_entity", "")
        await update.message.reply_text("⏳ Создаю кабинет и таблицу...")

        cabinet = cabinet_service.create_cabinet(
            user_id=db_user.id, legal_entity_name=legal_entity, wb_token=wb_token
        )

        if not cabinet:
            await update.message.reply_text(
                "❌ Не удалось создать кабинет. Обратитесь к администратору.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return ConversationHandler.END

        # Успешно создан
        cabinet_info = cabinet_service.get_cabinet_info(cabinet)

        success_text = (
            f"✅ *Кабинет успешно создан!*\n\n"
            f"🏢 Юр. лицо: {cabinet_info['legal_entity']}\n"
            f"📊 Остаток: {cabinet_info['remaining']}\n"
            f"📋 Таблица: {cabinet_info['spreadsheet_url']}\n\n"
            f"🎉 *Ваши ответы на отзывы запущены!*"
        )

        await update.message.reply_text(
            success_text,
            parse_mode="Markdown",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )

    except Exception as e:
        logger.error(f"Error creating cabinet: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка при создании кабинета. Попробуйте позже.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        db.close()
        context.user_data.clear()

    return ConversationHandler.END


async def handle_my_cabinets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать список кабинетов пользователя"""
    user = update.effective_user
    db = get_db_session()

    try:
        user_service = UserService(db)
        cabinet_service = CabinetService(db)

        db_user = user_service.get_user(user.id)
        if not db_user:
            await update.message.reply_text(
                "❌ Пользователь не найден. Используйте /start для регистрации.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return

        cabinets = cabinet_service.get_user_cabinets(db_user.id)

        if not cabinets:
            await update.message.reply_text(
                "📂 *Мои кабинеты*\n\n"
                "У вас пока нет подключенных кабинетов.\n"
                "Добавьте первый кабинет, чтобы начать работу.",
                parse_mode="Markdown",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return

        # Показываем каждый кабинет отдельным сообщением
        for cabinet in cabinets:
            cabinet_info = cabinet_service.get_cabinet_info(cabinet)

            cabinet_text = (
                f"🏢 *{cabinet_info['legal_entity']}*\n\n"
                f"📊 Остаток: {cabinet_info['remaining']}\n"
                f"📋 Таблица: {cabinet_info['spreadsheet_url']}\n\n"
                f"Тип подписки: {cabinet_info['subscription_type']}"
            )

            await update.message.reply_text(
                cabinet_text,
                parse_mode="Markdown",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )

    except Exception as e:
        logger.error(f"Error showing cabinets: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка. Попробуйте позже.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        db.close()


async def cancel_cabinet_setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отменить настройку кабинета"""
    await update.message.reply_text(
        "❌ Настройка кабинета отменена.",
        reply_markup=MainKeyboards.get_main_menu_keyboard(),
    )
    context.user_data.clear()
    return ConversationHandler.END
