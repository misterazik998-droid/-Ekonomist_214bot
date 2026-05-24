import os, json, random
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = os.environ.get("BOT_TOKEN", "")

# Load questions
with open("questions.json", encoding="utf-8") as f:
    ALL_Q = json.load(f)

SUBJECTS = list(dict.fromkeys(q["s"] for q in ALL_Q))
LETTERS = ["A", "B", "C", "D"]

# User sessions: {user_id: {quiz, idx, score, sel_subjects, count}}
SESSIONS = {}

def get_subject_counts():
    counts = {}
    for q in ALL_Q:
        counts[q["s"]] = counts.get(q["s"], 0) + 1
    return counts

COUNTS = get_subject_counts()

# ── START ──
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    SESSIONS[uid] = {"step": "select_subject", "sel": set(), "count": 30}
    await show_subjects(update, ctx, uid)

async def show_subjects(update, ctx, uid, edit=False):
    sel = SESSIONS[uid]["sel"]
    keyboard = []
    for s in SUBJECTS:
        tick = "✅ " if s in sel else ""
        keyboard.append([InlineKeyboardButton(f"{tick}{s} ({COUNTS[s]})", callback_data=f"subj|{s}")])
    keyboard.append([InlineKeyboardButton("▶️ Boshlash", callback_data="start_quiz")])

    text = "📚 *Iqtisodiyot Testlari*\n\nFan tanlang (bir yoki bir nechtasini):"
    if edit:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def show_count_menu(query, uid):
    keyboard = [
        [InlineKeyboardButton("10 ta", callback_data="cnt|10"),
         InlineKeyboardButton("20 ta", callback_data="cnt|20"),
         InlineKeyboardButton("30 ta", callback_data="cnt|30")],
        [InlineKeyboardButton("50 ta", callback_data="cnt|50"),
         InlineKeyboardButton("100 ta", callback_data="cnt|100"),
         InlineKeyboardButton("Hammasi", callback_data="cnt|0")],
        [InlineKeyboardButton("⬅️ Orqaga", callback_data="back_subject")]
    ]
    await query.edit_message_text("Nechta savol ishlaysiz?", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    data = query.data

    if uid not in SESSIONS:
        SESSIONS[uid] = {"step": "select_subject", "sel": set(), "count": 30}

    sess = SESSIONS[uid]

    if data.startswith("subj|"):
        s = data[5:]
        if s in sess["sel"]:
            sess["sel"].discard(s)
        else:
            sess["sel"].add(s)
        await show_subjects(update, ctx, uid, edit=True)

    elif data == "start_quiz":
        if not sess["sel"]:
            await query.answer("⚠️ Kamida 1 ta fan tanlang!", show_alert=True)
            return
        await show_count_menu(query, uid)

    elif data.startswith("cnt|"):
        cnt = int(data[4:])
        sess["count"] = cnt
        await launch_quiz(query, uid)

    elif data == "back_subject":
        await show_subjects(update, ctx, uid, edit=True)

    elif data.startswith("ans|"):
        await handle_answer(query, uid, data[4:])

    elif data == "next":
        await next_question(query, uid)

    elif data == "restart":
        SESSIONS[uid] = {"step": "select_subject", "sel": set(), "count": 30}
        await show_subjects(update, ctx, uid, edit=True)

async def launch_quiz(query, uid):
    sess = SESSIONS[uid]
    pool = [q for q in ALL_Q if q["s"] in sess["sel"]]
    random.shuffle(pool)
    cnt = sess["count"]
    if cnt > 0:
        pool = pool[:cnt]

    quiz = []
    for q in pool:
        opts = q["o"][:4][:]
        if q["c"] not in opts:
            opts[0] = q["c"]
        random.shuffle(opts)
        quiz.append({"q": q["q"], "c": q["c"], "o": opts, "s": q["s"]})

    sess["quiz"] = quiz
    sess["idx"] = 0
    sess["score"] = 0
    sess["step"] = "quiz"
    await send_question(query, uid)

async def send_question(query, uid):
    sess = SESSIONS[uid]
    idx = sess["idx"]
    q = sess["quiz"][idx]
    total = len(sess["quiz"])

    text = (f"📖 *{q['s']}*\n"
            f"_{idx+1}/{total}_\n\n"
            f"{q['q']}")

    keyboard = []
    for i, opt in enumerate(q["o"]):
        keyboard.append([InlineKeyboardButton(f"{LETTERS[i]}) {opt}", callback_data=f"ans|{i}")])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def handle_answer(query, uid, ans_idx):
    sess = SESSIONS[uid]
    idx = sess["idx"]
    q = sess["quiz"][idx]
    chosen_idx = int(ans_idx)
    chosen = q["o"][chosen_idx]
    correct = q["c"]
    total = len(sess["quiz"])

    if chosen == correct:
        sess["score"] += 1
        result_text = "✅ *To'g'ri!*"
    else:
        result_text = f"❌ *Noto'g'ri!*\nTo'g'ri javob: _{correct}_"

    text = (f"📖 *{q['s']}*\n"
            f"_{idx+1}/{total}_\n\n"
            f"{q['q']}\n\n"
            f"{result_text}")

    btn_label = "Natija 🏆" if idx + 1 >= total else "Keyingi ➡️"
    keyboard = [[InlineKeyboardButton(btn_label, callback_data="next")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def next_question(query, uid):
    sess = SESSIONS[uid]
    sess["idx"] += 1
    if sess["idx"] >= len(sess["quiz"]):
        await show_result(query, uid)
    else:
        await send_question(query, uid)

async def show_result(query, uid):
    sess = SESSIONS[uid]
    score = sess["score"]
    total = len(sess["quiz"])
    pct = round(score / total * 100)

    if pct >= 90: emoji, label = "🏆", "Ajoyib! Siz ustasiz!"
    elif pct >= 75: emoji, label = "🎉", "Zo'r natija!"
    elif pct >= 60: emoji, label = "👍", "Yaxshi, yana o'qing"
    elif pct >= 40: emoji, label = "📖", "Ko'proq o'qish kerak"
    else: emoji, label = "💪", "Yana harakat qiling!"

    text = (f"{emoji} *Natija: {pct}%*\n\n"
            f"✅ To'g'ri: *{score}*\n"
            f"❌ Noto'g'ri: *{total - score}*\n"
            f"📊 Jami: *{total}*\n\n"
            f"_{label}_")

    keyboard = [[InlineKeyboardButton("🔄 Qayta boshlash", callback_data="restart")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("Bot ishga tushdi...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
