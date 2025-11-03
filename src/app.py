import logging
from alembic import command
from alembic.config import Config as AlembicConfig
from pathlib import Path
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
from src.database.connection import create_tables
from src.keyboards.main import MainKeyboards, PaymentKeyboards

# Import handlers
from src.handlers.start import (
    handle_start,
    handle_start_bot,
    handle_about,
    handle_close,
)
from src.handlers.cabinet import (
    handle_add_cabinet,
    handle_legal_entity,
    handle_wb_token,
    handle_my_cabinets,
    cancel_cabinet_setup,
)
from src.handlers.payment import (
    handle_buy_responses,
    handle_buy_subscription,
    handle_pack_100,
    handle_pack_500,
    handle_pack_1000,
    handle_sub_1m,
    handle_sub_3m,
    handle_sub_12m,
    handle_payment_type_selection,
)
from src.handlers.yookassa_handlers import (
    precheckout_callback,
    process_successful_payment,
)

# Import utilities

# Состояния диалога
ASK_LEGAL_ENTITY, ASK_WB_TOKEN = range(2)
logger = logging.getLogger(__name__)


def run_migrations():
    """Выполнить alembic upgrade head перед запуском бота."""

    # путь к alembic.ini в корне проекта (в контейнере это /app/alembic.ini)
    project_root = Path(__file__).resolve().parents[1]  # .../src -> root
    alembic_ini = project_root / "alembic.ini"
    alembic_dir = project_root / "alembic"

    if not alembic_ini.exists():
        raise RuntimeError(f"alembic.ini not found at {alembic_ini}")
    if not alembic_dir.exists():
        raise RuntimeError(f"alembic directory not found at {alembic_dir}")

    cfg = AlembicConfig(str(alembic_ini))

    # важное: подставляем реальный URL и расположение скриптов
    db_url = settings.database_url
    if not db_url:
        raise RuntimeError("DATABASE_URL is not set (settings.DATABASE_URL or env)")
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.set_main_option("script_location", str(alembic_dir))

    logger.info("Running alembic migrations to head...")
    command.upgrade(cfg, "head")
    logger.info("Alembic migrations applied.")


def build_application() -> Application:
    setup_logging(settings)

    """Создать и настроить приложение бота"""
    run_migrations()

    app = Application.builder().token(settings.telegram_bot_token).build()

    # Conversation handler для добавления кабинета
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

    # Основные команды
    app.add_handler(CommandHandler("start", handle_start), group=0)
    app.add_handler(cabinet_conv, group=0)

    # Обработчики кнопок главного меню
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.START_BOT}$"), handle_start_bot),
        group=1,
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{MainKeyboards.MY_CABINETS}$"), handle_my_cabinets
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.ABOUT}$"), handle_about), group=1
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{MainKeyboards.CLOSE}$"), handle_close), group=1
    )

    # Обработчики оплаты
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{MainKeyboards.BUY_RESPONSES}$"), handle_buy_responses
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{MainKeyboards.BUY_SUBSCRIPTION}$"),
            handle_buy_subscription,
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{PaymentKeyboards.PACK_100}$"), handle_pack_100
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{PaymentKeyboards.PACK_500}$"), handle_pack_500
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(
            filters.Regex(f"^{PaymentKeyboards.PACK_1000}$"), handle_pack_1000
        ),
        group=1,
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{PaymentKeyboards.SUB_1M}$"), handle_sub_1m),
        group=1,
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{PaymentKeyboards.SUB_3M}$"), handle_sub_3m),
        group=1,
    )
    app.add_handler(
        MessageHandler(filters.Regex(f"^{PaymentKeyboards.SUB_12M}$"), handle_sub_12m),
        group=1,
    )

    # Обработчики платежей
    app.add_handler(PreCheckoutQueryHandler(precheckout_callback), group=1)
    app.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, process_successful_payment), group=1
    )

    # Обработчик ошибок
    app.add_error_handler(handle_error)

    return app


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    import logging

    logger = logging.getLogger(__name__)
    logger.exception("Unhandled error while handling update: %s", context.error)


def main():
    """Главная функция запуска бота"""
    app = build_application()
    logger.info("Bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
