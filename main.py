import os
import sys
import re
import html
import requests
import telegram.error
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from flask import Flask
from threading import Thread

sys.stdout.reconfigure(encoding='utf-8')

# --- سیستم بیدار نگه‌دارنده (Keep-Alive) ---
web_app = Flask(__name__)

@web_app.route('/')
def home():
    return "موتور توزیع محتوای شبکه‌های اجتماعی با موفقیت در سرور ابری در حال کار است! 🚀"

def run_web():
    web_app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run_web)
    t.start()

# --- تنظیمات تلگرام مبدا ---
TELEGRAM_BOT_TOKEN = '8952481173:AAE0-LEJNmlYDVtLDTmcqisDRGI6sHfogSU'
ADMIN_CHAT_ID = '5983579375' 

DESTINATIONS = [
    {
        "name": "بله",
        "api_url": "https://tapi.bale.ai/bot",
        "token": "164963320:QdKooT5CAegkuHuGCiy0qbKI2HpwYt9CQ4k",
        "channel_id": "@postparstehran"
    },
    {
        "name": "ایتا",
        "api_url": "https://eitaayar.ir/api/",
        "token": "bot478448:1af88ed0-0b77-4fcf-a663-545467b0e679",
        "channel_id": "11176230" # حتماً بدون @ (یا شناسه عددی که پنل ایتایار می‌دهد)
    }
]

if not os.path.exists('downloads'):
    os.makedirs('downloads')

# --- فیلتر هوشمند بله ---
def prepare_bale_text(html_text):
    if not html_text:
        return ""
    
    text = html_text.replace('<br/>', '\n').replace('<br>', '\n')
    text = text.replace('*', '•')
    text = re.sub(r'<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', r'[\2](\1)', text)
    
    def fix_bold(m):
        content = m.group(2).replace('\n', ' ').strip()
        if not content: return ""
        return f" *{content}* "
        
    text = re.sub(r'<(b|strong)>([\s\S]*?)</\1>', fix_bold, text)
    
    def fix_italic(m):
        content = m.group(2).replace('\n', ' ').strip()
        if not content: return ""
        return f" _{content}_ "
        
    text = re.sub(r'<(i|em)>([\s\S]*?)</\1>', fix_italic, text)
    
    text = re.sub(r'<[^>]+>', '', text)
    text = html.unescape(text)
    
    return text.strip()

# --- فیلتر هوشمند ایتا ---
def prepare_eitaa_text(html_text):
    if not html_text:
        return ""
    
    text = html_text.replace('<br/>', '\n').replace('<br>', '\n')
    text = re.sub(r'</?(?!a\b|b\b|i\b|strong\b|em\b)[a-zA-Z0-9]+[^>]*>', '', text)
    text = text.replace('<strong>', '<b>').replace('</strong>', '</b>')
    text = text.replace('<em>', '<i>').replace('</em>', '</i>')
    
    def clean_link(m):
        inner = re.sub(r'</?(b|i)>', '', m.group(2))
        return f"<a{m.group(1)}>{inner}</a>"
    text = re.sub(r'<a([^>]+)>([\s\S]*?)</a>', clean_link, text)
    
    def clean_bold(m):
        inner = m.group(1)
        if '<a' in inner:
            return inner 
        return f"<b>{inner}</b>"
    text = re.sub(r'<b>([\s\S]*?)</b>', clean_bold, text)
    text = re.sub(r'<b>\s*</b>', '', text)
    text = re.sub(r'<i>\s*</i>', '', text)
    
    return text.strip()

def send_to_destination(file_path, raw_text, media_type, dest_info):
    base_url = f"{dest_info['api_url']}{dest_info['token']}/"
    channel_id = dest_info['channel_id']
    
    try:
        if dest_info['name'] == 'ایتا':
            final_text = prepare_eitaa_text(raw_text)
            parse_mode = 'html'
            
            if media_type == 'text':
                url = base_url + "sendMessage"
                payload = {'chat_id': channel_id, 'text': final_text, 'parse_mode': parse_mode}
                response = requests.post(url, data=payload, timeout=20) 
            else:
                url = base_url + "sendFile"
                payload = {'chat_id': channel_id, 'caption': final_text, 'parse_mode': parse_mode}
                with open(file_path, 'rb') as f:
                    response = requests.post(url, data=payload, files={'file': f}, timeout=150)
                    
        else: # برای بله
            final_text = prepare_bale_text(raw_text)
            parse_mode = 'Markdown'
            
            if media_type == 'text':
                url = base_url + "sendMessage"
                payload = {'chat_id': channel_id, 'text': final_text, 'parse_mode': parse_mode}
                response = requests.post(url, json=payload, timeout=20) 
            elif media_type == 'photo':
                url = base_url + "sendPhoto"
                payload = {'chat_id': channel_id, 'caption': final_text, 'parse_mode': parse_mode}
                with open(file_path, 'rb') as f:
                    response = requests.post(url, data=payload, files={'photo': f}, timeout=60) 
            elif media_type == 'video':
                url = base_url + "sendVideo"
                payload = {'chat_id': channel_id, 'caption': final_text, 'parse_mode': parse_mode}
                with open(file_path, 'rb') as f:
                    response = requests.post(url, data=payload, files={'video': f}, timeout=150) 
        
        if response.status_code == 200:
            try:
                data = response.json()
                if data.get('ok') == True:
                    return True, "موفقیت‌آمیز"
                else:
                    return False, f"رد شد: {data.get('description', str(data))}"
            except:
                return True, "موفقیت‌آمیز"
        else:
            return False, f"خطای سرور {response.status_code}: {response.text}"
            
    except Exception as e:
        return False, f"خطای ارتباط: {e}"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('هسته توزیع نسخه ابری (Cloud) فعال شد. 🚀')

async def catch_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.channel_post:
        post = update.channel_post
        content_text = post.text_html if post.text else (post.caption_html if post.caption else "")
        file_path = None
        media_type = 'text'
        
        try:
            if post.photo:
                best_photo = post.photo[-1]
                file = await context.bot.get_file(best_photo.file_id, read_timeout=60)
                file_path = f"downloads/{best_photo.file_id}.jpg"
                await file.download_to_drive(file_path)
                media_type = 'photo'
                
            elif post.video:
                file_size_mb = post.video.file_size / (1024 * 1024) if post.video.file_size else 0
                if file_size_mb > 20:
                    await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=f"⚠️ ویدیو به دلیل حجم بالا ({file_size_mb:.1f} MB) دانلود نشد.")
                    return
                
                await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text="⏳ در حال دانلود ویدیو از تلگرام...")
                file = await context.bot.get_file(post.video.file_id, read_timeout=100, connect_timeout=100)
                file_path = f"downloads/{post.video.file_id}.mp4"
                await file.download_to_drive(file_path)
                media_type = 'video'

            report_lines = [f"✅ گزارش انتشار محتوای جدید ({media_type}):\n"]
            
            for dest in DESTINATIONS:
                success, message = send_to_destination(file_path, content_text, media_type, dest)
                if success:
                    report_lines.append(f"🟢 {dest['name']}: {message}")
                else:
                    report_lines.append(f"🔴 {dest['name']}: {message}")
            
            final_report = "\n".join(report_lines)
            await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=final_report)

        except Exception as e:
            await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=f"❌ خطای سیستم: {e}")
            
        finally:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)

def main():
    # روشن کردن سرور وب در پس‌زمینه (برای جلوگیری از خاموش شدن ربات در سرویس‌های ابری)
    keep_alive() 
    
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.ChatType.CHANNEL, catch_channel_post))
    
    print("Bot is ready and listening... 🚀") 
    app.run_polling()

if __name__ == '__main__':
    main()