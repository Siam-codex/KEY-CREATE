import datetime
import json
import math
import os
import random
import string
import threading
import time
from flask import Blueprint, jsonify, render_template, request
import requests
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

# Blueprint Setup
admin_bp = Blueprint("admin", __name__)

KEYS_FILE = "keys.json"
ADMIN_PASSWORD = "X4QM"  # আপনার সিক্রেট পাসওয়ার্ড

# ==================== TELEGRAM BOT CONFIG ====================
TELEGRAM_BOT_TOKEN = "9054214057:AAG2icqvs-M2fE1NvP-1BESHawn8d1-gIOY"
TELEGRAM_ADMIN_CHAT_ID = "9254847922"

# প্রতি পেজে কতটি Key দেখাবে
KEYS_PER_PAGE = 8
admin_states = {}

# Thread safety lock for JSON handling
file_lock = threading.Lock()


# ==================== HELPER FUNCTIONS ====================
def load_keys():
    with file_lock:
        if not os.path.exists(KEYS_FILE):
            return {}
        with open(KEYS_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return {}


def save_keys(data):
    with file_lock:
        with open(KEYS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)


def generate_random_key(length=12):
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choice(chars) for _ in range(length))


def _send_tg_async(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_ADMIN_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram Error: {e}")


def send_telegram_key_creation_notification(
    key_name, total_limit, daily_limit, expiry_time=0
):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_ADMIN_CHAT_ID:
        print("Telegram Config Missing!")
        return

    try:
        exp_timestamp = int(expiry_time) if expiry_time else 0
    except (ValueError, TypeError):
        exp_timestamp = 0

    if exp_timestamp > 0:
        exp_date = datetime.datetime.fromtimestamp(exp_timestamp)
        expire_text = f"<code>{exp_date.strftime('%d-%m-%Y %I:%M %p')}</code>"
    else:
        expire_text = "<code>Unlimited / Lifetime</code>"

    message = (
        f"<tg-emoji emoji-id='6120726896750629340'>🔥</tg-emoji> <b>WELCOME TO SIAM LIKE API!</b> <tg-emoji emoji-id='6325552203469689364'>⚡</tg-emoji>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<tg-emoji emoji-id='6010097953773983121'>✔️</tg-emoji> আপনার API Key সফলভাবে অ্যাক্টিভ করা হয়েছে! 🚀\n\n"
        f"<tg-emoji emoji-id='5307843983102204243'>🔑</tg-emoji> <b>YOUR API KEY DETAILS:</b>\n"
        f"• KEY : <code>{key_name}</code>\n"
        f"• <tg-emoji emoji-id='5246762912428603768'>✔️</tg-emoji> Daily Limit : <code>{daily_limit} Likes</code>\n"
        f"• <tg-emoji emoji-id='5231200819986047254'>✔️</tg-emoji> Total Limit : <code>{total_limit} Credits</code>\n"
        f"• <tg-emoji emoji-id='6010097953773983121'>⌛</tg-emoji> Expiration : {expire_text}\n\n"
        f"<tg-emoji emoji-id='5375177250553487549'>🌐</tg-emoji> <b>WEBSITE DASHBOARD:</b>\n"
        f"https://siam-api-shop.onrender.com/\n\n"
        f"<tg-emoji emoji-id='5271604874419647061'>✔️</tg-emoji> <b>API ENDPOINT URL:</b>\n"
        f"<code>https://siam-api-shop.onrender.com/like?uid=TARGET_UID&region=bd&key={key_name}</code>\n\n"
        f"<tg-emoji emoji-id='5987699841059262863'>❓</tg-emoji> <b>HOW TO USE:</b>\n"
        f"১. URL-এর <code>TARGET_UID</code> এর জায়গায় গেমের <b>UID</b> বসান এবং <code>key</code> এর জায়গায় আপনার 🗝️ KEY রেখে কল/ব্যবহার করুন।\n"
        f"২. ওয়েবসাইটে ঢুকলেই আপনার Key দিয়ে লগইন করে লিমিট, ডেইলি ইউজেস ও রিমেইনিং ক্রেডিট চেক করতে পারবেন।\n\n"
        f"<tg-emoji emoji-id='5467416419173939737'>👑</tg-emoji> <i>কোনো সহযোগিতার প্রয়োজন হলে এডমিনকে নক দিন:</i>\n"
        f"<tg-emoji emoji-id='6113754296518447911'>✔️</tg-emoji> <b>ADMIN :</b> @SIAM_CODEXX\n\n"
        f"<tg-emoji emoji-id='5190640287008956354'>💎</tg-emoji> <i>Powered by SIAM</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )

    threading.Thread(target=_send_tg_async, args=(message,), daemon=True).start()


# ==========================================
# 🔵 TELEGRAM BOT HANDLERS (ADMIN BOT)
# ==========================================
def register_telegram_handlers(bot, TELEGRAM_ADMIN_CHAT_ID):

    @bot.message_handler(commands=["notice"])
    def show_notice_keys(message):
        if str(message.chat.id) != str(TELEGRAM_ADMIN_CHAT_ID):
            return
        send_key_selector(message.chat.id, page=1)

    def send_key_selector(chat_id, page=1, message_id=None):
        keys = load_keys()
        key_names = list(keys.keys())

        if not key_names:
            bot.send_message(chat_id, "❌ কোনো Active Key পাওয়া যায়নি!")
            return

        total_pages = math.ceil(len(key_names) / KEYS_PER_PAGE)
        start_idx = (page - 1) * KEYS_PER_PAGE
        end_idx = start_idx + KEYS_PER_PAGE
        current_keys = key_names[start_idx:end_idx]

        markup = InlineKeyboardMarkup(row_width=2)
        buttons = [
            InlineKeyboardButton(
                text=f"🔑 {k}", callback_data=f"sel_key:{k}"
            )
            for k in current_keys
        ]
        markup.add(*buttons)

        nav_buttons = []
        if page > 1:
            nav_buttons.append(
                InlineKeyboardButton(
                    "⬅️ Prev", callback_data=f"page:{page - 1}"
                )
            )
        if page < total_pages:
            nav_buttons.append(
                InlineKeyboardButton(
                    "Next ➡️", callback_data=f"page:{page + 1}"
                )
            )

        if nav_buttons:
            markup.row(*nav_buttons)

        text = f"📢 <b>একটি Key সিলেক্ট করুন:</b>\n<i>(Page {page} of {total_pages})</i>"

        if message_id:
            bot.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=message_id,
                parse_mode="HTML",
                reply_markup=markup,
            )
        else:
            bot.send_message(
                chat_id, text, parse_mode="HTML", reply_markup=markup
            )

    @bot.callback_query_handler(func=lambda call: True)
    def handle_callbacks(call):
        chat_id = call.message.chat.id

        if call.data.startswith("page:"):
            page = int(call.data.split(":")[1])
            send_key_selector(
                chat_id, page=page, message_id=call.message.message_id
            )

        elif call.data.startswith("sel_key:"):
            selected_key = call.data.split(":")[1]
            admin_states[chat_id] = selected_key
            bot.send_message(
                chat_id,
                f"🎯 **Key সিলেক্ট করা হয়েছে:** `{selected_key}`\n\nএবার নোটিশ টেক্সট টাইপ করে পাঠান:",
                parse_mode="Markdown",
            )

        elif call.data.startswith("del_notic:"):
            target_key = call.data.split(":")[1]
            keys = load_keys()
            if target_key in keys:
                keys[target_key]["notice"] = ""
                save_keys(keys)
                bot.answer_callback_query(
                    call.id, "✅ নোটিশ রিমুভ করা হয়েছে!"
                )
                bot.edit_message_text(
                    f"🗑️ `{target_key}` এর নোটিশ রিমুভ করা হয়েছে।",
                    chat_id=chat_id,
                    message_id=call.message.message_id,
                    parse_mode="Markdown",
                )

    @bot.message_handler(
        func=lambda msg: str(msg.chat.id) == str(TELEGRAM_ADMIN_CHAT_ID)
    )
    def receive_notice_text(message):
        chat_id = message.chat.id

        if chat_id in admin_states:
            target_key = admin_states[chat_id]
            notice_text = message.text.strip()

            keys = load_keys()
            if target_key in keys:
                keys[target_key]["notice"] = notice_text
                save_keys(keys)
                bot.send_message(
                    chat_id,
                    f"🚀 **নোটিশ সফলভাবে পাঠানো হয়েছে!**\n\n🔑 **Key:** `{target_key}`\n📢 **Notice:** {notice_text}",
                    parse_mode="Markdown",
                )
            del admin_states[chat_id]

    @bot.message_handler(commands=["all_notic"])
    def show_all_notices(message):
        if str(message.chat.id) != str(TELEGRAM_ADMIN_CHAT_ID):
            return

        keys = load_keys()
        has_notices = False

        for k, v in keys.items():
            if v.get("notice"):
                has_notices = True
                markup = InlineKeyboardMarkup()
                markup.add(
                    InlineKeyboardButton(
                        "❌ Remove Notice", callback_data=f"del_notic:{k}"
                    )
                )
                bot.send_message(
                    message.chat.id,
                    f"🔑 **Key:** `{k}`\n📢 **Notice:** {v['notice']}",
                    parse_mode="Markdown",
                    reply_markup=markup,
                )

        if not has_notices:
            bot.send_message(
                message.chat.id, "ℹ️ বর্তমানে কোনো এক্টিভ নোটিশ নেই।"
            )


# ==================== WEB DASHBOARD ROUTE ====================
@admin_bp.route("/admin", methods=["GET"])
def admin_dashboard():
    user_secret = request.args.get("secret")
    
    if user_secret != ADMIN_PASSWORD:
        return "Unauthorized Access!", 401
        
    return render_template('admin.html', secret=user_secret)


# ==================== BACKEND API ENDPOINTS ====================
@admin_bp.route("/admin/api/generate", methods=["GET"])
def api_generate():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    custom_name = request.args.get("name", "").strip()
    limit = request.args.get("limit", type=int)
    daily = request.args.get("daily", type=int, default=0)
    days = request.args.get("day", type=int, default=0)

    if limit is None:
        return jsonify({"status": "error", "message": "Limit required"}), 400

    keys = load_keys()
    key_name = custom_name if custom_name else generate_random_key()

    expiry_time = int(time.time()) + (days * 86400) if days > 0 else 0

    keys[key_name] = {
        "total": limit,
        "used": 0,
        "remains": limit,
        "daily_limit": daily,
        "daily_used": 0,
        "blacklisted": False,
        "expiry_time": expiry_time,
        "is_expired": False,
    }

    save_keys(keys)

    send_telegram_key_creation_notification(
        key_name=key_name,
        total_limit=limit,
        daily_limit=daily,
        expiry_time=expiry_time,
    )

    return jsonify({
        "status": "success",
        "key": key_name,
        "limit": limit,
        "expiry_time": expiry_time,
    })


@admin_bp.route("/admin/api/get_key", methods=["GET"])
def api_get_key():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key", "").strip()
    keys = load_keys()

    if key in keys:
        return jsonify({"status": "success", "key": key, "data": keys[key]})
    return jsonify({"status": "error", "message": "Key not found"}), 404


@admin_bp.route("/admin/api/modify", methods=["GET"])
def api_modify():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key")
    amount = request.args.get("amount", type=int)
    action = request.args.get("action")

    keys = load_keys()
    if key not in keys or amount is None:
        return jsonify({"status": "error", "message": "Invalid Request"}), 400

    if action == "add":
        keys[key]["total"] += amount
        keys[key]["remains"] += amount
        msg = f"Added {amount} limit."
    elif action == "deduct":
        keys[key]["remains"] = max(0, keys[key]["remains"] - amount)
        msg = f"Removed {amount} limit."

    save_keys(keys)
    return jsonify({"status": "success", "message": msg})


@admin_bp.route("/admin/api/update_daily", methods=["GET"])
def api_update_daily():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key")
    daily = request.args.get("daily", type=int)

    keys = load_keys()
    if key not in keys or daily is None:
        return jsonify({"status": "error", "message": "Invalid Request"}), 400

    keys[key]["daily_limit"] = daily
    save_keys(keys)
    return jsonify({"status": "success", "message": f"Daily limit updated to {daily}."})


@admin_bp.route("/admin/api/delete_key", methods=["GET"])
def api_delete_key():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key")
    keys = load_keys()

    if key in keys:
        del keys[key]
        save_keys(keys)
        return jsonify({"status": "success", "message": f"Key '{key}' deleted permanently."})

    return jsonify({"status": "error", "message": "Key not found"}), 404


@admin_bp.route("/admin/api/blacklist_key", methods=["GET"])
def api_blacklist_key():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key")
    keys = load_keys()

    if key in keys:
        keys[key]["blacklisted"] = True
        save_keys(keys)
        return jsonify({"status": "success", "message": f"Key '{key}' is now BLACKLISTED!"})

    return jsonify({"status": "error", "message": "Key not found"}), 404


@admin_bp.route("/admin/api/unblacklist_key", methods=["GET"])
def api_unblacklist_key():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    key = request.args.get("key")
    keys = load_keys()

    if key in keys:
        keys[key]["blacklisted"] = False
        save_keys(keys)
        return jsonify({"status": "success", "message": f"Key '{key}' has been UNBLACKLISTED!"})

    return jsonify({"status": "error", "message": "Key not found"}), 404


@admin_bp.route("/admin/api/all_keys", methods=["GET"])
def api_all_keys():
    if request.args.get("secret") != ADMIN_PASSWORD:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    return jsonify(load_keys())
