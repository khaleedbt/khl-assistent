# khlassistent

Telegram-бот на базе [Telegram Business Mode](https://core.telegram.org/bots/api#businessconnection), который автоматически отвечает на входящие сообщения от имени владельца аккаунта.

С Этапа 4 batipy-backend бот больше не вызывает Claude напрямую — он тонкий адаптер канала: получает сообщение, передаёт его в [batipy-backend](../batipy-backend) (`POST /api/v1/internal/chat/respond`) и отправляет обратно то, что вернул backend. Весь AI-контекст (промпты, каталог услуг, цены, бизнес-правила, история диалога) и решение о передаче человеку — на стороне backend.

## Требования

- Python 3.12+
- Telegram-бот с включённым Business Mode
- Аккаунт Telegram Premium с подключённым ботом
- Запущенный batipy-backend (см. `../batipy-backend/README.md`)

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
| `OWNER_TELEGRAM_ID` | Твой числовой Telegram user ID (узнать: [@userinfobot](https://t.me/userinfobot)) |
| `BATIPY_BACKEND_URL` | URL запущенного batipy-backend, например `http://127.0.0.1:8000` |
| `BATIPY_SERVICE_TOKEN` | Опционально: токен для `Authorization: Bearer` к internal API. Если не задан — используется `TELEGRAM_BOT_TOKEN` (должен совпадать со значением `TELEGRAM_SERVICE_TOKEN` в `.env` backend'а) |

## Запуск

```bash
source .venv/bin/activate
python main.py
```

## Как работает

1. Бот получает входящие сообщения через `business_message` обновления.
2. Сообщения от самого владельца аккаунта игнорируются (`OWNER_TELEGRAM_ID`).
3. Текст сообщения уходит в batipy-backend (`POST /api/v1/internal/chat/respond`) вместе с ID пользователя и `external_message_id` (для дедупликации на стороне backend).
4. Backend ведёт историю диалога, собирает AI-контекст (промпт, каталог, цены, бизнес-правила) и возвращает готовый ответ — либо `null`, если бот для этого диалога отключён (вручную или после срабатывания `requires_human`).
5. Если ответ есть — отправляется через `business_connection_id` (в Telegram выглядит как сообщение от владельца, с HTML-форматированием).
6. Если backend вернул `reply: null` (или недоступен) — бот молчит, а не отвечает наугад; владелец увидит сообщение в своём личном Telegram и сможет ответить сам.

## Системный промпт и персона

Системный промпт (включая инструкцию про Telegram HTML-теги вместо markdown) больше не хранится в этом репозитории — он лежит в `PromptTemplate` (platform=`telegram`, purpose=`sales`) в базе batipy-backend и редактируется через admin API.
