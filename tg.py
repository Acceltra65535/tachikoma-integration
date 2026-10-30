
import logging
import os
import sys
from html import escape
from uuid import uuid4

from telegram import (
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputTextMessageContent,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes, InlineQueryHandler

from ipdb import IPDatabase, parse_ip

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
# set higher logging level for httpx to avoid all GET and POST requests being logged
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ipinfo_lite.db")

# The database never changes while the bot is running, so let Telegram cache answers.
CACHE_TIME = 300

# Shown above the (empty) results while the query isn't a valid address yet;
# tapping it opens a private chat with the bot and sends /start.
HELP_BUTTON = InlineQueryResultsButton(text="输入 IPv4 或 IPv6 地址查询 ASN 与地域", start_parameter="help")


def flag(country_code):
    """Turn a two-letter country code into its flag emoji ("" if it isn't one)."""
    if len(country_code) != 2 or not country_code.isascii() or not country_code.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in country_code.upper())


def build_result(ip, db):
    """Build the inline result for a parsed ip_address."""
    record = db.lookup(ip)
    ip_text = str(ip)

    if record is None:
        if ip.is_global:
            title = "数据库中没有该地址的记录"
        else:
            title = "私有 / 保留地址，无公网归属信息"
        return InlineQueryResultArticle(
            id=str(uuid4()),
            title=f"{ip_text} · {title}",
            input_message_content=InputTextMessageContent(
                f"<b>IP</b>: <code>{escape(ip_text)}</code>\n{escape(title)}",
                parse_mode=ParseMode.HTML,
            ),
        )

    if record.asn:
        as_text = f"{record.asn} {record.as_name or ''}".strip()
    else:
        as_text = "无 ASN"
    country = f"{flag(record.country_code)} {record.country} ({record.country_code})".strip()
    continent = f"{record.continent} ({record.continent_code})"

    lines = [
        f"<b>IP</b>: <code>{escape(ip_text)}</code>",
        f"<b>网段</b>: <code>{escape(record.network)}</code>",
        f"<b>ASN</b>: {escape(record.asn or '无')}",
        f"<b>AS 名称</b>: {escape(record.as_name or '无')}",
    ]
    if record.as_domain:
        lines.append(f"<b>AS 域名</b>: {escape(record.as_domain)}")
    lines += [
        f"<b>国家/地区</b>: {escape(country)}",
        f"<b>大洲</b>: {escape(continent)}",
    ]

    return InlineQueryResultArticle(
        id=str(uuid4()),
        title=f"{ip_text} · {as_text}",
        description=f"{country} · {record.continent}",
        input_message_content=InputTextMessageContent("\n".join(lines), parse_mode=ParseMode.HTML),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send usage help when /start or /help is issued."""
    username = context.bot.username
    info = context.bot_data["db"].info
    await update.effective_message.reply_text(
        f"在任意聊天的输入框里输入 @{username} 加一个 IPv4 或 IPv6 地址，"
        f"例如 @{username} 1.1.1.1，即可查询该地址的 ASN、AS 名称和地域信息。\n\n"
        f"数据来源: IPinfo Lite (数据文件日期 {info.get('source_mtime', '未知')})"
    )


async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the inline query. This is run when you type: @botusername <query>"""
    ip = parse_ip(update.inline_query.query)
    if ip is None:
        # Empty or not (yet) a valid address: show nothing while the user is typing.
        await update.inline_query.answer([], cache_time=CACHE_TIME, button=HELP_BUTTON)
        return

    result = build_result(ip, context.bot_data["db"])
    await update.inline_query.answer([result], cache_time=CACHE_TIME)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Exception while handling an update", exc_info=context.error)


def main() -> None:
    """Run the bot."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is not set")
    db = IPDatabase(os.environ.get("IPDB_PATH", DEFAULT_DB_PATH))
    logger.info("Loaded IP database: %s", db.info)

    application = Application.builder().token(token).build()
    application.bot_data["db"] = db

    application.add_handler(CommandHandler(["start", "help"], start))
    application.add_handler(InlineQueryHandler(inline_query))
    application.add_error_handler(error_handler)

    # Run the bot until the user presses Ctrl-C
    application.run_polling(allowed_updates=[Update.MESSAGE, Update.INLINE_QUERY])


if __name__ == "__main__":
    main()
