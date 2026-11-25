import os
import io
import csv
import json
import time
import random
import datetime
import requests
from PIL import Image, ImageDraw, ImageFont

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
    if not os.path.exists(FONT_BOLD):
        u1 = (
            "https://github.com/google/fonts/raw/main/ofl/"
            "ibmplexsansarabic/IBMPlexSansArabic-Bold.ttf"
        )
        r = requests.get(u1, timeout=30)
        with open(FONT_BOLD, "wb") as f:
            f.write(r.content)
    if not os.path.exists(FONT_EXTRA):
        u2 = (
            "https://github.com/google/fonts/raw/main/ofl/"
            "tajawal/Tajawal-ExtraBold.ttf"
        )
        r = requests.get(u2, timeout=30)
        with open(FONT_EXTRA, "wb") as f:
            f.write(r.content)


def hex_to_rgb(hex_color, default=(251, 119, 1)):
    try:
        hc = hex_color.strip().lstrip("#")
        return tuple(int(hc[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def darken_color(rgb, factor=0.78):
    return tuple(max(0, int(c * factor)) for c in rgb)


def lighten_color(rgb, factor=0.88):
    return tuple(min(255, int(c + (255 - c) * factor)) for c in rgb)


def get_riyadh_now():
    utc_now = datetime.datetime.now(datetime.timezone.utc)
    return utc_now + datetime.timedelta(hours=3)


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

    allowed = ["السعودية", "الإمارات", "الامارات", "الخليج", "الشرق الأوسط"]

    for row in reader:
        brand = row.get("brand_name", "").strip()
        active = row.get("active", "").strip().upper()
        countries = row.get("countries", "").strip()

        if not brand or active != "ON":
            continue
        if not any(k in countries for k in allowed):
            continue
        if brand not in posted_brands:
            return row
    return None


def load_logo_clean(image_source, size=(145, 145), is_url=False):
    try:
        if is_url:
            if not image_source:
                return None
            resp = requests.get(image_source, timeout=15)
            img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        else:
            if not os.path.exists(image_source):
                print("Logo file missing:", image_source)
                return None
            img = Image.open(image_source).convert("RGBA")

        img.thumbnail(size, Image.Resampling.LANCZOS)
        return img
    except Exception as e:
        print("Logo warning:", str(e))
        return None


def draw_decorative_elements(draw, W, H, p_color, style_idx):
    dark_bg = darken_color(p_color, 0.85)
    light_accent = (255, 255, 255, 45)

    draw.ellipse([-140, -140, 420, 420], fill=dark_bg + (110,))
    draw.ellipse([W - 420, H - 420, W + 140, H + 140], fill=dark_bg + (110,))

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
        box = [55, 55, W - 55, H - 55]
        draw.rounded_rectangle(box, radius=60, outline=light_accent, width=6)


def design_coupon_card(row):
    ensure_arabic_fonts()
    now = get_riyadh_now()
    day_of_year = now.timetuple().tm_yday
    week_num = now.isocalendar()[1]

    template_mode = day_of_year % 3
    p_color = hex_to_rgb(row.get("primary_color", "#FB7701"))
    lum = 0.299 * p_color[0] + 0.587 * p_color[1] + 0.114 * p_color[2]
    accent = (25, 25, 25) if lum > 200 else p_color

    W, H = 1080, 1080
    img = Image.new("RGBA", (W, H), p_color + (255,))
    draw = ImageDraw.Draw(img, "RGBA")

    draw_decorative_elements(draw, W, H, p_color, week_num % 3)

    f_brand = ImageFont.truetype(FONT_BOLD, 62)
    f_discount = ImageFont.truetype(FONT_EXTRA, 118)
    f_tag = ImageFont.truetype(FONT_BOLD, 34)
    f_code = ImageFont.truetype(FONT_EXTRA, 86)

    card_box = [115, 225, W - 115, H - 115]
    shadow_box = [125, 240, W - 105, H - 100]
    draw.rounded_rectangle(shadow_box, radius=55, fill=(0, 0, 0, 45))
    draw.rounded_rectangle(card_box, radius=55, fill=(255, 255, 255, 255))

    if template_mode == 1:
        for x in range(160, W - 160, 34):
            draw.line([(x, 690), (x + 18, 690)], fill=(200, 205, 215), width=5)
        draw.ellipse([80, 655, 150, 725], fill=p_color + (255,))
        draw.ellipse([W - 150, 655, W - 80, 725], fill=p_color + (255,))
    elif template_mode == 2:
        inner = [140, 250, W - 140, H - 140]
        c_light = lighten_color(accent, 0.7)
        draw.rounded_rectangle(inner, radius=42, outline=c_light, width=4)

    page_logo = load_logo_clean(PAGE_LOGO_FILE, size=(135, 135), is_url=False)
    if page_logo:
        badge_r = [W - 295, 65, W - 95, 255]
        draw.rounded_rectangle(
            badge_r, radius=38, fill=(255, 255, 255, 255), outline=accent, width=5
        )
        lx = badge_r[0] + (200 - page_logo.width) // 2
        ly = badge_r[1] + (190 - page_logo.height) // 2
        img.paste(page_logo, (lx, ly), page_logo)

    logo_url = row.get("brand_logo_url", "").strip()
    brand_logo = load_logo_clean(logo_url, size=(145, 145), is_url=True)
    badge_l = [115, 120, 315, 315]
    draw.rounded_rectangle(badge_l, radius=42, fill=(255, 255, 255, 255))
    draw.rounded_rectangle([130, 135, 300, 300], radius=34, fill=accent)

    if brand_logo:
        bx = 130 + (170 - brand_logo.width) // 2
        by = 135 + (165 - brand_logo.height) // 2
        img.paste(brand_logo, (bx, by), brand_logo)
    else:
        short_en = row["brand_name"].split("|")[0].strip().split()[0][:6].upper()
        f_mono = ImageFont.truetype(FONT_EXTRA, 38)
        draw.text((215, 217), short_en, fill=(255, 255, 255), font=f_mono, anchor="mm")

    draw.text((W / 2, 395), row["brand_name"].strip(), fill=(25, 30, 40), font=f_brand, anchor="mm")
    draw.text((W / 2, 535), row["badge_text"].strip(), fill=accent, font=f_discount, anchor="mm")

    tags = [
        "كود فعّال ومجرّب 100%",
        "حصري للسعودية والإمارات",
        "انسخ الكود ووفّر على طلبك",
        "الأكثر استخداماً اليوم"
    ]
    promo_tag = tags[(day_of_year + len(row["code"])) % len(tags)]
    draw.text((W / 2, 645), promo_tag, fill=(100, 110, 125), font=f_tag, anchor="mm")

    pill_box = [205, 735, W - 205, 895]
    draw.rounded_rectangle(pill_box, radius=80, fill=accent)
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
    angle = random.choice(angles)

    lines = [
        "اكتب منشوراً تسويقياً قصيراً باللهجة السعودية والإماراتية لكوبون خصم:",
        "- المتجر: " + row["brand_name"],
        "- الكود: " + row["code"],
        "- التفاصيل: " + row["details"],
        "- الزاوية التسويقية: " + angle,
        "الشروط:",
        "1. استخدم الريال السعودي والدرهم الإماراتي فقط عند ذكر أي عملة.",
        "2. لا تضع أي روابط نهائياً.",
        "3. اطلب نسخ الكود ولصقه في خانة الكوبون قبل الدفع.",
        "4. اختم بـ 4 هاشتاغات نشطة (#كود_خصم #عروض_السعودية #عروض_الامارات)."
    ]
    prompt = "\n".join(lines)

    models = [
        "gemini-2.0-flash",
        "gemini-flash-latest",
        "gemini-1.5-flash",
        "gemini-1.5-flash-latest"
    ]

    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    for m in models:
        url = base + m + ":generateContent?key=" + str(GEMINI_API_KEY)
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        try:
            res = requests.post(url, json=payload, timeout=30)
            if res.status_code == 200:
                print("Copy generated with:", m)
                data = res.json()
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            print("Model failed:", m, res.status_code)
        except Exception as e:
            print("Model error:", m, str(e))

    fallback = [
        "🔥 وفّر على طلبك الآن من " + row["brand_name"] + "!",
        "",
        "• العرض: " + row["details"],
        "• كود الخصم: " + row["code"],
        "• انسخ الكود والصقه في خانة الكوبون قبل إتمام الدفع.",
        "",
        "#كود_خصم #كوبونات_الهبه #عروض_السعودية #عروض_الامارات"
    ]
    return "\n".join(fallback)


def publish_all(image_url, caption, code):
    if TG_BOT_TOKEN and TG_CHANNEL_ID:
        tg_msg = caption + "\n\n✂️ <b>اضغط على الكود للنسخ:</b>\n<code>" + code + "</code>"
        tg_url = "https://api.telegram.org/bot" + TG_BOT_TOKEN + "/sendPhoto"
        r_tg = requests.post(
            tg_url,
            data={"chat_id": TG_CHANNEL_ID, "photo": image_url, "caption": tg_msg, "parse_mode": "HTML"},
            timeout=30
        )
        print("Telegram:", r_tg.status_code, r_tg.text)
    else:
        print("Telegram skipped.")

    fb_msg = "🏷️ كود الخصم: " + code + "\n\n" + caption
    targeting = json.dumps({"geo_locations": {"countries": ["SA", "AE"]}})
    fb_url = "https://graph.facebook.com/v21.0/" + str(FB_PAGE_ID) + "/photos"
    r_fb = requests.post(
        fb_url,
        data={"url": image_url, "message": fb_msg, "feed_targeting": targeting, "access_token": FB_ACCESS_TOKEN},
        timeout=30
    )
    print("Facebook:", r_fb.status_code, r_fb.text)

    ig_caption = "✂️ كود الخصم الفعّال: " + code + "\n\n" + caption
    ig_media_url = "https://graph.facebook.com/v21.0/" + str(IG_USER_ID) + "/media"
    c_res = requests.post(
        ig_media_url,
        data={"image_url": image_url, "caption": ig_caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30
    ).json()

    if "id" in c_res:
        time.sleep(6)
        ig_pub_url = "https://graph.facebook.com/v21.0/" + str(IG_USER_ID) + "/media_publish"
        p_res = requests.post(
            ig_pub_url,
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
        print("All Gulf brands posted for today!")
    else:
        print("Processing brand:", brand_row["brand_name"])
        card_path = design_coupon_card(brand_row)
        hosted_url = upload_to_imgbb(card_path)
        post_text = generate_marketing_copy(brand_row)
        publish_all(hosted_url, post_text, brand_row["code"])

        log_data["posted_brands"].append(brand_row["brand_name"])
        save_log(log_data)
