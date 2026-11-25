import os
import io
import csv
import json
import time
import random
import datetime
import requests
from PIL import Image, ImageDraw, ImageFont, features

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
FONT_BOLD = "Arabic-Bold.ttf"
FONT_EXTRA = "Arabic-ExtraBold.ttf"
PAGE_LOGO_FILE = "page_logo.png"


def ensure_arabic_fonts():
    """تحميل خطوط عربية عريضة وثابتة (Static Bold TTF)"""
    if not os.path.exists(FONT_BOLD):
        url_bold = "https://github.com/google/fonts/raw/main/ofl/ibmplexsansarabic/IBMPlexSansArabic-Bold.ttf"
        r = requests.get(url_bold, timeout=30)
        with open(FONT_BOLD, "wb") as f:
            f.write(r.content)
    if not os.path.exists(FONT_EXTRA):
        url_extra = "https://github.com/google/fonts/raw/main/ofl/tajawal/Tajawal-ExtraBold.ttf"
        r = requests.get(url_extra, timeout=30)
        with open(FONT_EXTRA, "wb") as f:
            f.write(r.content)


def hex_to_rgb(hex_color, default=(251, 119, 1)):
    try:
        hex_color = hex_color.strip().lstrip("#")
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def darken_color(rgb, factor=0.78):
    return tuple(max(0, int(c * factor)) for c in rgb)


def lighten_color(rgb, factor=0.88):
    return tuple(min(255, int(c + (255 - c) * factor)) for c in rgb)


def get_riyadh_now():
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


def load_logo_clean(image_source, size=(145, 145), is_url=False):
    """تحميل الشعار مع الحفاظ على ألوانه الأصلية وجودته"""
    try:
        if is_url:
            if not image_source:
                return None
            resp = requests.get(image_source, timeout=15)
            img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        else:
            if not os.path.exists(image_source):
                print(f"Warning: {image_source} not found in repo!")
                return None
            img = Image.open(image_source).convert("RGBA")

        img.thumbnail(size, Image.Resampling.LANCZOS)
        return img
    except Exception as e:
        print("Logo load warning:", e)
        return None


def draw_decorative_elements(draw, W, H, p_color, style_idx):
    """رسم عناصر هندسية جمالية في الخلفية"""
    dark_bg = darken_color(p_color, 0.85)
    light_accent = (255, 255, 255, 45)

    # دوائر كبيرة ناعمة في الخلفية لإعطاء عمق بصري
    draw.ellipse([-140, -140, 420, 420], fill=dark_bg + (110,))
    draw.ellipse([W - 420, H - 420, W + 140, H + 140], fill=dark_bg + (110,))

    # نقاط زخرفية شبكية (مثل التصميم المرجعي)
    for row_i in range(6):
        for col_i in range(3):
            dx = 65 + col_i * 18
            dy = 340 + row_i * 18
            draw.ellipse([dx, dy, dx + 6, dy + 6], fill=(255, 255, 255, 110))
            dx2 = W - 110 + col_i * 18
            dy2 = 720 + row_i * 18
            draw.ellipse([dx2, dy2, dx2 + 6, dy2 + 6], fill=(255, 255, 255, 110))

    if style_idx == 1:
        draw.ellipse([W - 260, 60, W - 40, 280], outline=light_accent, width=10)
    elif style_idx == 2:
        draw.rounded_rectangle([55, 55, W - 55, H - 55], radius=60, outline=light_accent, width=6)


def design_coupon_card(row):
    """محرك التصميم الاحترافي بـ 3 أنماط متناوبة وخطوط عربية عريضة"""
    ensure_arabic_fonts()
    now = get_riyadh_now()
    day_of_year = now.timetuple().tm_yday
    week_num = now.isocalendar()[1]

    template_mode = day_of_year % 3  # 0: بطاقة عصرية بظل | 1: تذكرة خصم | 2: إطار مزدوج
    p_color = hex_to_rgb(row.get("primary_color", "#FB7701"))
    # إذا كان اللون فاتحاً جداً مثل الأصفر (نون)، نستخدم لوناً داكناً للنصوص والزر
    luminance = (0.299 * p_color[0] + 0.587 * p_color[1] + 0.114 * p_color[2])
    accent_color = (25, 25, 25) if luminance > 200 else p_color

    W, H = 1080, 1080
    img = Image.new("RGBA", (W, H), p_color + (255,))
    draw = ImageDraw.Draw(img, "RGBA")

    draw_decorative_elements(draw, W, H, p_color, week_num % 3)

    # الخطوط العريضة
    f_brand = ImageFont.truetype(FONT_BOLD, 62)
    f_discount = ImageFont.truetype(FONT_EXTRA, 118)
    f_tag = ImageFont.truetype(FONT_BOLD, 34)
    f_code = ImageFont.truetype(FONT_EXTRA, 86)
    f_badge_small = ImageFont.truetype(FONT_BOLD, 30)

    # --- رسم البطاقة البيضاء المركزية مع ظل ناعم ---
    card_box = [115, 225, W - 115, H - 115]
    shadow_box = [125, 240, W - 105, H - 100]
    draw.rounded_rectangle(shadow_box, radius=55, fill=(0, 0, 0, 45))
    draw.rounded_rectangle(card_box, radius=55, fill=(255, 255, 255, 255))

    if template_mode == 1:
        # نمط التذكرة: خط قص متقطع + تجويف جانبي
        for x in range(160, W - 160, 34):
            draw.line([(x, 690), (x + 18, 690)], fill=(200, 205, 215), width=5)
        draw.ellipse([80, 655, 150, 725], fill=p_color + (255,))
        draw.ellipse([W - 150, 655, W - 80, 725], fill=p_color + (255,))
    elif template_mode == 2:
        # نمط الإطار الداخلي الأنيق
        draw.rounded_rectangle([140, 250, W - 140, H - 140], radius=42, outline=lighten_color(accent_color, 0.7), width=4)

    # --- الشعارات العلوية (فوق زاوية البطاقة بشكل بارز) ---
    # 1. شعار حسابك (كوبونات الهبه) في اليمين داخل شارة أنيقة
    page_logo = load_logo_clean(PAGE_LOGO_FILE, size=(135, 135), is_url=False)
    if page_logo:
        badge_r = [W - 295, 65, W - 95, 255]
        draw.rounded_rectangle(badge_r, radius=38, fill=(255, 255, 255, 255), outline=accent_color, width=5)
        lx = badge_r[0] + (200 - page_logo.width) // 2
        ly = badge_r[1] + (190 - page_logo.height) // 2
        img.paste(page_logo, (lx, ly), page_logo)

    # 2. شعار البراند في اليسار (أو شارة "كود حصري" إذا لم يُضف شعار البراند)
    brand_logo = load_logo_clean(row.get("brand_logo_url", "").strip(), size=(145, 145), is_url=True)
    badge_l = [115, 120, 315, 315]
    draw.rounded_rectangle(badge_l, radius=42, fill=(255, 255, 255, 255))
    draw.rounded_rectangle([130, 135, 300, 300], radius=34, fill=accent_color)

    if brand_logo:
        bx = 130 + (170 - brand_logo.width) // 2
        by = 135 + (165 - brand_logo.height) // 2
        img.paste(brand_logo, (bx, by), brand_logo)
    else:
        # كتابة الحرف الأول أو كلمة "خصم" داخل المربع الملون حتى لا يبدو فارغاً
        short_en = row["brand_name"].split("|")[0].strip().split()[0][:6].upper()
        f_mono = ImageFont.truetype(FONT_EXTRA, 38)
        draw.text((215, 217), short_en, fill=(255, 255, 255), font=f_mono, anchor="mm")

    # --- النصوص الأساسية (تُكتب مباشرة دون عكس لأن Pillow يدعم العربية) ---
    # اسم البراند
    draw.text((W / 2, 395), row["brand_name"].strip(), fill=(25, 30, 40), font=f_brand, anchor="mm")

    # نسبة الخصم الكبيرة
    draw.text((W / 2, 535), row["badge_text"].strip(), fill=accent_color, font=f_discount, anchor="mm")

    # الشارة التسويقية المتغيرة
    dynamic_tags = [
        "كود فعّال ومجرّب 100%",
        "حصري للسعودية والإمارات",
        "انسخ الكود ووفّر على طلبك",
        "الأكثر استخداماً اليوم"
    ]
    promo_tag = dynamic_tags[(day_of_year + len(row["code"])) % len(dynamic_tags)]
    draw.text((W / 2, 645), promo_tag, fill=(100, 110, 125), font=f_tag, anchor="mm")

    # --- زر كود الخصم الدائري العريض (Pill Button) ---
    pill_box = [205, 735, W - 205, 895]
    draw.rounded_rectangle(pill_box, radius=80, fill=accent_color)
    draw.text((W / 2, 815), row["code"].strip().upper(), fill=(255, 255, 255), font=f_code, anchor="mm")

    output_path = "final_coupon.png"
    img.convert("RGB").save(output_path, quality=95)
    return output_path


def upload_to_imgbb(image_path):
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
    - الكود: {row
