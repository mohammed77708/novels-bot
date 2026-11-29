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
STATE = {"res": [], "hist": []}
KB = ReplyKeyboardMarkup([["▶️ ابدأ", "🏠 القائمة"], ["📚 ابحث عن رواية", "🕘 آخر نتايج"]], resize_keyboard=True)
HELP = "📚 اكتب اسم الرواية أو المؤلف (عربي أو إنجليزي) وهدور عليها في المصادر المجانية (archive.org وويكي مصدر وغوتنبرج)."
AR = ["نجيب محفوظ", "طه حسين", "أحمد خالد توفيق", "يوسف إدريس", "إحسان عبد القدوس", "توفيق الحكيم", "جبران خليل جبران", "المنفلوطي", "كليلة ودمنة", "ألف ليلة وليلة", "المتنبي", "العقاد"]
EN = ["Charles Dickens", "Jane Austen", "Leo Tolstoy", "Dostoevsky", "Victor Hugo", "Mark Twain", "Arthur Conan Doyle", "Agatha Christie", "Jules Verne", "Franz Kafka", "Oscar Wilde", "Shakespeare"]
POP = AR[:6] + EN[:6]
LISTS = {"ar": ("🇪🇬 روايات عربية", AR), "en": ("🌍 روايات أجنبية", EN), "pop": ("⭐ مؤلفين مشهورين", POP)}


def menu():
    return M([[B("🔎 ابحث بالاسم", callback_data="ask")],
              [B("🇪🇬 عربي", callback_data="l:ar"), B("🌍 أجنبي", callback_data="l:en")],
              [B("⭐ مؤلفين مشهورين", callback_data="l:pop"), B("🕘 آخر نتايج", callback_data="last")]])


async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if u.effective_user.id != OWNER:
        return await u.message.reply_text(f"البوت ده خاص. (رقمك {u.effective_user.id})")
    await u.message.reply_text(HELP, reply_markup=menu())
    await u.message.reply_text("الأزرار دايمًا تحت 👇", reply_markup=KB)


async def myid(u: Update, c):
    await u.message.reply_text(f"رقمك: {u.effective_user.id}")


def results_markup(res):
    return M([[B(f"{x['title'][:40]} - {x['author'][:18]}"[:62], callback_data=f"r:{k}")] for k, x in enumerate(res)]
             + [[B("🏠 القائمة", callback_data="home")]])


async def run_search(msg, t):
    await msg.reply_text(f"🔎 بدوّر على: {t}")
    try:
        res = await novels.search(t)
    except Exception:
        log.exception("search failed")
        res = []
    if not res:
        return await msg.reply_text("ملقتش نتايج مجانية بالاسم ده. جرّب اسم تاني أو اسم المؤلف.", reply_markup=menu())
    STATE["res"] = res
    STATE["hist"] = ([t] + [h for h in STATE["hist"] if h != t])[:8]
    await msg.reply_text(f"لقيت {len(res)} نتيجة:", reply_markup=results_markup(res))


async def on_msg(u: Update, c):
    if u.effective_user.id != OWNER:
        log.warning("non-owner user id %s", u.effective_user.id)
        return await u.message.reply_text(f"البوت ده خاص. (رقمك {u.effective_user.id})")
    t = (u.message.text or "").strip()
    if t == "▶️ ابدأ":
        return await start(u, c)
    if t == "🏠 القائمة":
        return await u.message.reply_text("القائمة:", reply_markup=menu())
    if t == "📚 ابحث عن رواية":
        return await u.message.reply_text(HELP)
    if t == "🕘 آخر نتايج":
        return await show_last(u.message)
    if t:
        await run_search(u.message, t)


async def show_last(msg):
    if STATE["res"]:
        await msg.reply_text("آخر نتايج بحث:", reply_markup=results_markup(STATE["res"]))
    if STATE["hist"]:
        await msg.reply_text("آخر عمليات بحث:", reply_markup=M([[B(h[:40], callback_data=f"h:{i}")] for i, h in enumerate(STATE["hist"])]))
    if not STATE["res"] and not STATE["hist"]:
        await msg.reply_text("لسه مفيش بحث. ابدأ من القائمة.", reply_markup=menu())


async def on_cb(u: Update, c):
    q = u.callback_query
    await q.answer()
    if q.from_user.id != OWNER:
        return
    d, m = q.data, q.message
    try:
        if d == "home":
            return await m.reply_text("القائمة:", reply_markup=menu())
        if d == "ask":
            return await m.reply_text(HELP)
        if d == "last":
            return await show_last(m)
        if d.startswith("l:"):
            title, lst = LISTS[d[2:]]
            rows = [[B(n, callback_data=f"a:{d[2:]}:{i}")] for i, n in enumerate(lst)]
            return await m.reply_text(f"{title}:", reply_markup=M(rows + [[B("🏠 القائمة", callback_data="home")]]))
        if d.startswith("a:"):
            _, k, i = d.split(":")
            return await run_search(m, LISTS[k][1][int(i)])
        if d.startswith("h:"):
            return await run_search(m, STATE["hist"][int(d[2:])])
        res = STATE["res"]
        if d.startswith("r:"):
            it = res[int(d[2:])]
            rows = [[B(f["ext"].upper() + (f" ({f['size']/1048576:.1f} MB)" if f["size"] else ""), callback_data=f"d:{d[2:]}:{j}")] for j, f in enumerate(it["files"])]
            return await m.reply_text(f"{it['title']}\n{it['author']}\nالمصدر: {it['src']}\nاختار الصيغة:", reply_markup=M(rows + [[B("🏠 القائمة", callback_data="home")]]))
        if d.startswith("d:"):
            _, i, j = d.split(":")
            it = res[int(i)]
            f = it["files"][int(j)]
            await m.reply_text("⏳ بنزّل الكتاب...")
            data, fname = await novels.download(f["url"], f["ext"], re.sub(r"[^\w\- ]", "", it["title"]).strip()[:50] or "book")
            return await m.reply_document(document=io.BytesIO(data), filename=fname, caption=it["title"])
    except IndexError:
        return await m.reply_text("ابحث تاني.", reply_markup=menu())
    except Exception:
        log.exception("callback failed")
        await m.reply_text("معرفتش أنزّل الملف ده (كبير أو المصدر مش بيرد). جرّب نتيجة تانية.")


async def on_error(u, c: ContextTypes.DEFAULT_TYPE):
    log.warning("handler error: %s (user %s)", c.error, getattr(getattr(u, "effective_user", None), "id", None))


def main():
    if not TOKEN or not OWNER:
        raise SystemExit("BOT_TOKEN and ADMIN_ID required")
    app = Application.builder().token(TOKEN).build()
    app.add_error_handler(on_error)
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
