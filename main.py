
import os
import asyncio
import logging
import time
import requests

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

TOKEN = os.getenv("TELEGRAM_TOKEN")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "DOGEUSDT",
    "ADAUSDT",
    "LTCUSDT",
    "TRXUSDT",
    "AVAXUSDT"
]

subscribers = set()
market_data = {}
running = False


def get_prices(symbol):
    url = "https://api.binance.com/api/v3/klines"

    response = requests.get(
        url,
        params={
            "symbol": symbol,
            "interval": "1m",
            "limit": 100
        },
        timeout=10
    )

    response.raise_for_status()
    candles = response.json()

    return [
        float(candle[4])
        for candle in candles
        if candle[6] < int(time.time() * 1000)
    ]


def ema(values, period):
    if len(values) < period:
        return None

    result = sum(values[:period]) / period
    multiplier = 2 / (period + 1)

    for value in values[period:]:
        result = (value - result) * multiplier + result

    return result


def rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(x, 0) for x in changes[-period:]]
    losses = [max(-x, 0) for x in changes[-period:]]

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    if avg_loss == 0:
        return 100

    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def analyze(prices):
    if len(prices) < 30:
        return None

    votes = []

    # 1 EMA
    votes.append(
        1 if ema(prices, 9) > ema(prices, 21) else -1
    )

    # 2 RSI
    value = rsi(prices)
    votes.append(
        1 if value > 55 else -1 if value < 45 else 0
    )

    # 3 MACD
    macd = ema(prices, 12) - ema(prices, 26)
    votes.append(1 if macd > 0 else -1)

    # 4 SMA
    sma10 = sum(prices[-10:]) / 10
    sma20 = sum(prices[-20:]) / 20
    votes.append(1 if sma10 > sma20 else -1)

    # 5 Momentum
    votes.append(
        1 if prices[-1] > prices[-10] else -1
    )

    # 6 Short trend
    votes.append(
        1 if prices[-1] > prices[-5] else -1
    )

    # 7 Long trend
    votes.append(
        1 if prices[-1] > prices[-20] else -1
    )

    # 8 Bollinger middle
    middle = sum(prices[-20:]) / 20
    votes.append(1 if prices[-1] > middle else -1)

    # 9 Price action
    votes.append(
        1 if prices[-1] > prices[-2] else -1
    )

    # 10 Breakout
    high = max(prices[-20:-1])
    low = min(prices[-20:-1])

    if prices[-1] > high:
        votes.append(1)
    elif prices[-1] < low:
        votes.append(-1)
    else:
        votes.append(0)

    buy = votes.count(1)
    sell = votes.count(-1)

    if buy >= 8:
        direction = "BUY 🟢"
        agreement = buy * 10
    elif sell >= 8:
        direction = "SELL 🔴"
        agreement = sell * 10
    else:
        direction = "WAIT ⚪"
        agreement = max(buy, sell) * 10

    changes = [
        prices[i] - prices[i - 1]
        for i in range(1, len(prices))
    ]

    volatility = (
        sum(abs(x) for x in changes[-20:]) / 20
    )

    volatility_percent = (
        volatility / prices[-1] * 100
        if prices[-1] else 0
    )

    if volatility_percent > 0.5:
        risk = "مرتفع 🔴"
    elif volatility_percent > 0.15:
        risk = "متوسط 🟠"
    else:
        risk = "منخفض 🟢"

    return {
        "direction": direction,
        "agreement": agreement,
        "risk": risk,
        "votes": f"{buy}/10 BUY و {sell}/10 SELL"
    }


async def refresh_all():
    for symbol in SYMBOLS:
        try:
            prices = await asyncio.to_thread(
                get_prices, symbol
            )

            result = analyze(prices)

            if result:
                market_data[symbol] = {
                    "analysis": result,
                    "updated": time.time()
                }

        except Exception as error:
            log.warning("%s: %s", symbol, error)


def get_best():
    candidates = []

    for symbol, data in market_data.items():
        if time.time() - data["updated"] > 90:
            continue

        result = data["analysis"]

        if result["direction"] != "WAIT ⚪":
            candidates.append((symbol, result))

    if not candidates:
        return None

    return max(
        candidates,
        key=lambda item: item[1]["agreement"]
    )


async def scan_loop(app):
    global running

    while running:
        await refresh_all()

        best = get_best()

        if best:
            symbol, result = best

            message = (
                "🤖 POCKET AI PRO\n\n"
                "🏆 أفضل عملة حالياً: " + symbol + "\n"
                "📊 الإشارة: " + result["direction"] + "\n"
                "📈 توافق المؤشرات: " +
                str(result["agreement"]) + "%\n"
                "⚠️ المخاطرة: " + result["risk"] + "\n"
                "🧠 الاستراتيجيات: " + result["votes"] + "\n\n"
                "⏱️ تحديث: " + time.strftime("%H:%M:%S") +
                "\n\n"
                "⚠️ توافق المؤشرات ليس احتمال ربح."
            )
        else:
            message = (
                "🤖 POCKET AI PRO\n\n"
                "🔍 جاري البحث في العملات الرقمية...\n"
                "⚪ لا توجد فرصة واضحة حالياً."
            )

        for chat_id in list(subscribers):
            try:
                await app.bot.send_message(
                    chat_id=chat_id,
                    text=message
                )
            except Exception as error:
                log.warning("Telegram: %s", error)

        await asyncio.sleep(5)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global running

    subscribers.add(update.effective_chat.id)

    if not running:
        running = True
        asyncio.create_task(scan_loop(context.application))

    await update.message.reply_text(
        "🤖 POCKET AI PRO\n\n"
        "✅ Crypto scanner started\n"
        "📊 10 العملات الرقمية\n"
        "⏱️ الفحص كل 5 ثوانٍ\n"
        "🏆 اختيار أفضل فرصة\n\n"
        "/stop لإيقاف الإشعارات\n"
        "/status حالة البوت"
    )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers.discard(update.effective_chat.id)

    await update.message.reply_text(
        "⏹️ توقفت إشعاراتك."
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 POCKET AI PRO\n"
        f"📊 العملات: {len(SYMBOLS)}\n"
        f"📡 بيانات محللة: {len(market_data)}\n"
        "⏱️ الفحص: كل 5 ثوانٍ\n"
        "🕯️ الفريم: دقيقة واحدة"
    )


def main():
    if not TOKEN:
        raise RuntimeError(
            "TELEGRAM_TOKEN missing from GitHub Secrets"
        )

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("status", status))

    app.run_polling()


if __name__ == "__main__":
    main()
