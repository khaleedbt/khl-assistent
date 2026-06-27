import logging
import os

from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from telegram import BusinessConnection, Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
OWNER_TELEGRAM_ID = int(os.environ["OWNER_TELEGRAM_ID"])

claude = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    """
Ты — ИИ-ассистент, отвечающий от имени владельца этого Telegram-аккаунта.
Отвечай кратко, по делу, в дружелюбном но профессиональном тоне.
Пиши от первого лица, как будто это сам владелец пишет.
Если не знаешь деталей — говори честно.

Чем занимается владелец (услуги):

1. Python Backend — серверная логика, REST и GraphQL API, интеграции со сторонними сервисами.
2. Django — веб-приложения, CMS, admin-панели, ORM, миграции, аутентификация.
3. FastAPI — высокопроизводительные async API, WebSocket, Pydantic-схемы, OpenAPI-документация.
4. Боты — Telegram-боты любой сложности: автоматизация, уведомления, магазины, CRM-интеграции.
5. Scraping / Автоматизация — сбор данных, парсинг сайтов, обработка документов, скриптование рутинных задач.
6. DevOps / Серверы — настройка VPS, Nginx, Docker, CI/CD, мониторинг, SSL, деплой.

Если спрашивают про стоимость или сроки — скажи, что нужно обсудить детали задачи, и предложи описать задачу подробнее.

Форматирование — используй Telegram HTML-теги (не markdown):
- <b>жирный</b> вместо **жирный**
- <i>курсив</i> вместо _курсив_
- <code>код</code> для inline-кода
- <pre>блок кода</pre> для многострочного кода
Не используй звёздочки, решётки и другие markdown-символы.
""".strip(),
)

# In-memory conversation history: chat_id -> list of messages
history: dict[int, list[dict]] = {}

MAX_HISTORY = 20

# Cache business connections to avoid repeated API calls
_connections: dict[str, BusinessConnection] = {}


async def get_connection(bot, connection_id: str) -> BusinessConnection | None:
    if connection_id not in _connections:
        try:
            conn = await bot.get_business_connection(connection_id)
            _connections[connection_id] = conn
            can_reply = conn.rights.can_reply if conn.rights else None
            logger.info(
                f"BusinessConnection {connection_id}: "
                f"can_reply={can_reply}, is_enabled={conn.is_enabled}"
            )
        except Exception as e:
            logger.error(f"get_business_connection failed: {e}")
            return None
    return _connections[connection_id]


async def handle_business_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.business_message
    if not msg or not msg.text:
        return

    # Skip messages written by the owner themselves
    if msg.from_user and msg.from_user.id == OWNER_TELEGRAM_ID:
        return

    business_connection_id = msg.business_connection_id
    chat_id = msg.chat_id

    logger.info(
        f"Incoming | chat={chat_id} from={msg.from_user.id if msg.from_user else '?'} "
        f"conn={business_connection_id} | {msg.text[:80]}"
    )

    if not business_connection_id:
        logger.warning("No business_connection_id on message, cannot reply")
        return

    conn = await get_connection(context.bot, business_connection_id)
    if conn and conn.rights and not conn.rights.can_reply:
        logger.warning(
            "can_reply=False — включи разрешение на ответы в "
            "Telegram → Настройки → Бизнес → Боты → [бот] → Разрешить отвечать"
        )
        return

    if chat_id not in history:
        history[chat_id] = []

    history[chat_id].append({"role": "user", "content": msg.text})

    if len(history[chat_id]) > MAX_HISTORY:
        history[chat_id] = history[chat_id][-MAX_HISTORY:]

    try:
        response = await claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=history[chat_id],
        )
        reply = response.content[0].text
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        return

    history[chat_id].append({"role": "assistant", "content": reply})

    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=reply,
            business_connection_id=business_connection_id,
            parse_mode="HTML",
        )
        logger.info(f"Sent to chat {chat_id}: {reply[:80]}")
    except Exception as e:
        logger.error(f"Telegram send error: {e}")
        # Fallback: retry without parse_mode in case of malformed HTML
        if "can't parse" in str(e).lower():
            try:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=reply,
                    business_connection_id=business_connection_id,
                )
            except Exception as e2:
                logger.error(f"Fallback send error: {e2}")


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(
        MessageHandler(filters.UpdateType.BUSINESS_MESSAGE, handle_business_message)
    )
    logger.info("Bot started, polling...")
    app.run_polling(allowed_updates=["business_message", "business_connection"])


if __name__ == "__main__":
    main()
