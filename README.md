# khlassistent

Telegram-бот на базе Claude, который автоматически отвечает на входящие сообщения от имени владельца аккаунта через [Telegram Business Mode](https://core.telegram.org/bots/api#businessconnection).

## Требования

- Python 3.12+
- Telegram-бот с включённым Business Mode
- Аккаунт Telegram Premium с подключённым ботом

## Установка

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Настройка

Скопируй `.env.example` в `.env` и заполни значения:

```bash
cp .env.example .env
```

| Переменная | Описание |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Токен бота от [@BotFather](https://t.me/BotFather) |
| `ANTHROPIC_API_KEY` | API-ключ Claude от [console.anthropic.com](https://console.anthropic.com) |
| `OWNER_TELEGRAM_ID` | Твой числовой Telegram user ID (узнать: [@userinfobot](https://t.me/userinfobot)) |
| `SYSTEM_PROMPT` | Опционально: переопределить системный промпт |

## Запуск

```bash
source .venv/bin/activate
python main.py
```

## Как работает

1. Бот получает входящие сообщения через `business_message` обновления
2. Сообщения от самого владельца аккаунта игнорируются (`OWNER_TELEGRAM_ID`)
3. Для каждого чата хранится история последних 20 сообщений (в памяти, сбрасывается при рестарте)
4. Claude генерирует ответ с системным промптом «отвечай от имени владельца»
5. Ответ отправляется через `business_connection_id` — в Telegram выглядит как сообщение от тебя

## Системный промпт

По умолчанию бот представляется опытным backend/frontend/DevOps разработчиком. Чтобы изменить поведение, добавь в `.env`:

```
SYSTEM_PROMPT=Ты ассистент Халида. Отвечай кратко и по делу...
```
