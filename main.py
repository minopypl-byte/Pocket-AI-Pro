
import os
import logging
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)
TOKEN = os.getenv("TELEGRAM_TOKEN")

cycles = {}

KEYBOARD = ReplyKeyboardMarkup(
    [
        ["📊 تحليل الأسعار", "📚 الاستراتيجيات"],
        ["🔄 دورة تجريبية", "📈 الحالة"],
        ["♻️ إعادة العداد", "❓ المساعدة"],
    ],
    resize_keyboard=True
)


def ema(values, period):
    if len(values) < period:
        return None
    result = sum(values[:period]) / period
    multiplier = 2 / (period + 1)
    for price in values[period:]:
        result = (price - result) * multiplier + result
    return result


def sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def rsi(values, period=14):
    if len(values) < period + 1:
        return None

    changes = [
        values[i] - values[i - 1]
        for i in range(len(values) - period, len(values))
    ]

    gains = sum(max(x, 0) for x in changes) / period
    losses = sum(max(-x, 0) for x in changes) / period

    if losses == 0:
        return 100

    return 100 - (100 / (1 + gains / losses))


def analyze(prices):
    if len(prices) < 30:
        return "❌ لازم تدخل 30 سعر على الأقل."

    signals = []

    # 1. EMA 9 / 21
    e9 = ema(prices, 9)
    e21 = ema(prices, 21)
    signals.append(1 if e9 > e21 else -1)

    # 2. RSI
    rv = rsi(prices)
    if rv is None:
        signals.append(0)
    elif rv < 30:
        signals.append(1)
    elif rv > 70:
        signals.append(-1)
    else:
        signals.append(0)

    # 3. MACD
    macd = ema(prices, 12) - ema(prices, 26)
    signals.append(1 if macd > 0 else -1 if macd < 0 else 0)

    # 4. Bollinger Bands
    middle = sma(prices, 20)
    variance = sum((x - middle) ** 2 for x in prices[-20:]) / 20
    deviation = variance ** 0.5
    if prices[-1] < middle - 2 * deviation:
        signals.append(1)
    elif prices[-1] > middle + 2 * deviation:
        signals.append(-1)
    else:
        signals.append(0)

    # 5. Stochastic approximation
    recent = prices[-14:]
    low, high = min(recent), max(recent)
    stoch = 50 if high == low else (
        (prices[-1] - low) / (high - low) * 100
    )
    signals.append(1 if stoch < 20 else -1 if stoch > 80 else 0)

    # 6. Momentum
    signals.append(
        1 if prices[-1] > prices[-5]
        else -1 if prices[-1] < prices[-5]
        else 0
    )

    # 7. Support and resistance approximation
    support = min(prices[-20:])
    resistance = max(prices[-20:])
    if prices[-1] <= support * 1.002:
        signals.append(1)
    elif prices[-1] >= resistance * 0.998:
        signals.append(-1)
    else:
        signals.append(0)

    # 8. SMA 10 / 20
    signals.append(
        1 if sma(prices, 10) > sma(prices, 20)
        else -1 if sma(prices, 10) < sma(prices, 20)
        else 0
    )

    # 9. Price action
    signals.append(
        1 if prices[-1] > prices[-2] > prices[-3]
        else -1 if prices[-1] < prices[-2] < prices[-3]
        else 0
    )

    # 10. Combined trend
    signals.append(
        1 if e9 > e21 and prices[-1] > middle
        else -1 if e9 < e21 and prices[-1] < middle
        else 0
    )

    up = signals.count(1)
    down = signals.count(-1)
    neutral = signals.count(0)

    up_percent = up * 10
    down_percent = down * 10

    if up >= 7:
        decision = "🟢 الاتجاه الصاعد أقوى"
    elif down >= 7:
        decision = "🔴 الاتجاه الهابط أقوى"
    else:
        decision = "⚪ لا تدخل: الإشارات غير متوافقة"

    return (
        "📊 تحليل Pocket AI Pro\n\n"
        f"🟢 إشارات صعود: {up}/10 ({up_percent}%)\n"
        f"🔴 إشارات هبوط: {down}/10 ({down_percent}%)\n"
        f"⚪ محايدة: {neutral}/10\n\n"
        f"📈 RSI: {rv:.2f}\n"
        f"📉 EMA 9: {e9:.5f}\n"
        f"📉 EMA 21: {e21:.5f}\n\n"
        f"🎯 النتيجة: {decision}\n\n"
        "⚠️ النسب تعبر عن توافق المؤشرات فقط، "
        "وليست احتمال ربح مضمون."
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔥 مرحبا بك في Pocket AI Pro\n\n"
        "بوت تحليل تجريبي يحتوي على 10 استراتيجيات.\n"
        "أرسل 30 سعرا أو أكثر مفصولة بفواصل لتحليلها.",
        reply_markup=KEYBOARD
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📌 طريقة الاستخدام:\n"
        "/start - البداية\n"
        "/strategies - الاستراتيجيات\n"
        "/analyze - شرح التحليل\n"
        "/cycle - دورة تجريبية\n"
        "/status - الحالة\n"
        "/reset - إعادة العداد\n\n"
        "أرسل 30 سعرا أو أكثر مفصولة بفواصل."
    )


async def strategies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📚 الاستراتيجيات العشر:\n\n"
        "1️⃣ EMA 9/21\n"
        "2️⃣ RSI 14\n"
        "3️⃣ MACD\n"
        "4️⃣ Bollinger Bands\n"
        "5️⃣ Stochastic\n"
        "6️⃣ Momentum\n"
        "7️⃣ Support & Resistance\n"
        "8️⃣ SMA 10/20\n"
        "9️⃣ Price Action\n"
        "🔟 Combined Trend\n\n"
        "كلها أدوات تحليل وليست ضمانا للربح."
    )


async def cycle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    cycles[user_id] = cycles.get(user_id, 0)

    if cycles[user_id] >= 10:
        await update.message.reply_text(
            "⛔ وصلت إلى 10 دورات تجريبية. استعمل /reset للبدء من جديد."
        )
        return

    cycles[user_id] += 1
    await update.message.reply_text(
        f"🔄 الدورة التجريبية: {cycles[user_id]}/10\n"
        "هذه مجرد متابعة للعداد، ولا تنفذ أي صفقة."
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    count = cycles.get(user_id, 0)
    await update.message.reply_text(
        f"📈 الحالة: يعمل\n"
        f"🔄 الدورات التجريبية: {count}/10\n"
        "🤖 تحليل الأسعار: متاح\n"
        "💰 تنفيذ الصفقات: غير متاح"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cycles[update.effective_user.id] = 0
    await update.message.reply_text("♻️ تم تصفير عداد الدورات التجريبية.")


async def analyze_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📊 أرسل 30 سعرا أو أكثر مفصولة بفواصل.\n"
        "مثال: 1.10,1.12,1.11,..."
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message.text.strip()

    if message == "📚 الاستراتيجيات":
        await strategies(update, context)
    elif message == "🔄 دورة تجريبية":
        await cycle(update, context)
    elif message == "📈 الحالة":
        await status(update, context)
    elif message == "♻️ إعادة العداد":
        await reset(update, context)
    elif message == "❓ المساعدة":
        await help_command(update, context)
    elif message == "📊 تحليل الأسعار":
        await analyze_help(update, context)
    else:
        try:
            prices = [
                float(x.strip())
                for x in message.replace("\n", ",").split(",")
                if x.strip()
            ]
            result = analyze(prices)
            await update.message.reply_text(result)
        except ValueError:
            await update.message.reply_text(
                "❌ صيغة الأسعار غير صحيحة. استعمل أرقاما مفصولة بفواصل."
            )


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN missing in GitHub Secrets")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("strategies", strategies))
    app.add_handler(CommandHandler("analyze", analyze_help))
    app.add_handler(CommandHandler("cycle", cycle))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, buttons))

    print("Pocket AI Pro is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
