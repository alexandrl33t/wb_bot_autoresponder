from yookassa import Configuration, Payment

from src.config import YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY

# Конфиг
Configuration.account_id = YOOKASSA_SHOP_ID
Configuration.secret_key = YOOKASSA_SECRET_KEY


async def create_payment(
    amount: int,
    description: str,
    payload: str,
    return_url: str = "https://t.me/Wb_autotools_bot",
):
    payment = Payment.create(
        {
            "amount": {"value": f"{amount}.00", "currency": "RUB"},
            "confirmation": {"type": "redirect", "return_url": return_url},
            "capture": True,
            "description": description,
            "metadata": {"payload": payload},  # сохраняем инфу в метадату
        }
    )
    return payment
