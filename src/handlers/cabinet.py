import asyncio
import html
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, ConversationHandler

from database.models import Cabinet
from src.keyboards.main import MainKeyboards, CabinetKeyboards
from src.services.cabinet_service import CabinetService
from src.services.user_service import UserService
from src.states import (
    UPDATE_SELECT_CABINET,
    UPDATE_ACTION,
    UPDATE_NEW_TOKEN,
    UPDATE_TOKEN_WAIT_INPUT,
)
from src.utils.base import safe_strip
from src.utils.database import get_db_session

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


def build_success_text(cabinet_info: dict) -> str:
    legal = html.escape(str(cabinet_info.get("legal_entity", "")))
    remaining = html.escape(str(cabinet_info.get("remaining", "")))
    url = cabinet_info.get("spreadsheet_url") or ""

    # Если есть URL — делаем кликабельную ссылку; если нет — просто выводим "нет"
    if url:
        url_escaped = html.escape(url, quote=True)
        sheet_line = f'📋 Таблица: <a href="{url_escaped}">Открыть</a>'
    else:
        sheet_line = "📋 Таблица: нет"

    return (
        "✅ <b>Кабинет успешно создан!</b>\n\n"
        f"🏢 Юр. лицо: {legal}\n"
        f"📊 Остаток: {remaining}\n"
        f"{sheet_line}\n\n"
        "🎉 <b>Ваши ответы на отзывы запущены!</b>"
    )


async def handle_wb_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ввода WB токена"""
    wb_token = safe_strip(update.message.text)

    # Удаляем сообщение пользователя с токеном
    try:
        await asyncio.sleep(1)  # небольшая пауза, чтобы не было race condition
        await context.bot.delete_message(
            chat_id=update.effective_chat.id,
            message_id=update.message.message_id,
        )
    except Exception as e:
        logger.warning(f"Не удалось удалить сообщение с токеном: {e}")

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
        logger.info(f"User: {db_user.id}")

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

        success_text = build_success_text(cabinet_info)
        logger.info(
            f"Created cabinet for {db_user.id} legal_entity = {str(cabinet_info.get('legal_entity', ''))}"
        )
        await update.message.reply_text(
            success_text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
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

            legal = html.escape(str(cabinet_info.get("legal_entity", "")))
            remaining = html.escape(str(cabinet_info.get("remaining", "")))
            url = cabinet_info.get("spreadsheet_url") or ""

            # Если есть URL — делаем кликабельную ссылку; если нет — просто выводим "нет"
            if url:
                url_escaped = html.escape(url, quote=True)
                sheet_line = f'📋 Таблица: <a href="{url_escaped}">Открыть</a>'
            else:
                sheet_line = "📋 Таблица: нет"
            cabinet_text = (
                f"🏢 Юр. лицо: {legal}\n"
                f"📊 Остаток: {remaining}\n"
                f"{sheet_line}\n\n"
                f"Тип подписки: {cabinet_info['subscription_type']}\n"
            )
            if cabinet_info.get("active", False):
                cabinet_text = cabinet_text + "✅ Активна"
            else:
                cabinet_text = cabinet_text + "❌Не активна"
            await update.message.reply_text(
                cabinet_text,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
                reply_markup=CabinetKeyboards.controls(
                    cabinet.id,
                    active=cabinet.is_active,
                    comments_enabled=cabinet.only_for_comments,
                ),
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


async def handle_update_cabinet_entry(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    """Старт диалога обновления кабинета: показать список с номерами"""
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
            return ConversationHandler.END

        cabinets = cabinet_service.get_user_cabinets(db_user.id)
        if not cabinets:
            await update.message.reply_text(
                "У вас нет кабинетов для обновления.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return ConversationHandler.END

        # Сохраняем мэппинг: номер -> cabinet_id
        mapping = {}
        lines = ["📂 Выберите кабинет, который хотите обновить:\n"]
        for i, cab in enumerate(cabinets, start=1):
            info = cabinet_service.get_cabinet_info(cab)
            legal = html.escape(str(info.get("legal_entity", "")))
            mapping[str(i)] = cab.id
            lines.append(f"{i}. {legal}")

        context.user_data["update_cabinet_map"] = mapping
        context.user_data["update_cabinets_cache"] = {
            str(cab.id): cabinet_service.get_cabinet_info(cab) for cab in cabinets
        }

        await update.message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.HTML,
            reply_markup=MainKeyboards.get_cancel_keyboard(),
        )
        return UPDATE_SELECT_CABINET

    except Exception as e:
        logger.error(f"Error listing cabinets for update: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка. Попробуйте позже.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
        return ConversationHandler.END
    finally:
        db.close()


async def handle_update_select_cabinet(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    """Пользователь отправляет номер кабинета"""
    choice = safe_strip(update.message.text)
    if choice == MainKeyboards.CANCEL:
        return await cancel_cabinet_setup(update, context)

    mapping: dict = context.user_data.get("update_cabinet_map", {})
    cabinet_id = mapping.get(choice)
    if not cabinet_id:
        await update.message.reply_text(
            "Неверный номер. Пожалуйста, отправьте номер из списка или нажмите Отмена.",
            reply_markup=MainKeyboards.get_cancel_keyboard(),
        )
        return UPDATE_SELECT_CABINET

    context.user_data["selected_cabinet_id"] = cabinet_id

    # Берём имя для красивого текста
    info_cache = context.user_data.get("update_cabinets_cache", {})
    cabinet_info = info_cache.get(str(cabinet_id)) or {}
    legal = html.escape(str(cabinet_info.get("legal_entity", "")))

    await update.message.reply_text(
        f"Выберите действие с кабинетом <b>{legal}</b>:",
        parse_mode=ParseMode.HTML,
        reply_markup=CabinetKeyboards.get_update_actions_keyboard(),
    )
    return UPDATE_ACTION


async def handle_update_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора действия: сейчас только «Обновить токен»"""
    text = safe_strip(update.message.text)
    if text == MainKeyboards.CANCEL:
        return await cancel_cabinet_setup(update, context)
    if text == MainKeyboards.BACK:
        # Вернуться к выбору кабинета
        await update.message.reply_text(
            "Отправьте номер кабинета:",
            reply_markup=MainKeyboards.get_cancel_keyboard(),
        )
        return UPDATE_SELECT_CABINET

    if text == CabinetKeyboards.UPDATE_TOKEN:
        await update.message.reply_text(
            "🔑 Отправьте новый токен WB (сообщение будет удалено из чата после обработки).",
            reply_markup=MainKeyboards.get_cancel_keyboard(),
        )
        return UPDATE_NEW_TOKEN

    await update.message.reply_text(
        "Неизвестное действие. Выберите кнопку на клавиатуре.",
        reply_markup=CabinetKeyboards.get_update_actions_keyboard(),
    )
    return UPDATE_ACTION


async def handle_update_new_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пользователь присылает новый токен; сохраняем и подтверждаем"""
    new_token = safe_strip(update.message.text)

    # Отмена
    if new_token == MainKeyboards.CANCEL or not new_token:
        return await cancel_cabinet_setup(update, context)

    # Проверка ASCII
    try:
        new_token.encode("ascii")
    except UnicodeEncodeError:
        await update.message.reply_text(
            "❌ Токен должен содержать только латиницу. Попробуйте ещё раз:",
            reply_markup=MainKeyboards.get_cancel_keyboard(),
        )
        return UPDATE_TOKEN_WAIT_INPUT  # ← ВОЗВРАТ ПРАВИЛЬНОГО СОСТОЯНИЯ

    # Пытаемся удалить сообщение пользователя
    try:
        await asyncio.sleep(0.5)
        await context.bot.delete_message(
            chat_id=update.effective_chat.id,
            message_id=update.message.message_id,
        )
    except Exception as e:
        logger.warning(f"Не удалось удалить сообщение с токеном при обновлении: {e}")

    # Получаем cabinet_id
    cabinet_id = context.user_data.get("update_token_cabinet_id")
    if not cabinet_id:
        await update.message.reply_text(
            "❌ Ошибка: не удалось определить кабинет.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
        context.user_data.clear()
        return ConversationHandler.END

    # Обновление токена
    db = get_db_session()
    try:
        cabinet_service = CabinetService(db)
        ok = cabinet_service.update_wb_token(cabinet_id=cabinet_id, new_token=new_token)

        if not ok:
            await update.message.reply_text(
                "❌ Токен некорректный. Попробуйте снова:",
                reply_markup=MainKeyboards.get_cancel_keyboard(),
            )
            return UPDATE_TOKEN_WAIT_INPUT  # ← ЕДИНСТВЕННЫЙ ПРАВИЛЬНЫЙ ВОЗВРАТ

        await update.message.reply_text(
            "✅ Токен успешно обновлён!",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )

    except Exception as e:
        logger.error(f"Error updating token: {e}")
        await update.message.reply_text(
            "❌ Ошибка при обновлении токена. Попробуйте позже.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        db.close()
        context.user_data.clear()

    return ConversationHandler.END


async def callback_update_token(update: Update, context):
    q = update.callback_query
    await q.answer()

    cabinet_id = str(q.data.split("_")[-1])
    context.user_data["update_token_cabinet_id"] = cabinet_id

    await q.message.reply_text("🔑 Отправьте новый токен:")
    return UPDATE_TOKEN_WAIT_INPUT


async def callback_toggle_pause(update: Update, context):
    q = update.callback_query
    await q.answer()

    cabinet_id = q.data.split("_")[-1]

    db = get_db_session()
    try:
        service = CabinetService(db)

        # Получаем старое значение ДО переключения
        cabinet = db.query(Cabinet).get(cabinet_id)

        # Переключаем
        service.toggle_pause(cabinet_id)

        # Загружаем обновлённое состояние
        db.refresh(cabinet)
        new_keyboard = CabinetKeyboards.controls(
            cabinet_id=cabinet.id,
            active=cabinet.is_active,
            comments_enabled=cabinet.only_for_comments,
        )

        # Обновляем клавиатуру
        await q.edit_message_reply_markup(reply_markup=new_keyboard)

    except Exception as e:
        logger.error(f"toggle_pause error: {e}")
        await q.message.reply_text("❌ Ошибка при переключении паузы.")
    finally:
        db.close()


async def callback_toggle_comments(update: Update, context):
    q = update.callback_query
    await q.answer()

    cabinet_id = q.data.split("_")[-1]

    db = get_db_session()
    try:
        service = CabinetService(db)

        # Получаем старое значение ДО переключения
        cabinet = db.query(Cabinet).get(cabinet_id)

        # Переключаем
        service.toggle_comments(cabinet_id)

        # Загружаем обновлённое состояние
        db.refresh(cabinet)
        new_keyboard = CabinetKeyboards.controls(
            cabinet_id=cabinet.id,
            active=cabinet.is_active,
            comments_enabled=cabinet.only_for_comments,
        )

        # Обновляем клавиатуру
        text = (
            "Теперь отвечаем только на отзывы с комментариями»"
            if cabinet.only_for_comments
            else "Теперь отвечаем на все отзывы"
        )
        await q.message.reply_text(text)
        await q.edit_message_reply_markup(reply_markup=new_keyboard)

    except Exception as e:
        logger.error(f"toggle_pause error: {e}")
        await q.message.reply_text("❌ Ошибка при переключении паузы.")
    finally:
        db.close()
