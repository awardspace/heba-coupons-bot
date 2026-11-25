import os
import io
import csv
import json
import time
import random
import datetime
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
import arabic_reshaper
from bidi.algorithm import get_display

# --- إعدادات المفاتيح من GitHub Secrets ---
SHEET_CSV_URL = os.getenv("SHEET_CSV_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
IMGBB_API_KEY = os.getenv("IMGBB_API_KEY")

TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
TG_CHANNEL_ID = os.getenv("TG_CHANNEL_ID")

FB_PAGE_ID = os.getenv("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.getenv("FB_ACCESS_TOKEN")

IG_USER_ID = os.getenv("IG_USER_ID")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")

LOG_FILE = "posted_log.json"
FONT_FILE = "Cairo-Bold.ttf"
PAGE_LOGO_FILE = "page_logo.png"


def ensure_arabic_font():
    """تحميل خط Cairo-Bold تلقائياً إذا لم يكن موجوداً في المستودع"""
    if not os.path.exists(FONT_FILE):
        font_url = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
        r = requests.get(font_url, timeout=30)
        with open(FONT_FILE, "wb") as f:
            f.write(r.content)


def ar(text):
    """تهيئة النصوص العربية للرسم الصحيح داخل الصور"""
    reshaped = arabic_reshaper.reshape(str(text))
    return get_display(reshaped)


def hex_to_rgb(hex_color, default=(30, 41, 59)):
    try:
        hex_color = hex_color.strip().lstrip("#")
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def get_riyadh_now():
    """التوقيت المحلي للسعودية (UTC+3)"""
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)


def load_log():
    today_str = get_riyadh_now().strftime("%Y-%m-%d")
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") == today_str:
            return data
    return {"date": today_str, "posted_brands": []}


def save_log(log_data):
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)


def get_next_eligible_brand(posted_brands):
    """جلب البيانات من Google Sheets وفلترة براندات السعودية والإمارات فقط"""
    res = requests.get(SHEET_CSV_URL, timeout=30)
    res.encoding = "utf-8"
    reader = csv.DictReader(io.StringIO(res.text))

    allowed_keywords = ["السعودية", "الإمارات", "الامارات", "الخليج", "الشرق الأوسط"]

    for row in reader:
        brand = row.get("brand_name", "").strip()
        active = row.get("active", "").strip().upper()
        countries = row.get("countries", "").strip()

        if not brand or active != "ON":
            continue
        if not any(k in countries for k in allowed_keywords):
            continue
        if brand not in posted_brands:
            return row
    return None


def prepare_logo(image_source, size=(150, 150), is_url=False):
    """تحميل الشعار وتفريغ الخلفية البيضاء النقية ليظهر بنظافة فوق البطاقة"""
    try:
        if is_url:
            if not image_source:
                return None
            resp = requests.get(image_source, timeout=15)
            img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        else:
            if not os.path.exists(image_source):
                return None
            img = Image.open(image_source).convert("RGBA")

        # تحويل الخلفية البيضاء القريبة إلى شفافة
        datas = img.getdata()
        new_data = []
        for item in datas:
            if item[0] > 240 and item[1] > 240 and item[2] > 240:
                new_data.append((255, 255, 255, 0))
            else:
                new_data.append(item)
        img.putdata(new_data)
        img.thumbnail(size, Image.Resampling.LANCZOS)
        return img
    except Exception as e:
        print("Logo load warning:", e)
        return None


def draw_background_pattern(draw, width, height, color, pattern_type):
    """رسم نقوش هندسية خفيفة متغيرة لمنع تكرار الشكل الأسبوعي"""
    faint = (color[0], color[1], color[2], 35)
    font_bg = ImageFont.truetype(FONT_FILE, 70)
    if pattern_type == 0:
        positions = [(120, 140), (920, 180), (150, 880), (900, 860), (540, 120)]
        for x, y in positions:
            draw.text((x, y), "%", fill=faint, font=font_bg, anchor="mm")
    elif pattern_type == 1:
        draw.ellipse([-100, -100, 300, 300], outline=faint, width=8)
        draw.ellipse([780, 780, 1180, 1180], outline=faint, width=8)
    else:
        for i in range(-height, width, 120):
            draw.line([(i, 0), (i + height, height)], fill=faint, width=4)


def design_coupon_card(row):
    """محرك التصميم التلقائي بـ 3 أنماط متناوبة وتجديد أسبوعي للألوان والشارات"""
    ensure_arabic_font()
    now = get_riyadh_now()
    day_of_year = now.timetuple().tm_yday
    week_num = now.isocalendar()[1]

    # 1. التناوب التلقائي بين الأنماط الثلاثة يومياً
    template_mode = day_of_year % 3

    # 2. قلب الألوان تلقائياً في الأسابيع الزوجية لكسر التكرار
    p_color = hex_to_rgb(row.get("primary_color", "#1E293B"))
    s_color = hex_to_rgb(row.get("secondary_color", "#F8FAFC"))
    if week_num % 2 == 0:
        bg_color, card_color = s_color, (255, 255, 255)
        accent_color = p_color
        text_main = (20, 25, 35)
    else:
        bg_color, card_color = p_color, (255, 255, 255)
        accent_color = p_color
        text_main = (20, 25, 35)

    W, H = 1080, 1080
    img = Image.new("RGBA", (W, H), bg_color + (255,))
    draw = ImageDraw.Draw(img, "RGBA")

    draw_background_pattern(draw, W, H, (255, 255, 255) if week_num % 2 != 0 else p_color, week_num % 3)

    # تحميل الخطوط
    f_brand = ImageFont.truetype(FONT_FILE, 58)
    f_discount = ImageFont.truetype(FONT_FILE, 95)
    f_tag = ImageFont.truetype(FONT_FILE, 34)
    f_code = ImageFont.truetype(FONT_FILE, 82)

    # الشارة الدعائية المتغيرة
    dynamic_tags = [
        "كود فعّال ومجرّب 100%",
        "عرض حصري للسعودية والإمارات",
        "وفر أكثر على طلبك اليوم",
        "الأكثر استخداماً هذا الأسبوع"
    ]
    promo_tag = dynamic_tags[(day_of_year + len(row["code"])) % len(dynamic_tags)]

    # --- رسم القالب المختار ---
    if template_mode == 0:
        draw.rounded_rectangle([90, 110, W - 90, H - 110], radius=45, fill=card_color, outline=accent_color, width=6)
        for x in range(130, W - 130, 35):
            draw.line([(x, 670), (x + 18, 670)], fill=(180, 185, 195), width=5)
        draw.ellipse([50, 630, 130, 710], fill=bg_color)
        draw.ellipse([W - 130, 630, W - 50, 710], fill=bg_color)

    elif template_mode == 1:
        draw.rounded_rectangle([100, 130, W - 100, H - 130], radius=55, fill=card_color)
        draw.rounded_rectangle([100, 130, W - 100, 155], radius=10, fill=accent_color)

    else:
        draw.rectangle([0, 0, W, 420], fill=accent_color)
        draw.rounded_rectangle([95, 120, W - 95, H - 100], radius=40, fill=card_color, outline=(230, 232, 236), width=4)

    # --- إضافة الشعارين في الأعلى ---
    page_logo = prepare_logo(PAGE_LOGO_FILE, size=(155, 155), is_url=False)
    if page_logo:
        img.paste(page_logo, (W - 275, 155), page_logo)

    brand_logo = prepare_logo(row.get("brand_logo_url", "").strip(), size=(155, 155), is_url=True)
    if brand_logo:
        img.paste(brand_logo, (125, 155), brand_logo)

    # --- النصوص الأساسية ---
    draw.text((W / 2, 370), ar(row["brand_name"]), fill=text_main, font=f_brand, anchor="mm")
    draw.text((W / 2, 505), ar(row["badge_text"]), fill=accent_color, font=f_discount, anchor="mm")
    draw.text((W / 2, 615), ar(promo_tag), fill=(110, 118, 130), font=f_tag, anchor="mm")

    # صندوق كود الخصم في الأسفل
    code_box = [230, 725, W - 230, 885]
    draw.rounded_rectangle(code_box, radius=30, fill=accent_color)
    draw.text((W / 2, 805), row["code"].strip().upper(), fill=(255, 255, 255), font=f_code, anchor="mm")

    output_path = "final_coupon.png"
    img.convert("RGB").save(output_path, quality=95)
    return output_path


def upload_to_imgbb(image_path):
    """رفع الصورة مجاناً للحصول على رابط HTTPS مباشر لإنستغرام وفيسبوك"""
    with open(image_path, "rb") as f:
        res = requests.post(
            "https://api.imgbb.com/1/upload",
            data={"key": IMGBB_API_KEY},
            files={"image": f},
            timeout=30
        )
    res.raise_for_status()
    return res.json()["data"]["url"]


def generate_marketing_copy(row):
    """توليد منشور تسويقي خليجي متجدد مع اكتشاف تلقائي للنموذج المتاح"""
    angles = [
        "التركيز على التوفير الذكي قبل إتمام الدفع",
        "تنبيه سريع للمتسوقين في السعودية والإمارات بتفعيل الكود",
        "أسلوب ودود ينصح المتابعين بعدم دفع السعر الكامل",
        "التركيز على المقاضي والهدايا والتسوق الذكي"
    ]
    chosen_angle = random.choice(angles)

    prompt = f"""
    اكتب منشوراً تسويقياً قصيراً وجذاباً باللهجة السعودية والإماراتية لكوبون خصم:
    - المتجر: {row['brand_name']}
    - الكود: {row['code']}
    - تفاصيل الخصم: {row['details']}
    - الزاوية التسويقية المطلوبة اليوم: {chosen_angle}

    شروط صارمة:
    1. اذكر الأسعار والعملات بالريال السعودي والدرهم الإماراتي فقط (تجاهل أي عملات أخرى مثل الدينار أو الجنيه).
    2. لا تضع أي روابط نهائياً.
    3. اطلب من المتابع نسخ الكود ولصقه في خانة الكوبون داخل التطبيق أو الموقع.
    4. اجعل النص مرتباً بنقاط واضحة ومباشرة دون مقدمات.
    5. اختم بـ 4 هاشتاغات نشطة في السعودية والإمارات (#كود_خصم #عروض_السعودية #عروض_الامارات).
    """

    candidate_models = [
        "gemini-2.0-flash",
        "gemini-flash-latest",
        "gemini-1.5-flash",
        "gemini-1.5-flash-latest"
    ]

    for model in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        try:
            res = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
            if res.status_code == 200:
                print(f"Generated copy using model: {model}")
                return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"Model {model} returned {res.status_code}, trying next...")
        except Exception as e:
            print(f"Model {model} error: {e}")

    # نص تسويقي احتياطي في حال تعذر الاتصال بـ API
    return (
        f"🔥 وفر على طلبك الآن من {row['brand_name']}!\n\n"
        f"• العرض: {row['details']}\n"
        f"• انسخ كود الخصم: {row['code']}\n"
        f"• الصق الكود في خانة الكوبون قبل إتمام الدفع داخل التطبيق أو الموقع واستمتع بالخصم فوراً.\n\n"
        f"#كود_خصم #كوبونات_الهبه #عروض_السعودية #عروض_الامارات"
    )


def publish_all(image_url, caption, code):
    # 1. تليجرام (يعمل تلقائياً عند إضافة مفاتيح تليجرام)
    if TG_BOT_TOKEN and TG_CHANNEL_ID:
        tg_caption = f"{caption}\n\n✂️ <b>اضغط على الكود للنسخ الفوري:</b>\n<code>{code}</code>"
        r_tg = requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendPhoto",
            data={"chat_id": TG_CHANNEL_ID, "photo": image_url, "caption": tg_caption, "parse_mode": "HTML"},
            timeout=30
        )
        print("Telegram:", r_tg.status_code, r_tg.text)
    else:
        print("Telegram skipped (tokens not set yet).")

    # 2. فيسبوك (مقيد جغرافياً للسعودية والإمارات فقط)
    fb_msg = f"🏷️ كود الخصم: {code}\n\n{caption}"
    targeting = json.dumps({"geo_locations": {"countries": ["SA", "AE"]}})
    r_fb = requests.post(
        f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/photos",
        data={"url": image_url, "message": fb_msg, "feed_targeting": targeting, "access_token": FB_ACCESS_TOKEN},
        timeout=30
    )
    print("Facebook:", r_fb.status_code, r_fb.text)

    # 3. إنستغرام (نشر على خطوتين)
    ig_caption = f"✂️ كود الخصم الفعّال: {code}\n\n{caption}"
    c_res = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
        data={"image_url": image_url, "caption": ig_caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30
    ).json()

    if "id" in c_res:
        time.sleep(6)
        p_res = requests.post(
            f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish",
            data={"creation_id": c_res["id"], "access_token": IG_ACCESS_TOKEN},
            timeout=30
        )
        print("Instagram:", p_res.status_code, p_res.text)
    else:
        print("Instagram Create Error:", c_res)


if __name__ == "__main__":
    log_data = load_log()
    brand_row = get_next_eligible_brand(log_data["posted_brands"])

    if not brand_row:
        print("تم نشر جميع براندات السعودية والإمارات لهذا اليوم بنجاح!")
    else:
        print(f"جاري تجهيز ونشر: {brand_row['brand_name']}")
        card_path = design_coupon_card(brand_row)
        hosted_url = upload_to_imgbb(card_path)
        post_text = generate_marketing_copy(brand_row)
        publish_all(hosted_url, post_text, brand_row["code"])

        log_data["posted_brands"].append(brand_row["brand_name"])
        save_log(log_data)
