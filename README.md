# WB Bot Autoresponder

Telegram bot for automatic responses to Wildberries reviews with database integration and subscription management.

## Features

- 🤖 Automatic responses to WB reviews
- 💳 Subscription and payment management
- 📊 Google Sheets integration
- 🔐 Secure token encryption
- 📱 User-friendly Telegram interface
- 🎁 500 free responses for new users


## Setup

### 1. Environment Variables

Create a `.env` file with the following variables:

```env
# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_PROVIDER_TOKEN=your_telegram_provider_token_here

# Database Configuration
DATABASE_URL=postgresql://username:password@localhost:5432/wb_bot
FERNET_KEY=your-fernet-encryption-key-here

# Google Sheets Configuration
GOOGLE_SERVICE_ACCOUNT_JSON=path/to/your/service-account.json
ADMIN_SPREADSHEET_KEY=your_admin_spreadsheet_key_here
ADMIN_DATA_SHEET_NAME=data

# YooKassa Payment Configuration (Optional)
YOOKASSA_SHOP_ID=your_yookassa_shop_id
YOOKASSA_SECRET_KEY=your_yookassa_secret_key

# Subscription Settings
SUBSCRIPTION_ENABLED=true
SUBSCRIPTION_GRACE_DAYS=3
FREE_RESPONSES_LIMIT=500

# Logging Configuration
LOG_LEVEL=INFO
LOG_FORMAT=%(asctime)s | %(name)s | %(levelname)s | %(message)s
LOG_FILE=
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the Bot

```bash
python src/app.py
```

## Alimbic Models
Creating migration
```bash
alembic revision --autogenerate -m "add new field"
```
P.S. Migrations automatically apply when app.py executes. 
```bash
alembic upgrade head 
```

### User
- Telegram user information
- Subscription management
- Cabinet relationships

### Cabinet
- WB account connections
- Encrypted WB tokens
- Google Sheets integration

### Subscription
- Free/paid subscription types
- Response limits
- Payment tracking

### Payment
- Payment history
- Transaction details
- Status tracking

## Bot Flow

1. **Start**: User sees offer and demo
2. **Demo**: Shows example review and response
3. **Add Cabinet**: User adds WB account
4. **Subscription**: User can buy responses or subscription
5. **Management**: User can view cabinets and manage subscriptions


