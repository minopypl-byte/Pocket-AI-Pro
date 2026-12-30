
import os
import time
import asyncio
import logging
import requests

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

TOKEN = os.getenv("TELEGRAM_TOKEN")

SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT",
    "XRPUSDT", "DOGEUSDT", "ADAUSDT", "LTCUSDT",
    "TRXUSDT", "AVAXUSDT"
]

SCAN_INTERVAL = 5
TIMEFRAME = "1m"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger(__name__)

subscribers = set()
market_data = {}
last_alert_key = None
last_alert_time = 0


def fetch_market(symbol):
    url = "https://api.binance.com/api/v3/klines"

    response = requests.get(
        url,
        params={
            "symbol": symbol,
            "interval": TIMEFRAME,
            "limit": 100
        },
        timeout=12
    )
    response.raise_for_status()

    now = int(time.time() * 1000)
    candles = [
        c for c in response.json()
        if int(c[6]) < now
    ]

    if len(candles) < 30:
        raise ValueError("Not enough closed candles")

    return {
        "close": [float(c[4]) for c in candles],
        "high": [float(c[2]) for c in candles],
        "low": [float(c[3]) for c in candles]
    }


def ema(values, period):
    if len(values) < period:
        return None

    result = sum(values[:period]) / period
    multiplier = 2 / (period + 1)

    for value in values[period:]:
        result = (
            value - result
        ) * multiplier + result

    return result


def calculate_rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    recent = changes[-period:]
    gains = [max(x, 0) for x in recent]
    losses = [max(-x, 0) for x in recent]

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    if avg_loss == 0:
        return 100 if avg_gain > 0 else 50

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def calculate_atr(highs, lows, closes, period=14):
    true_ranges = []

    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1])
        )
        true_ranges.append(tr)

    return sum(true_ranges[-period:]) / period


def analyze_market(data):
    closes = data["close"]
    highs = data["high"]
    lows = data["low"]

    price = closes[-1]

    ema9 = ema(closes, 9)
    ema21 = ema(closes, 21)
    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)

    rsi = calculate_rsi(closes)
    macd = ema12 - ema26

    sma10 = sum(closes[-10:]) / 10
    sma20 = sum(closes[-20:]) / 20

    votes = []

    votes.append(
        1 if ema9 > ema21 else -1
    )

    votes.append(
        1 if rsi > 55 else
        -1 if rsi < 45 else 0
    )

    votes.append(
        1 if macd > 0 else -1
    )

    votes.append(
        1 if sma10 > sma20 else -1
    )

    votes.append(
        1 if price > closes[-10] else -1
    )

    previous_high = max(highs[-21:-1])
    previous_low = min(lows[-21:-1])

    if price > previous_high:
        votes.append(1)
    elif price < previous_low:
        votes.append(-1)
    else:
        votes.append(0)

    buy_votes = votes.count(1)
    sell_votes = votes.count(-1)

    agreement = (
        max(buy_votes, sell_votes) / len(votes)
    ) * 100

    if buy_votes >= 4:
        direction = "BUY 🟢"
    elif sell_votes >= 4:
        direction = "SELL 🔴"
    else:
        direction = "WAIT ⚪"

    atr = calculate_atr(highs, lows, closes)

    volatility_percent = (
        atr / price * 100 if price else 0
    )

    risk_percent = min(
        95,
        max(5, volatility_percent * 50)
    )

    if risk_percent < 20:
        risk_level = "منخفض 🟢"
    elif risk_percent < 50:
        risk_level = "متوسط 🟠"
    else:
        risk_level = "مرتفع 🔴"

    entry = price
    stop_loss = None
    target = None

    if direction == "BUY 🟢":
        stop_loss = entry - (atr * 1.5)
        target = entry + (atr * 2)

    elif direction == "SELL 🔴":
        stop_loss = entry + (atr * 1.5)
        target = entry - (atr * 2)

    return {
        "direction": direction,
        "agreement": round(agreement),
        "risk": round(risk_percent, 1),
        "risk_level": risk_level,
        "entry": entry,
        "stop_loss": stop_loss,
        "target": target,
        "buy_votes": buy_votes,
        "sell_votes": sell_votes
    }


async def refresh_markets():
    async def scan_one(symbol):
        try:
            data = await asyncio.to_thread(
                fetch_market, symbol
            )
            result = analyze_market(data)

            market_data[symbol] = {
                "result": result,
                "updated": time.time()
            }

        except Exception as error:
            log.warning("%s: %s", symbol, error)

    await asyncio.gather(
        *(scan_one(symbol) for symbol in SYMBOLS)
    )


def get_best_signal():
    candidates = []

    for symbol, item in market_data.items():
        if time.time() - item["updated"] > 60:
            continue

        result = item["result"]

        candidates.append((
            symbol,
            result
        ))

    if not candidates:
        return None

    # Prefer actual BUY/SELL signals, then strongest agreement.
    active = [
        item for item in candidates
        if item[1]["direction"] != "WAIT ⚪"
    ]

    pool = active if active else candidates

    return max(
        pool,
        key=lambda item: (
            item[1]["agreement"],
            -item[1]["risk"]
        )
    )


def format_price(value):
    if value is None:
        return "—"

    if value >= 100:
        return f"{value:.2f}"

    if value >= 1:
        return f"{value:.4f}"

    return f"{value:.8f}"


def build_message(best):
    if best is None:
        return (
            "🤖 POCKET AI PRO\n\n"
            "⚪ WAIT\n"
            "📡 جاري تحليل العملات العشرة...\n"
            "لم تصل بيانات كافية حالياً."
        )

    symbol, result = best

    message = (
        "🤖 POCKET AI PRO\n\n"
        f"🪙 العملة: {symbol}\n"
        f"📊 القرار: {result['direction']}\n"
        f"🎯 توافق المؤشرات: {result['agreement']}%\n"
        f"⚠️ الريسك التقديري: {result['risk']}%\n"
        f"📍 مستوى الريسك: {result['risk_level']}\n"
        f"💰 الدخول: {format_price(result['entry'])}\n"
        f"🛑 وقف الخسارة: {format_price(result['stop_loss'])}\n"
        f"🏆 الهدف: {format_price(result['target'])}\n\n"
        f"🟢 مؤشرات شراء: {result['buy_votes']}/6\n"
        f"🔴 مؤشرات بيع: {result['sell_votes']}/6\n\n"
        "⏱️ فحص السوق: كل 5 ثوانٍ\n"
        "🕯️ الفريم: دقيقة واحدة\n"
        "⚠️ تحليل آلي غير مضمون."
    )

    return message


async def notify_subscribers(app, message):
    for chat_id in list(subscribers):
        try:
            await app.bot.send_message(
                chat_id=chat_id,
                text=message
            )
        except Exception as error:
            log.warning(
                "Telegram send error: %s", error
            )


async def scan_loop(app):
    global last_alert_key, last_alert_time

    while True:
        try:
            await refresh_markets()
            best = get_best_signal()

            if best:
                symbol, result = best
                alert_key = (
                    symbol,
                    result["direction"]
                )
            else:
                alert_key = ("NONE", "WAIT")

            now = time.time()

            changed = alert_key != last_alert_key
            reminder_due = now - last_alert_time >= 60

            if subscribers and (changed or reminder_due):
                message = build_message(best)

                await notify_subscribers(
                    app, message
                )

                last_alert_key = alert_key
                last_alert_time = now

        except Exception:
            log.exception("Scanner error")

        await asyncio.sleep(SCAN_INTERVAL)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers.add(update.effective_chat.id)

    await update.message.reply_text(
        "🤖 POCKET AI PRO\n\n"
        "✅ تم تشغيل اشتراكك في الإشارات.\n"
        "📡 نراقب 10 عملات رقمية.\n"
        "⏱️ الفحص كل 5 ثوانٍ.\n"
        "🕯️ الفريم: دقيقة واحدة.\n\n"
        "/status - حالة السوق\n"
        "/stop - إيقاف إشعاراتك"
    )

    best = get_best_signal()

    if best:
        await update.message.reply_text(
            build_message(best)
        )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers.discard(update.effective_chat.id)

    await update.message.reply_text(
        "⏹️ توقفت إشعاراتك."
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 POCKET AI PRO\n\n"
        f"📊 العملات: {len(SYMBOLS)}\n"
        f"📡 بيانات متوفرة: {len(market_data)}\n"
        f"⏱️ الفحص: كل {SCAN_INTERVAL} ثوانٍ\n"
        f"🕯️ الفريم: {TIMEFRAME}\n"
        f"👥 المشتركين: {len(subscribers)}"
    )


async def post_init(app):
    app.create_task(scan_loop(app))


def main():
    if not TOKEN:
        raise RuntimeError(
            "TELEGRAM_TOKEN missing from GitHub Secrets"
        )

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("status", status))

    app.run_polling()


if __name__ == "__main__":
    main()
