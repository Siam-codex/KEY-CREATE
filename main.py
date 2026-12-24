import os
import json
import time
import threading
from datetime import datetime
import pytz
import requests
from apscheduler.schedulers.background import BackgroundScheduler
from admin import admin_bp
from flask import Flask, Blueprint, jsonify, render_template, request

# ==================== APP INITIALIZATION ====================

TARGET_API = "https://siam-like-api-shop.vercel.app/siam"

# 🟢 আগে app অবজেক্ট তৈরি করা হলো
app = Flask(__name__, template_folder="templates")

# 🟢 এবার app এর কনফিগারেশন সেট হবে
app.config['DEBUG'] = False
app.config['SECRET_KEY'] = 'siam-like-api-shop-key'

# 🟢 থ্রেড লক ও ফাইল কনফিগারেশন
file_lock = threading.Lock()

KEYS_FILE = "keys.json"
LOGS_FILE = "logs.json"
CONTACT_WHATSAPP = "08927979279"

TELEGRAM_BOT_TOKEN = "9054214057:AAG2icqvs-M2fE1NvP-1BESHawn8d1-gIOY"
TELEGRAM_ADMIN_CHAT_ID = "9254847922"

DAILY_LOGS = {
    "count": 0,
    "uids": []
}

# ==========================================
# 📡 TELEGRAM BOT CORE HELPER FUNCTIONS
# ==========================================


def _send_tg_chat(chat_id, message):
    """সরাসরি টেলিগ্রাম বট এপিআই দিয়ে মেসেজ সেন্ড করে"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    try:
        res = requests.post(url, json=payload, timeout=8)
        print(f"[TG BOT LOG]: Sent message to {chat_id} | Status Code: {res.status_code}")
    except Exception as e:
        print(f"[TG BOT ERROR]: {e}")

def _send_split_tg_message(chat_id, text, limit=3500):
    """মেসেজ বড় হলে কেটে পার্ট-পার্ট করে পাঠায়"""
    if len(text) <= limit:
        _send_tg_chat(chat_id, text)
        return

    lines = text.split("\n")
    current_part = ""
    part_number = 1

    for line in lines:
        if len(current_part) + len(line) + 1 > limit:
            header = f"<b>[PART {part_number}]</b>\n" if part_number > 1 else ""
            _send_tg_chat(chat_id, header + current_part)
            current_part = line + "\n"
            part_number += 1
            time.sleep(0.5)
        else:
            current_part += line + "\n"

    if current_part:
        _send_tg_chat(chat_id, f"<b>[PART {part_number}]</b>\n" + current_part)




# ==========================================
# ⚙️ CONFIG & CONSTANTS
# ==========================================
TELEGRAM_BOT_TOKEN = "9054214057:AAG2icqvs-M2fE1NvP-1BESHawn8d1-gIOY"

# ==========================================
# 📡 TELEGRAM HELPER FUNCTIONS
# ==========================================
def _send_tg_chat(chat_id, message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram Reply Error: {e}")

def _send_split_tg_message(chat_id, text, limit=3500):
    if len(text) <= limit:
        _send_tg_chat(chat_id, text)
        return

    lines = text.split("\n")
    current_part = ""
    part_number = 1

    for line in lines:
        if len(current_part) + len(line) + 1 > limit:
            header = f"<b>[PART {part_number}]</b>\n" if part_number > 1 else ""
            _send_tg_chat(chat_id, header + current_part)
            current_part = line + "\n"
            part_number += 1
        else:
            current_part += line + "\n"

    if current_part:
        _send_tg_chat(chat_id, f"<b>[PART {part_number}]</b>\n" + current_part)

# ==========================================
# 🤖 TELEGRAM WEBHOOK (COMMAND SYSTEM)
# ==========================================
@app.route("/telegram/webhook", methods=["POST"])
def telegram_webhook():
    global DAILY_LOGS
    data = request.get_json(force=True, silent=True) or {}
    
    print(f"[WEBHOOK RECEIVED DATA]: {data}")

    if "message" in data:
        chat_id = data["message"].get("chat", {}).get("id")
        text = data["message"].get("text", "").strip()
        
        # 1️⃣ /help বা /start - মেনু
        if text.startswith("/help") or text.startswith("/start"):
            help_msg = (
                f'<tg-emoji emoji-id="5224607267797606837">☄️</tg-emoji> <b>SIAM API BOT CONTROL MENU</b>\n'
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f'<tg-emoji emoji-id="5231200819986047254">📊</tg-emoji> <code>/daily_check</code> - আজকের মোট ইউজেস ও UID লিস্ট\n'
                f'<tg-emoji emoji-id="5307843983102204243">🔑</tg-emoji> <code>/all_key</code> - মোট Key ও Remaining Credits\n'
                f'<tg-emoji emoji-id="5287267357427776826">✅</tg-emoji> <code>/daily_KEYNAME</code> - নির্দিষ্ট Key-এর ইনফো (ex: /daily_SIAM123)\n\n'
                f"<tg-emoji emoji-id='5260573349704120144'>🏆</tg-emoji> <i>SIAM LIKE API SYSTEM</i>"
                f"<tg-emoji emoji-id='5370604433233177619'>📄</tg-emoji>  <code>/backup</code> - আপনার ফাইল গুলো ডাউনলোড করুন"
            )
            _send_tg_chat(chat_id, help_msg)

                # 2️⃣ /daily_check - প্রিমিয়াম ইমোজি ও সম্পূর্ণ তথ্য সহ
        elif text.startswith("/daily_check"):
            all_logs = load_logs()
            
            total_uses = 0
            details_list = []

            # logs.json থেকে আজকের সমস্ত ডাটা সংগ্রহ করা
            if isinstance(all_logs, dict):
                for key_name, logs in all_logs.items():
                    if isinstance(logs, list):
                        for log in logs:
                            total_uses += 1
                            uid_val = log.get("uid", "N/A")
                            likes = log.get("likes_given", 0)
                            
                            details_list.append(
                                f"<tg-emoji emoji-id='5836782704686798781'>🆔</tg-emoji> <code>{uid_val}</code> | "
                                f"<tg-emoji emoji-id='5307843983102204243'>🔑</tg-emoji> <code>{key_name}</code> | "
                                f"<tg-emoji emoji-id='5287267357427776826'>✅</tg-emoji> <b>+{likes} Likes</b>"
                            )

            if details_list:
                formatted_logs = "\n".join(details_list)
            else:
                formatted_logs = "<i>আজকে (ভোর ৪:০০ টার পর থেকে) কোনো কমান্ড ব্যবহার হয়নি।</i> 😓"

            report = (
                f"<tg-emoji emoji-id='5231200819986047254'>📊</tg-emoji> <b>DAILY USAGE MONITOR</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<tg-emoji emoji-id='5224607267797606837'>☄️</tg-emoji> <b>Total Use :</b> <code>{total_uses}</code> UIDs\n\n"
                f"<tg-emoji emoji-id='5195450074854865713'>📝</tg-emoji> <b>Detailed Usage List :</b>\n"
                f"{formatted_logs}\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<tg-emoji emoji-id='6285281181353123311'>⭐</tg-emoji> <tg-emoji emoji-id='6055392464129236838'>🏆</tg-emoji> <i>SIAM LIKE API SYSTEM</i>"
            )
            _send_split_tg_message(chat_id, report)


        # 3️⃣ /all_key
        elif text.startswith("/all_key"):
            keys = load_keys()
            total_keys = len(keys)
            total_remains_sum = sum(data.get("remains", 0) for data in keys.values() if isinstance(data, dict))
            
            key_details = ""
            for name, data in keys.items():
                if isinstance(data, dict):
                    key_details += f"• <b>Key:</b> <code>{name}</code> | <b>Remains:</b> {data.get('remains', 0)}\n"

            report = (
                f"<blockquote>"
                f"<tg-emoji emoji-id='5307843983102204243'>🔑</tg-emoji> <b>ALL KEYS OVERVIEW</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<tg-emoji emoji-id='6129727043669072880'>🎁</tg-emoji><b>Total key :</b> <code>{total_keys}</code>\n"
                f"<tg-emoji emoji-id='5422536330213088080'>📦</tg-emoji><b>Total Remains :</b> <code>{total_remains_sum}</code> Credits\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"{key_details}"
                f"</blockquote>"
            )
            _send_split_tg_message(chat_id, report)

                # 4️⃣ /daily_{key_name}
        elif text.startswith("/daily_"):
            target_key = text.replace("/daily_", "").split("@")[0].strip()
            all_logs = load_logs()
            user_logs = all_logs.get(target_key, [])

            if not user_logs:
                _send_tg_chat(chat_id, f"⚠️ Key <code>{target_key}</code> এর জন্য কোনো লগ পাওয়া যায়নি!")
                return jsonify({"status": "ok"}), 200

            uids_text = ""
            for idx, log in enumerate(user_logs, 1):
                full_resp = log.get("full_response", {})
                player_name = full_resp.get("PlayerNickname", "N/A")
                uids_text += f"{idx}. <tg-emoji emoji-id='5836782704686798781'>🆔</tg-emoji> <code>{log.get('uid')}</code> | <b>{player_name}</b> | <tg-emoji emoji-id='5287267357427776826'>✅</tg-emoji> (+{log.get('likes_given', 0)})\n"

            report = (
                f"<tg-emoji emoji-id='5195450074854865713'>📝</tg-emoji> <b>LOGS FOR KEY:</b> <code>{target_key}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<tg-emoji emoji-id='5224607267797606837'>☄️</tg-emoji> <b>Total Command :</b> <code>{len(user_logs)}</code>\n\n"
                f"{uids_text}\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<tg-emoji emoji-id='6285281181353123311'>⭐</tg-emoji> <tg-emoji emoji-id='6055392464129236838'>🏆</tg-emoji> <i>SIAM LIKE API SYSTEM</i>"
            )
            _send_split_tg_message(chat_id, report)

        # 5️⃣ /backup (সঠিক Indentation ও Premium Emoji সহ)
        elif text.startswith("/backup"):
            import os
            file_path = "keys.json"
            
            if os.path.exists(file_path):
                _send_tg_chat(chat_id, "<tg-emoji emoji-id='5224607267797606837'>☄️</tg-emoji> <i>Generating keys.json backup file...</i>")
                caption = (
                    f"<tg-emoji emoji-id='5307843983102204243'>🔑</tg-emoji> <b>KEYS DATABASE BACKUP</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<tg-emoji emoji-id='5287267357427776826'>✅</tg-emoji> <i>Successfully generated keys.json backup!</i>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<tg-emoji emoji-id='6285281181353123311'>⭐</tg-emoji> <tg-emoji emoji-id='6055392464129236838'>🏆</tg-emoji> <i>SIAM LIKE API SYSTEM</i>"
                )
                _send_tg_document(chat_id, file_path, caption=caption)
            else:
                _send_tg_chat(chat_id, "⚠️ <code>keys.json</code> ফাইলটি খুঁজে পাওয়া যায়নি!")
            
    return jsonify({"status": "ok"}), 200


# ==========================================
# ⏰ SCHEDULER INITIALIZATION & 4:00 AM RESET
# ==========================================
# রাত ১:০০ টায় নিরাপদ ডেইলি লিমিট রিসেট (কোনো Key বা Limit ডিলিট হবে না)
import os
import json
import time
from datetime import datetime
import pytz
from apscheduler.schedulers.background import BackgroundScheduler

# Safe Daily Reset Function
def safe_reset_daily_limits():
    global DAILY_LOGS
    
    with file_lock:
        if not os.path.exists(KEYS_FILE):
            return
        
        # ১. ফাইল থেকে ডাটা রিড করা
        try:
            with open(KEYS_FILE, "r", encoding="utf-8") as f:
                keys = json.load(f)
        except Exception as e:
            print(f"Error reading keys: {e}")
            return

        # ২. শুধুমাত্র daily_used জিরো (0) করা
        for key, data in keys.items():
            if isinstance(data, dict):
                data["daily_used"] = 0

        # ৩. ডাটা ফাইলে পুনরায় সেভ করা
        try:
            with open(KEYS_FILE, "w", encoding="utf-8") as f:
                json.dump(keys, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Error writing keys: {e}")
            return

    # ৪. লকিং ব্লকের বাইরে লগ ফাইল ও মেমোরি রিসেট করা
    save_logs({})
    DAILY_LOGS = {"count": 0, "uids": []}
        
    print(f"[{datetime.now()}] Daily limits reset successfully without deleting any key!")


# ==================== SCHEDULER SETUP ====================
bd_tz = pytz.timezone("Asia/Dhaka")
scheduler = BackgroundScheduler(timezone=bd_tz)

# সঠিক ফাংশনের নাম (safe_reset_daily_limits) পাস করা হলো
scheduler.add_job(safe_reset_daily_limits, 'cron', hour=4, minute=0)

if not scheduler.running:
    scheduler.start()

def check_expired_keys():
    """ব্যাকগ্রাউন্ডে সময় শেষ হওয়া কিগুলো চেক করে পয়েন্ট জিরো করবে"""
    try:
        keys = load_keys()
        current_time = int(time.time())
        updated = False

        for key_name, data in keys.items():
            expiry = data.get("expiry_time", 0)
            
            # মেয়াদ শেষ কিন্তু এখনো পয়েন্ট জিরো করা হয়নি
            if expiry > 0 and current_time >= expiry and not data.get("is_expired"):
                data["remains"] = 0
                data["daily_limit"] = 0
                data["is_expired"] = True
                updated = True

                # এডমিন টেলিগ্রামে পাঠানো প্রিমিয়াম বট নোটিফিকেশন
                bot_msg = (
                    f"<b>☠️ [SYSTEM AUTOMATION BOT]</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<b>⚠️ KEY EXPIRED & AUTO CLEARED ☠️</b>\n\n"
                    f"🔑 <b>Key:</b> <code>{key_name}</code>\n"
                    f"⏱️ <b>Status:</b> <code>Time Limit Exceeded</code>\n"
                    f"🛑 <b>Action Taken:</b> Key limits reset to <b>0</b> automatically by System Security.\n"
                    f"━━━━━━━━━━━━━━━━━━━━━"
                )
                _send_tg_async(bot_msg)

        if updated:
            save_keys(keys)
    except Exception as e:
        print(f"Expiry Task Error: {e}")

# APScheduler দিয়ে প্রতি ১ মিনিটে এই টাস্ক রান করবে
scheduler.add_job(check_expired_keys, 'interval', minutes=1)


import json
import os

LOGS_FILE = "logs.json"  # এখানে logs.json ব্যবহার করা হয়েছে




# ==================== TELEGRAM BOT CONFIG ====================



def _send_tg_async(message):
    """ব্যাকগ্রাউন্ডে টেলিগ্রাম মেসেজ পাঠানোর অভ্যন্তরীণ ফাংশন"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_ADMIN_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram Notification Error: {e}")


def send_telegram_notification(key_name, uid, api_response, user_data):
    """API কল হওয়ার পর টেলিগ্রামে এডমিনকে লগ মেসেজ পাঠানোর ফাংশন"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_ADMIN_CHAT_ID:
        return

    player_name = api_response.get("PlayerNickname", "N/A")
    likes_given = api_response.get("LikesGivenByAPI", 0)

    message = (
        f"<tg-emoji emoji-id='6159087504529038102'>⚡</tg-emoji> <b>FF LIKE API — SUCCESS LOG</b> <tg-emoji emoji-id='6136565769770637814'>✔️</tg-emoji>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"<b>👤 TARGET PLAYER INFO</b>\n"
        f"<pre>"
        f"Name   : {player_name}\n"
        f"UID    : {uid}\n"
        f"Status : +{likes_given} Likes Added!"
        f"</pre>\n"
        f"<b>🔑 ACCOUNT STATUS</b>\n"
        f"<pre>"
        f"Key    : {key_name}\n"
        f"Total  : {user_data.get('used', 0)} / {user_data.get('total', 0)} Used\n"
        f"Daily  : {user_data.get('daily_used', 0)} / {user_data.get('daily_limit', 10)} Used\n"
        f"Remain : {user_data.get('remains', 0)} Credits Left"
        f"</pre>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"<tg-emoji emoji-id='6266898047016375762'>🤖</tg-emoji> <i>Powered by SIAM</i>"
    )

    threading.Thread(target=_send_tg_async, args=(message,), daemon=True).start()


# ==================== JSON HELPER FUNCTIONS ====================
def load_keys():
    with file_lock:
        if not os.path.exists(KEYS_FILE):
            with open(KEYS_FILE, "w", encoding="utf-8") as f:
                json.dump({}, f)
        with open(KEYS_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {}

def save_keys(data):
    with file_lock:
        with open(KEYS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

def load_logs():
    with file_lock:
        if not os.path.exists(LOGS_FILE):
            return {}
        try:
            with open(LOGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

def save_logs(data):
    with file_lock:
        with open(LOGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)



# ==========================================
# 🕒 অটোমেশন ও সিডিউলার (ক্লিন ও ফিক্সড ভার্সন)
# ==========================================

# ১. রাত ১২:০০ টায় - শুধুমাত্র Logs Clear করবে
def clear_daily_logs():
    try:
        save_logs({})
        print(f"[{datetime.now()}] Logs cleared successfully at Midnight!")
    except Exception as e:
        print(f"Error clearing logs: {e}")

# ২. রাত ১২:৫৯ মিনিটে - এডমিনকে সারাদিনের সামারি রিপোর্ট পাঠাবে
def send_daily_report_before_reset():
    global DAILY_LOGS
    uids_formatted = ", ".join(DAILY_LOGS["uids"]) if DAILY_LOGS["uids"] else "None"
    message = (
        f"📊 <b>DAILY SUMMARY REPORT (12:59 AM)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>আজকে মোট কতবার লাইক সার্ভিস ব্যবহৃত হয়েছে:</b> {DAILY_LOGS['count']}\n\n"
        f"<b>Uid list :</b>\n<code>{uids_formatted}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏳ <i>ঠিক ১ মিনিটে (রাত ১:০০ টায়) সকল লিমিট ও লগ রিসেট হবে।</i>"
    )
    _send_tg_async(message)

# ৩. রাত ১:০০ টায় - ডেইলি লিমিট এবং মেমোরি লগ রিসেট করবে
def reset_daily_limits():
    global DAILY_LOGS
    try:
        keys = load_keys()
        for key, data in keys.items():
            if "daily_used" in data:
                data["daily_used"] = 0
        save_keys(keys)
        
        # মেমোরি লগ রিসেট
        DAILY_LOGS = {
            "count": 0,
            "uids": []
        }
        print(f"[{datetime.now()}] Daily limits and logs reset successfully at 1:00 AM BD Time!")
    except Exception as e:
        print(f"Error resetting daily limits: {e}")

def send_keys_backup_to_telegram():
    if not os.path.exists(KEYS_FILE):
        return
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    try:
        with open(KEYS_FILE, 'rb') as f:
            files = {'document': (KEYS_FILE, f)}
            data = {
                'chat_id': TELEGRAM_ADMIN_CHAT_ID,
                'caption': "📁 **MIDNIGHT AUTOMATIC BACKUP: keys.json**"
            }
            requests.post(url, data=data, files=files, timeout=10)
        print(f"[{datetime.now()}] keys.json backup sent to Telegram!")
    except Exception as e:
        print(f"Failed to send backup: {e}")




# ==================== PREMIUM & PRODUCTION-READY LIKE ROUTE ====================
# ==================== PREMIUM & PRODUCTION-READY LIKE ROUTE ====================
# ==================== PREMIUM & PRODUCTION-READY LIKE ROUTE ====================
@app.route("/like", methods=["GET"])
def send_like():
    global DAILY_LOGS  # Scope safety নিশ্চিত করা হলো

    uid = request.args.get("uid")
    key = request.args.get("key")

    # কন্টাক্ট ইনফো
    CONTACT_WHATSAPP = "1000001"

    # ১. UID বা Key প্রদান না করা হলে ভ্যালিডেশন চেক
    if not uid or not key:
        return jsonify({
            "status": "error",
            "message": f"❌ UID এবং Key দেওয়া বাধ্যতামূলক! সহযোগিতার জন্য যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": "UID and Key Required",
        }), 400

    keys = load_keys()

    # ২. সিক্রেট Key বৈধ কিনা চেক
    if key not in keys:
        return jsonify({
            "status": "error",
            "message": f"❌ আপনার API Key টি সঠিক নয় বা খুঁজে পাওয়া যায়নি! নতুন Key কিনতে যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": "Invalid Secret Key",
        }), 403

    user_data = keys[key]

    # 🔴 BLACKLIST FAKE LOADING CHECK (মেইন API এবং লিমিট চেকের আগেই এটি আটকে দেবে) 🔴
    if user_data.get("blacklisted", False):
        # ৩০ সেকেন্ড ফেক লোড/ওয়েট করাবে যাতে ইউজার মনে করে সার্ভার স্লো
        time.sleep(30)
        
        # কোনো ক্রেডিট না কেটে এবং মেইন API কে কল না করে ফেক এরর ব্যাক করবে
        return jsonify({
            "status": "error",
            "message": f"⚠️ মেইন API সার্ভার থেকে ভুল/নন-JSON রেসপন্স এসেছে! যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": "Connection Timeout Error (Code: 504)",
            "Your limit": user_data.get("total", 0),
            "Use": user_data.get("used", 0),
            "Remains": user_data.get("remains", 0)
        }), 504

    # ৩. টোটাল রিচার্জড ক্রেডিট বা লিমিট অবশিষ্ট আছে কিনা চেক
    if user_data.get("remains", 0) <= 0:
        return jsonify({
            "status": "error",
            "message": f"❌ আপনার টোটাল ক্রেডিট/লিমিট শেষ হয়ে গেছে! ক্রেডিট রিচার্জ করতে যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": "Total Limit Finished",
        }), 403

    daily_limit = user_data.get("daily_limit", 10)
    daily_used = user_data.get("daily_used", 0)

    # ৪. আজকের ডেইলি লিমিট ওভার হয়েছে কিনা চেক
    if daily_used >= daily_limit:
        return jsonify({
            "status": "error",
            "message": f"❌ আপনার আজকের ডেইলি লিমিট শেষ ({daily_used}/{daily_limit})! রাত ১:০০ টার পর আবার চেষ্টা করুন অথবা লিমিট বাড়াতে যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": "Daily Limit Over",
        }), 403

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SecretClient/1.0"
        }

        # মেইন গেম API কল (Timeout সেফলি ৬০ সেকেন্ড করা হলো যেন ভোরের লোডে ড্রপ না করে)
        
        response = requests.get(
            f"{TARGET_API}?uid={uid}&region=bd&key=SIAM",
            headers=headers,
            timeout=60,
        )

        # JSON রেসপন্স ভ্যালিডেশন
        try:
            api_data = response.json()
        except Exception:
            return jsonify({
                "status": "error",
                "message": f"⚠️ মেইন API সার্ভার থেকে ভুল/নন-JSON রেসপন্স এসেছে! যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
                "GivenByAPI": "Invalid Response from Main API",
            }), 502

        # 🟢 LikesGivenByAPI সেফলি বের করা
        try:
            likes_given = int(api_data.get("LikesGivenByAPI", 0))
        except (ValueError, TypeError):
            likes_given = 0

        bd_time = datetime.now(pytz.timezone("Asia/Dhaka")).strftime("%d-%b-%Y %I:%M %p")

        # 🟢 ৮০ বা তার বেশি লাইক যুক্ত হলেই কেবল ক্রেডিট কাটা হবে (আপনার মূল লজিক)
        if likes_given >= 80:
            user_data["used"] = user_data.get("used", 0) + 1
            user_data["remains"] = max(0, user_data.get("remains", 0) - 1)
            user_data["daily_used"] = daily_used + 1

            save_keys(keys)

            DAILY_LOGS["count"] += 1
            if str(uid) not in DAILY_LOGS["uids"]:
                DAILY_LOGS["uids"].append(str(uid))

            credit_deducted = True
            status_text = "Success"
            msg_text = f"🎉 সফলভাবে {likes_given} টি লাইক পাঠানো হয়েছে! আপনার ১টি ক্রেডিট কাটা হয়েছে।"

        else:
            credit_deducted = False
            status_text = "Failed"
            msg_text = f"⚠️ আজকে এই UID-তে আর পর্যাপ্ত লাইক দেওয়া সম্ভব নয় ({likes_given}টি এসেছে)। তাই আপনার কোনো ক্রেডিট কাটা হয়নি!"

        # 📂 logs.json ফাইল আপডেট
        all_logs = load_logs()
        if key not in all_logs or not isinstance(all_logs[key], list):
            all_logs[key] = []

        all_logs[key].append({
            "uid": uid,
            "time": bd_time,
            "credit_deducted": credit_deducted,
            "likes_given": likes_given,
            "full_response": api_data
        })
        save_logs(all_logs)

        # 🎯 ইউজারকে ফেরত পাঠানো স্ট্রাকচার্ড রেসপন্স
        api_data["Your limit"] = user_data.get("total", 0)
        api_data["Use"] = user_data.get("used", 0)
        api_data["Remains"] = user_data.get("remains", 0)
        api_data["Daily Used"] = user_data.get("daily_used", 0)
        api_data["Daily Limit"] = daily_limit
        api_data["Last Use"] = bd_time
        api_data["Credit Deducted"] = credit_deducted

        # টেলিগ্রাম নোটিফিকেশন সেন্ড
        send_telegram_notification(key, uid, api_data, user_data)

        # 🟢 FIX: response_data সম্পূর্ণ দূর করে নিরাপদে api_data রিটার্ন করা হলো
        return jsonify(api_data), 200

    except requests.exceptions.Timeout:
        return jsonify({
            "status": "error",
            "message": "⚠️ মেইন API সার্ভার নির্ধারিত সময়ে রেসপন্স করেনি (Timeout)! কিছুক্ষণ পর আবার চেষ্টা করুন।",
            "GivenByAPI": "Main API Timeout",
        }), 504

    except Exception as e:
        print(f"[INTERNAL API ERROR LOG]: {str(e)}")
        return jsonify({
            "status": "error",
            "message": f"⚠️ প্রসেস করার সময় অনাকাঙ্ক্ষিত অভ্যন্তরীণ সমস্যা হয়েছে! যোগাযোগ করুন WhatsApp: {CONTACT_WHATSAPP}",
            "GivenByAPI": f"Internal Bug: {str(e)}",
        }), 500





# ==================== 2. CHECK API ====================
@app.route("/check", methods=["GET"])
def check_key():
    key = request.args.get("key")

    if not key:
        return jsonify({"status": "error", "message": "Key is required"}), 400

    keys = load_keys()

    if key not in keys:
        return jsonify({"status": "error", "message": "Invalid Key!"}), 404

    data = keys[key]

    last_use_time = "N/A"
    if isinstance(data.get("last_use"), dict):
        last_use_time = data["last_use"].get("time", "N/A")
    elif isinstance(data.get("last_use"), str):
        last_use_time = data["last_use"]

    return jsonify({
        "Name": key,
        "Total limit": data.get("total", 0),
        "Used": data.get("used", 0),
        "Remains": data.get("remains", 0),
        "Daily Limit": data.get("daily_limit", 10),
        "Daily Used": data.get("daily_used", 0),
        "Last Use": last_use_time,
    })



@app.route('/')
def home():
    return render_template('index.html')



# ২. সিকিউর রুট: সরাসরি logs.json ওপেন না করে সিকিউর এপিআই এর মাধ্যমে ফিল্টার্ড ডাটা পাঠানো
@app.route('/api/get-logs', methods=['POST'])
def get_logs():
    data = request.json or {}
    user_key = data.get('key')

    keys = load_keys()
    if not user_key or user_key not in keys:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    all_logs = load_logs()
    
    # উক্ত Key-এর অধীনে থাকা সমস্ত কলের তালিকা আনা
    user_logs_list = all_logs.get(user_key, [])
    
    if isinstance(user_logs_list, dict): 
        user_logs_list = [user_logs_list]

    total_calls = len(user_logs_list)
    # যেগুলোতে ক্রেডিট কাটা হয়নি (False) সেগুলো রিফান্ড হিসেবে গণনা করা
    total_refunds = sum(1 for log in user_logs_list if log.get('credit_deducted') is False)

    # সবশেষ ৫টি কল নেওয়া (Reverse order)
    last_5_logs = user_logs_list[-5:]
    last_5_logs.reverse()

    return jsonify({
        "status": "success",
        "total_calls": total_calls,
        "total_refunds": total_refunds,
        "logs": last_5_logs
    })


def _send_tg_document(chat_id, file_path, caption=""):
    """টেলিগ্রাম বটে ফাইল/ডকুমেন্ট পাঠানোর ফাংশন"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    try:
        with open(file_path, "rb") as file:
            files = {"document": file}
            data = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
            requests.post(url, data=data, files=files, timeout=15)
    except Exception as e:
        print(f"Telegram Document Send Error: {e}")




# ==================== USER LOGIN & INFO ROUTE ====================
@app.route('/user/info', methods=['POST'])
def get_user_info():
    data = request.json or {}
    key = data.get('key')
    
    keys = load_keys()
    
    if key in keys:
        user_data = keys[key]
        
        # মেয়াদ শেষ হয়েছে কিনা চেক
        is_expired = user_data.get("is_expired") or (
            user_data.get("expiry_time", 0) > 0 and int(time.time()) >= user_data.get("expiry_time")
        )

        if is_expired:
            user_data["daily_limit"] = 0
            user_data["remains"] = 0
            user_data["total"] = 0
            
            if not user_data.get("notice"):
                user_data["notice"] = (
                    "☠️ <b>SYSTEM ALERT</b> ☠️<br>"
                    "⚠️ আপনার ব্যবহারের নির্দিষ্ট মেয়াদ উত্তীর্ণ হয়েছে!"
                )

        return jsonify({
            "status": "success",
            "data": {
                "total": user_data.get("total", 0),
                "used": user_data.get("used", 0),
                "remains": user_data.get("remains", 0),
                "daily_limit": user_data.get("daily_limit", 0),
                "daily_used": user_data.get("daily_used", 0),
                "expiry_time": user_data.get("expiry_time", 0),
                "notice": user_data.get("notice", ""),
                "is_expired": is_expired
            }
        })

    return jsonify({"status": "error", "message": "Invalid Key"}), 400

# (অন্যান্য @admin_bp.route থাকলে সেগুলোও এখানেই থাকবে)





# ==========================================
# ⏰ সিডিউলার কনফিগারেশন (Safe Scheduler)
# ==========================================
bd_tz = pytz.timezone("Asia/Dhaka")
scheduler = BackgroundScheduler(timezone=bd_tz)

# রাত ১২:০০ টায় অটোমেটিক ফাইল ব্যাকআপ পাঠানো
scheduler.add_job(send_keys_backup_to_telegram, 'cron', hour=0, minute=0)

# রাত ১২:৫৯ মিনিটে দিনের সামারি রিপোর্ট পাঠানো
scheduler.add_job(send_daily_report_before_reset, 'cron', hour=0, minute=59)

# রাত ১:০০ টায় নিরাপদ ডেইলি লিমিট রিসেট (কোনো Key বা Limit কাটবে না)
scheduler.add_job(safe_reset_daily_limits, 'cron', hour=1, minute=0)

# সিডিউলার রানিং না থাকলে স্টার্ট করা
if not scheduler.running:
    scheduler.start()

# ==========================================
# 🛡️ SECURITY HEADERS & BLUEPRINT REGISTER
# ==========================================
@app.after_request
def apply_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    return response

# এডমিন ব্লুপ্রিন্ট রেজিস্টার
app.register_blueprint(admin_bp)

# ==================== MAIN RUNNER ====================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7100, debug=False)
