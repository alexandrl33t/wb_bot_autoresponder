FROM python:3.12-slim

# Устанавливаем зависимости системы
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # чтобы модульный запуск видел корень проекта
    PYTHONPATH=/app

# Рабочая директория
WORKDIR /app

# Устанавливаем зависимости Python
COPY responder/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем проект
COPY .. .

# Запуск приложения
CMD ["python", "responder/main.py"]
