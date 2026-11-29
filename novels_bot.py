"""Personal single-user novels bot. Only ADMIN_ID can use it."""
import os, io, re, logging
from telegram import ReplyKeyboardMarkup, Update, InlineKeyboardButton as B, InlineKeyboardMarkup as M
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
import novels

E = os.environ
TOKEN = E.get("BOT_TOKEN", "")
OWNER = int(E.get("ADMIN_ID", "0") or 0)
logging.basicConfig(level=logging.WARNING)
log = logging.getLogger("novels")
STATE = {}
KB = ReplyKeyboardMarkup([["▶️ ابدأ", "📚 ابحث عن رواية"]], resize_keyboard=True)
HELP = "📚 اكتب اسم الرواية أو المؤلف (عربي أو إنجليزي) وهدور عليها في المصادر المجانية (archive.org وغوتنبرج)."


async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if u.effective_user.id != OWNER:
        return await u.message.reply_text("البوت ده خاص.")
    await u.message.reply_text(HELP, reply_markup=KB)


async def myid(u: Update, c):
    await u.message.reply_text(f"رقمك: {u.effective_user.id}")


async def on_msg(u: Update, c):
    if u.effective_user.id != OWNER:
        return await u.message.reply_text("البوت ده خاص.")
    t = (u.message.text or "").strip()
    if t == "▶️ ابدأ":
        return await start(u, c)
    if t == "📚 ابحث عن رواية":
        return await u.message.reply_text(HELP)
    if not t:
        return
    await u.message.reply_text("🔎 بدوّر...")
    try:
        res = await novels.search(t)
    except Exception:
        log.exception("search failed")
        res = []
    if not res:
        return await u.message.reply_text("ملقتش نتايج مجانية بالاسم ده. جرّب اسم تاني أو اسم المؤلف.")
    STATE["res"] = res
    await u.message.reply_text(f"لقيت {len(res)} نتيجة:", reply_markup=M(
        [[B(f"{x['title'][:40]} - {x['author'][:18]}"[:62], callback_data=f"r:{k}")] for k, x in enumerate(res)]))


async def on_cb(u: Update, c):
    q = u.callback_query
    await q.answer()
    if q.from_user.id != OWNER:
        return
    res = STATE.get("res") or []
    d = q.data
    try:
        if d.startswith("r:"):
            it = res[int(d[2:])]
            rows = [[B(f["ext"].upper() + (f" ({f['size']/1048576:.1f} MB)" if f["size"] else ""), callback_data=f"d:{d[2:]}:{j}")] for j, f in enumerate(it["files"])]
            return await q.message.reply_text(f"{it['title']}\n{it['author']}\nالمصدر: {it['src']}\nاختار الصيغة:", reply_markup=M(rows))
        if d.startswith("d:"):
            _, i, j = d.split(":")
            it = res[int(i)]
            f = it["files"][int(j)]
            await q.message.reply_text("⏳ بنزّل الكتاب...")
            data, fname = await novels.download(f["url"], f["ext"], re.sub(r"[^\w\- ]", "", it["title"]).strip()[:50] or "book")
            return await q.message.reply_document(document=io.BytesIO(data), filename=fname, caption=it["title"])
    except IndexError:
        return await q.message.reply_text("ابحث تاني.")
    except Exception:
        log.exception("download failed")
        await q.message.reply_text("معرفتش أنزّل الملف ده (كبير أو المصدر مش بيرد). جرّب نتيجة تانية.")


def main():
    if not TOKEN or not OWNER:
        raise SystemExit("BOT_TOKEN and ADMIN_ID required")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CallbackQueryHandler(on_cb))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_msg))
    url = E.get("WEBHOOK_URL") or E.get("RENDER_EXTERNAL_URL")
    if url:
        app.run_webhook(listen="0.0.0.0", port=int(E.get("PORT", 10000)), url_path=TOKEN,
                        webhook_url=f"{url.rstrip('/')}/{TOKEN}", secret_token=E.get("WEBHOOK_SECRET") or None)
    else:
        app.run_polling()


if __name__ == "__main__":
    main()
