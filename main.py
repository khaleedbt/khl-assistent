import logging
import os

import httpx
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
OWNER_TELEGRAM_ID = int(os.environ["OWNER_TELEGRAM_ID"])

# Раздел 5.3 ТЗ: бот больше не обращается к Claude напрямую — он тонкий адаптер
# канала, весь AI-контекст (промпт, каталог, цены, правила, история) и сам вызов
# Claude теперь на стороне batipy-backend.
BATIPY_BACKEND_URL = os.environ["BATIPY_BACKEND_URL"].rstrip("/")
# По решению заказчика — тот же токен, что и TELEGRAM_BOT_TOKEN (см. память проекта
# batipy-backend: TELEGRAM_SERVICE_TOKEN в .env backend'а хранит этот же токен).
BATIPY_SERVICE_TOKEN = os.getenv("BATIPY_SERVICE_TOKEN", BOT_TOKEN)

http_client = httpx.AsyncClient(
    base_url=BATIPY_BACKEND_URL,
    headers={"Authorization": f"Bearer {BATIPY_SERVICE_TOKEN}"},
    timeout=30.0,
)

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


async def get_batipy_reply(
    external_user_id: int, username: str | None, display_name: str | None, text: str, message_id: int
) -> str | None:
    """Раздел 7.2 ТЗ: POST /api/v1/internal/chat/respond — backend ведёт диалог,
    строит AI-контекст и решает, нужен ли человек. reply=None означает, что бот
    выключен для этого диалога (вручную или после requires_human) — отвечать не надо.
    """
    response = await http_client.post(
        "/api/v1/internal/chat/respond",
        json={
            "platform": "telegram",
            "external_user_id": str(external_user_id),
            "username": username,
            "display_name": display_name,
            "text": text,
            "external_message_id": str(message_id),
        },
    )
    response.raise_for_status()
    return response.json()["reply"]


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

    try:
        reply = await get_batipy_reply(
            external_user_id=msg.from_user.id,
            username=msg.from_user.username,
            display_name=msg.from_user.full_name,
            text=msg.text,
            message_id=msg.message_id,
        )
    except Exception as e:
        logger.error(f"batipy-backend request failed: {e}")
        return

    if reply is None:
        logger.info(f"Bot disabled for chat {chat_id} — не отвечаем, ждём человека")
        return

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
