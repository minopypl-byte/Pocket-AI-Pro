
import os
import math
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, ContextTypes
)

TOKEN = os.getenv("TELEGRAM_TOKEN")

# عدد الدورات التجريبية لكل مستخدم
cycles = {}

def ema(values, period):
    if len(values) < period:
        return None
    result = sum(values[:period]) / period
    alpha = 2 / (period + 1)
    for value in values[period:]:
        result = value * alpha + result * (1 - alpha)
    return result

def sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period

def rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [values[i] - values[i-1]
               for i in range(1, len(values))]
    gains = [max(x, 0) for x in changes[-period:]]
    losses = [max(-x, 0) for x in changes[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100
    return 100 - (100 / (1 + avg_gain / avg_loss))

def analyze(prices):
    if len(prices) < 30:
        return None

    e9 = ema(prices, 9)
    e21 = ema(prices, 21)
    e12 = ema(prices, 12)
    e26 = ema(prices, 26)
    r = rsi(prices)

    middle = sma(prices, 20)
    recent = prices[-20:]
    variance = sum((x - middle) ** 2 for x in recent) / 20
    deviation = math.sqrt(variance)

    upper = middle + 2 * deviation
    lower = middle - 2 * deviation

    signals = []

    # 1 - EMA trend
    signals.append(
        "UP" if e9 > e21 else "DOWN"
    )

    # 2 - RSI
    signals.append(
        "UP" if r < 30 else "DOWN" if r > 70 else "NEUTRAL"
    )

    # 3 - MACD
    macd = e12 - e26
    signals.append(
        "UP" if macd > 0 else "DOWN"
    )

    # 4 - Bollinger Bands
    signals.append(
        "UP" if prices[-1] < lower else
        "DOWN" if prices[-1] > upper else "NEUTRAL"
    )

    # 5 - Stochastic approximation
    high = max(prices[-14:])
    low = min(prices[-14:])
    stoch = 50 if high == low else (
        (prices[-1] - low) / (high - low) * 100
    )
    signals.append(
        "UP" if stoch < 20 else
        "DOWN" if stoch > 80 else "NEUTRAL"
    )

    # 6 - Momentum
    signals.append(
        "UP" if prices[-1] > prices[-5] else "DOWN"
    )

    # 7 - Support and resistance approximation
    signals.append(
        "UP" if prices[-1] > min(prices[-10:]) else
        "DOWN" if prices[-1] < max(prices[-10:]) else "NEUTRAL"
    )

    # 8 - SMA trend
    s10 = sma(prices, 10)
    s20 = sma(prices, 20)
    signals.append("UP" if s10 > s20 else "DOWN")

    # 9 - Short-term price movement
    signals.append(
        "UP" if prices[-1] > prices[-2] else "DOWN"
    )

    # 10 - Combined trend
    signals.append(
        "UP" if e9 > e21 and macd > 0 else
        "DOWN" if e9 < e21 and macd < 0 else "NEUTRAL"
    )

    up = signals.count("UP")
    down = signals.count("DOWN")
    neutral = signals.count("NEUTRAL")

    return signals, up, down, neutral

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        ["📊 الاستراتيجيات", "ℹ️ المساعدة"],
        ["🧪 حالة الدورات", "🔄 إعادة الدورات"]
    ]

    await update.message.reply_text(
        "🤖 مرحبا بك في Pocket AI Pro\n\n"
        "10 استراتيجيات للتحليل الفني.\n"
        "تحليل الأسعار وإحصائيات الإشارات.\n"
        "اختبار 10 دورات تجريبية.\n\n"
        "⚠️ البوت لا ينفذ صفقات حقيقية.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard, resize_keyboard=True
        )
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📌 طريقة الاستخدام:\n\n"
        "/analyze 1,2,3,...\n\n"
        "أدخل 30 سعراً أو أكثر بالترتيب من الأقدم إلى الأحدث.\n"
        "مثال:\n"
        "/analyze 1.10,1.11,1.12,...\n\n"
        "/cycle - تسجيل دورة تجريبية\n"
        "/status - حالة الدورات\n"
        "/reset - إعادة العداد\n"
        "/strategies - عرض الاستراتيجيات"
    )

async def strategies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📊 الاستراتيجيات العشرة:\n\n"
        "1. EMA 9/21\n"
        "2. RSI 14\n"
        "3. MACD\n"
        "4. Bollinger Bands\n"
        "5. Stochastic\n"
        "6. Momentum\n"
        "7. Support & Resistance\n"
        "8. SMA 10/20\n"
        "9. Price Action\n"
        "10. Combined Trend\n\n"
        "النسب تقيس توافق الإشارات فقط، "
        "وليست احتمالات ربح مؤكدة."
    )

async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    raw = " ".join(context.args)

    try:
        prices = [
            float(x.strip())
            for x in raw.replace(" ", "").split(",")
            if x.strip()
        ]
    except ValueError:
        await update.message.reply_text(
            "❌ الأسعار غير صحيحة. استعمل أرقاماً مفصولة بفواصل."
        )
        return

    if len(prices) < 30:
        await update.message.reply_text(
            "❌ نحتاج 30 سعراً على الأقل للتحليل."
        )
        return

    result = analyze(prices)
    signals, up, down, neutral = result

    lines = [
        "🤖 Pocket AI Pro",
        "📊 نتيجة التحليل:",
        "",
        f"🟢 توافق الصعود: {up * 10}%",
        f"🔴 توافق الهبوط: {down * 10}%",
        f"⚪ إشارات محايدة: {neutral}",
        "",
        "تفاصيل الاستراتيجيات:"
    ]

    for i, signal in enumerate(signals, 1):
        emoji = {"UP": "🟢", "DOWN": "🔴", "NEUTRAL": "⚪"}[signal]
        name = {
            1: "EMA", 2: "RSI", 3: "MACD",
            4: "Bollinger", 5: "Stochastic",
            6: "Momentum", 7: "Support/Resistance",
            8: "SMA", 9: "Price Action",
            10: "Combined AI"
        }[i]
        lines.append(f"{i}. {name}: {emoji}")

    if up >= 7:
        decision = "ميل صعودي في الإشارات"
    elif down >= 7:
        decision = "ميل هبوطي في الإشارات"
    else:
        decision = "الإشارات متضاربة - لا توجد أفضلية واضحة"

    lines.extend([
        "",
        "📌 " + decision,
        "",
        "⚠️ هذا توافق مؤشرات تاريخية وليس توقعاً مضموناً."
    ])

    await update.message.reply_text("\n".join(lines))

async def cycle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    current = cycles.get(user_id, 0)

    if current >= 10:
        await update.message.reply_text(
            "🛑 انتهت الدورات العشرة.\n"
            "استعمل /reset لإعادة الاختبار."
        )
        return

    current += 1
    cycles[user_id] = current

    if current == 10:
        message = (
            "🛑 اكتملت 10 دورات تجريبية.\n"
            "توقف النظام تلقائياً."
        )
    else:
        message = f"🧪 الدورة {current}/10 مسجلة."

    await update.message.reply_text(message)

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    current = cycles.get(user_id, 0)

    await update.message.reply_text(
        f"📊 الدورات المسجلة: {current}/10\n"
        f"المتبقي: {10-current}\n"
        + ("🛑 متوقف" if current >= 10 else "🟢 الاختبار متاح")
    )

async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cycles[update.effective_user.id] = 0
    await update.message.reply_text(
        "🔄 تم تصفير عداد الاختبار.\n"
        "تقدر تبدأ 10 دورات جديدة."
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    value = update.message.text

    if value == "📊 الاستراتيجيات":
        await strategies(update, context)
    elif value == "ℹ️ المساعدة":
        await help_command(update, context)
    elif value == "🧪 حالة الدورات":
        await status(update, context)
    elif value == "🔄 إعادة الدورات":
        await reset(update, context)

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN غير موجود في Secrets")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("strategies", strategies))
    app.add_handler(CommandHandler("analyze", analyze_command))
    app.add_handler(CommandHandler("cycle", cycle))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(
        __import__("telegram").ext.MessageHandler(
            __import__("telegram").ext.filters.TEXT & ~__import__("telegram").ext.filters.COMMAND,
            buttons
        )
    )

    app.run_polling()

if __name__ == "__main__":
    main()
