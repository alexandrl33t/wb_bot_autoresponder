import logging
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes,
    PreCheckoutQueryHandler,
    CallbackQueryHandler,
)

from src.config import settings, setup_logging
from src.handlers.cabinet import (
    handle_add_cabinet,
    handle_legal_entity,
    handle_wb_token,
    handle_my_cabinets,
    cancel_cabinet_setup,
    handle_update_new_token,
    callback_update_token,
    callback_toggle_pause,
    callback_toggle_comments,
)
from src.handlers.payment import (
    handle_payment_cancel,
)
from src.handlers.prompt import (
    start_prompt_test,
    handle_prompt_input,
    callback_retry_prompt,
    callback_apply_prompt,
    callback_cancel_prompt,
)

# Import handlers
from src.handlers.start import (
    handle_start_bot,
    handle_about,
    handle_close,
    show_start_offer,
    handle_menu,
)
from src.handlers.yookassa_handlers import (
    precheckout_callback,
    process_successful_payment,
)
from src.keyboards.main import MainKeyboards
from src.states import TEST_PROMPT_WAIT_INPUT, UPDATE_TOKEN_WAIT_INPUT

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

    # ===== Команды =====
    app.add_handler(CommandHandler("start", show_start_offer))
    app.add_handler(CommandHandler("menu", handle_menu))
    app.add_handler(cabinet_conv)

    token_update_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(callback_update_token, pattern=r"^cab_update_token_")
        ],
        states={
            UPDATE_TOKEN_WAIT_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_update_new_token)
            ],
        },
        fallbacks=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.CANCEL}$"), cancel_cabinet_setup
            )
        ],
    )

    app.add_handler(token_update_conv)
    app.add_handler(
        CallbackQueryHandler(callback_toggle_pause, pattern=r"^cab_toggle_pause_")
    )
    app.add_handler(
        CallbackQueryHandler(callback_toggle_comments, pattern=r"^cab_toggle_comments_")
    )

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

    prompt_conv = ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.TEST_PROMPT}$"), start_prompt_test
            )
        ],
        states={
            TEST_PROMPT_WAIT_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_prompt_input)
            ]
        },
        fallbacks=[
            MessageHandler(
                filters.Regex(f"^{MainKeyboards.CANCEL}$"), callback_cancel_prompt
            )
        ],
    )

    app.add_handler(prompt_conv)

    app.add_handler(
        CallbackQueryHandler(callback_apply_prompt, pattern="^apply_prompt$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_retry_prompt, pattern="^retry_prompt$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_cancel_prompt, pattern="^cancel_prompt$")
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
