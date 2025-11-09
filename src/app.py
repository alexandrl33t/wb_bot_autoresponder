import logging
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes,
    PreCheckoutQueryHandler,
)

from src.config import settings, setup_logging
from src.keyboards.main import MainKeyboards, PaymentKeyboards

# Import handlers
from src.handlers.start import (
    handle_start_bot,
    handle_about,
    handle_close,
    show_start_offer,
)
from src.handlers.cabinet import (
    handle_add_cabinet,
    handle_legal_entity,
    handle_wb_token,
    handle_my_cabinets,
    cancel_cabinet_setup,
    handle_update_cabinet_entry,
    handle_update_select_cabinet,
    handle_update_action,
    handle_update_new_token,
)
from src.handlers.payment import (
    handle_buy_responses,
    handle_pack_500,
    handle_pack_3000,
    handle_pack_5000,
    handle_pack_20000,
    handle_payment_cancel,
)
from src.handlers.yookassa_handlers import (
    precheckout_callback,
    process_successful_payment,
)

ASK_LEGAL_ENTITY, ASK_WB_TOKEN = range(2)
logger = logging.getLogger(__name__)


def run_migrations():
    """Выполнить alembic upgrade head перед запуском бота."""
    project_root = Path(__file__).resolve().parents[1]
    alembic_ini = project_root / "alembic.ini"
    alembic_dir = project_root / "alembic"

    if not alembic_ini.exists() or not alembic_dir.exists():
        raise RuntimeError("Alembic not found in project")

    cfg = AlembicConfig(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    cfg.set_main_option("script_location", str(alembic_dir))

    logger.info("Running alembic migrations...")
    command.upgrade(cfg, "head")
    logger.info("Alembic migrations applied.")


UPDATE_SELECT_CABINET, UPDATE_ACTION, UPDATE_NEW_TOKEN = range(2, 5)


def build_application() -> Application:
    """Создать и настроить приложение бота"""
    setup_logging(settings)
    run_migrations()

    app = Application.builder().token(settings.telegram_bot_token).build()

    # ===== Диалог добавления кабинета =====
    cabinet_conv = ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.ADD_CABINET}$"), handle_add_cabinet
            ),
            CommandHandler("add", handle_add_cabinet),
        ],
        states={
            ASK_LEGAL_ENTITY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_legal_entity)
            ],
            ASK_WB_TOKEN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_wb_token)
            ],
        },
        fallbacks=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.CANCEL}$"), cancel_cabinet_setup
            ),
            CommandHandler("cancel", cancel_cabinet_setup),
        ],
        allow_reentry=True,
    )

    # ===== Диалог обновления кабинета (НОВОЕ) =====
    update_cabinet_conv = ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.UPDATE_CABINET}$"),
                handle_update_cabinet_entry,
            ),
            CommandHandler("update", handle_update_cabinet_entry),
        ],
        states={
            UPDATE_SELECT_CABINET: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, handle_update_select_cabinet
                )
            ],
            UPDATE_ACTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_update_action)
            ],
            UPDATE_NEW_TOKEN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_update_new_token)
            ],
        },
        fallbacks=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.CANCEL}$"), cancel_cabinet_setup
            ),
            CommandHandler("cancel", cancel_cabinet_setup),
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.BACK}$"), handle_update_action
            ),
        ],
        allow_reentry=True,
    )

    # ===== Команды =====
    app.add_handler(CommandHandler("start", show_start_offer))
    app.add_handler(CommandHandler("menu", handle_menu))
    app.add_handler(cabinet_conv)
    app.add_handler(update_cabinet_conv)  # ← НОВОЕ

    # ===== Главное меню =====
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.START_BOT}$"), handle_start_bot)
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{MainKeyboards.MY_CABINETS}$"), handle_my_cabinets
        )
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.ABOUT}$"), handle_about)
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.CLOSE}$"), handle_close)
    )

    # ===== Покупка пакетов ===== TODO:в будущем раскомментить как будет ясно как продаем
    # app.add_handler(
    #     MessageHandler(
    #         filters.Regex(f"^{MainKeyboards.BUY_RESPONSES}$"), handle_buy_responses
    #     )
    # )
    # app.add_handler(
    #     MessageHandler(filters.Regex(f"^{PaymentKeyboards.PACK_500}$"), handle_pack_500)
    # )
    # app.add_handler(
    #     MessageHandler(
    #         filters.Regex(f"^{PaymentKeyboards.PACK_3000}$"), handle_pack_3000
    #     )
    # )
    # app.add_handler(
    #     MessageHandler(
    #         filters.Regex(f"^{PaymentKeyboards.PACK_5000}$"), handle_pack_5000
    #     )
    # )
    # app.add_handler(
    #     MessageHandler(
    #         filters.Regex(f"^{PaymentKeyboards.PACK_20000}$"), handle_pack_20000
    #     )
    # )

    # Отмена из меню пакетов
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{MainKeyboards.CANCEL}$"), handle_payment_cancel
        )
    )

    # ===== Платежи =====
    app.add_handler(PreCheckoutQueryHandler(precheckout_callback))
    app.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, process_successful_payment)
    )

    # ===== Ошибки =====
    app.add_error_handler(handle_error)

    return app


async def handle_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /menu — показать главное меню + клавиатуру покупки отзывов.
    Отправляем два сообщения:
      1) Главное меню
      2) Клавиатуру покупки пакетов
    """
    # 1) Главное меню
    await update.message.reply_text(
        text="Выберите действие",
        reply_markup=MainKeyboards.get_main_menu_keyboard(),
    )


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    logger.exception("Unhandled error while handling update: %s", context.error)


def main():
    """Главная функция запуска бота"""
    app = build_application()
    logger.info("🤖 Bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
