# WB Bot Autoresponder

Telegram bot for automatic responses to Wildberries reviews with database integration and subscription management.

## Features

- 🤖 Automatic responses to WB reviews
- 💳 Subscription and payment management
- 📊 Google Sheets integration
- 🔐 Secure token encryption
- 📱 User-friendly Telegram interface
- 🎁 500 free responses for new users

## Architecture

```
src/
├── app.py                 # Main application entry point
├── config.py             # Configuration settings
├── utils.py              # Utility functions
├── models/               # Database models
│   ├── __init__.py
│   └── database.py       # SQLAlchemy models
├── database/             # Database connection
│   ├── __init__.py
│   └── connection.py     # DB session management
├── services/             # Business logic
│   ├── __init__.py
│   ├── user_service.py   # User management
│   ├── cabinet_service.py # Cabinet management
│   ├── subscription_service.py # Subscription logic
│   └── google_sheets.py  # Google Sheets integration
├── handlers/             # Telegram handlers
│   ├── __init__.py
│   ├── start.py         # Start and demo handlers
│   ├── cabinet.py       # Cabinet management
│   ├── payment.py       # Payment handlers
│   └── yookassa_handlers.py # Payment processing
└── keyboards/            # Telegram keyboards
    ├── __init__.py
    └── main.py          # Keyboard definitions
```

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

### 3. Initialize Database

```bash
python init_db.py
```

### 4. Run the Bot

```bash
python src/app.py
```

## Database Models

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

## Security

- WB tokens are encrypted using Fernet encryption
- Database connections use connection pooling
- All sensitive data is properly handled

## Development

The codebase follows clean architecture principles:
- Separation of concerns
- Dependency injection
- Service layer pattern
- Repository pattern (via SQLAlchemy)
