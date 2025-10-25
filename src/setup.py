#!/usr/bin/env python3
"""
Setup script for WB Bot Autoresponder
"""

import os
import sys
from pathlib import Path


def create_env_file():
    """Create .env file from template"""
    env_content = """# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_PROVIDER_TOKEN=your_telegram_provider_token_here

# Database Configuration
DATABASE_URL=postgresql://username:password@localhost:5432/wb_bot
FERNET_KEY=your-fernet-encryption-key-here

# Google Sheets Configuration
GOOGLE_SERVICE_ACCOUNT_JSON=path/to/your/service-account.json

# YooKassa Payment Configuration (Optional)
YOOKASSA_SHOP_ID=your_yookassa_shop_id
YOOKASSA_SECRET_KEY=your_yookassa_secret_key

# Subscription Settings
FREE_RESPONSES_LIMIT=500

# Logging Configuration
LOG_LEVEL=INFO
LOG_FORMAT=%(asctime)s | %(name)s | %(levelname)s | %(message)s
LOG_FILE=
"""

    env_path = Path("../.env")
    if not env_path.exists():
        with open(env_path, "w") as f:
            f.write(env_content)
        print("✅ Created .env file. Please configure your settings.")
    else:
        print("⚠️  .env file already exists.")


def check_dependencies():
    """Check if all dependencies are installed"""
    try:
        import sqlalchemy
        import cryptography
        import psycopg2

        print("✅ All dependencies are installed.")
        return True
    except ImportError as e:
        print(f"❌ Missing dependency: {e}")
        print("Please run: pip install -r requirements.txt")
        return False


def main():
    """Main setup function"""
    print("🚀 Setting up WB Bot Autoresponder...")

    # Create .env file
    create_env_file()

    # Check dependencies
    if not check_dependencies():
        sys.exit(1)

    print("\n📋 Next steps:")
    print("1. Configure your .env file with your tokens and database settings")
    print("2. Run: python init_db.py")
    print("3. Run: python src/app.py")
    print("\n🎉 Setup complete!")


if __name__ == "__main__":
    main()
