import os
import io
import csv
import json
import time
import base64
import random
import datetime
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SHEET_CSV_URL = os.getenv("SHEET_CSV_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
IMGBB_API_KEY = os.getenv("IMGBB_API_KEY")

TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
TG_CHANNEL_ID = os.getenv("TG_CHANNEL_ID")

FB_PAGE_ID = os.getenv("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.getenv("FB_ACCESS_TOKEN")

IG_USER_ID = os.getenv("IG_USER_ID")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_HANDLE = os.getenv("IG_HANDLE", "@hebacoupons")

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


def hex_to_rgb(hex_color, default=(225, 48, 42)):
    try:
        hc = hex_color.strip().lstrip("#")
        return tuple(int(hc[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default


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


def detect_niche_scene(row):
    text = (row.get("brand_name", "") + " " + row.get("details", "")).lower()
    if any(w in text for w in ["namshi", "نمشي", "h&m", "اتش", "defacto", "ديفاكتو", "shein", "شي ان", "أزياء", "ملابس"]):
        return (
            "luxury fashion flatlay photography on warm cream stone surface, "
            "stylish beige sunglasses, leather handbag, knitted sweater and white sneakers "
            "arranged neatly on the right side, clean empty cream space on the left for text, "
            "soft studio lighting, no text, no letters, no watermark"
        )
    if any(w in text for w in ["damas", "داماس", "مجوهرات", "ذهب", "ألماس"]):
        return (
            "luxury fine jewelry photography, open black velvet gift box with sparkling "
            "diamond bracelet and earrings, golden silk ribbon, warm dramatic spotlight "
            "on dark espresso background, clean dark empty space on the right for text, "
            "no text, no letters, no watermark"
        )
    if any(w in text for w in ["raya", "رايا", "2b", "توبى", "الكترونيات", "إلكترونيات", "جوال"]):
        return (
            "modern tech gadgets studio photography on clean bright white and blue gradient surface, "
            "sleek smartphone, smartwatch, wireless earbuds and modern air fryer arranged around edges, "
            "clean empty center space for a coupon banner, commercial ad lighting, no text, no letters"
        )
    if any(w in text for w in ["mamas", "مامز", "firstcry", "فيرست", "أطفال", "مواليد"]):
        return (
            "pastel boutique baby products flatlay on soft warm cream background, "
            "cute knitted baby booties, wooden rattle toy, soft cotton blanket arranged neatly "
            "on the right side, clean empty cream space on the left for text, soft daylight, no text"
        )
    if any(w in text for w in ["bath", "باث", "عطور", "عناية", "جمال", "مكياج"]):
        return (
            "luxury skincare and perfume bottles on marble tray with soft botanical shadows "
            "and silk fabric on warm beige background, clean empty space on the left for text, "
            "editorial studio photography, no text, no letters"
        )
    return (
        "modern e-commerce shopping flatlay on clean warm cream studio background, "
        "stylish gift boxes, shopping bags, sunglasses and lifestyle accessories arranged "
        "neatly along the right and bottom edges, clean empty space on the left, no text"
    )


def generate_ai_background(row, W=1080, H=1080):
    """توليد خلفية منتجات واقعية عبر Gemini Image API"""
    custom_bg = row.get("bg_image_url", "").strip()
    if custom_bg:
        try:
            r = requests.get(custom_bg, timeout=20)
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGBA")
                return img.resize((W, H), Image.Resampling.LANCZOS), True
        except Exception as e:
            print("Custom bg error:", str(e))

    scene_prompt = detect_niche_scene(row)
    img_models = [
        "gemini-2.5-flash-image",
        "gemini-2.0-flash-exp-image-generation"
    ]

    for m in img_models:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + m + ":generateContent?key=" + str(GEMINI_API_KEY)
        )
        payload = {
            "contents": [{"parts": [{"text": scene_prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]}
        }
        try:
            res = requests.post(url, json=payload, timeout=45)
            if res.status_code == 200:
                data = res.json()
                parts = data["candidates"][0]["content"]["parts"]
                for p in parts:
                    if "inlineData" in p:
                        raw = base64.b64decode(p["inlineData"]["data"])
                        img = Image.open(io.BytesIO(raw)).convert("RGBA")
                        print("AI background generated with:", m)
                        return img.resize((W, H), Image.Resampling.LANCZOS), True
            else:
                print("Image model status:", m, res.status_code)
        except Exception as e:
            print("Image model error:", m, str(e))

    # خلفية استوديو احتياطية متدرجة ناعمة في حال عدم توفر توليد الصور
    bg = Image.new("RGBA", (W, H), (247, 243, 237, 255))
    d = ImageDraw.Draw(bg, "RGBA")
    p_col = hex_to_rgb(row.get("primary_color", "#E1302A"))
    d.ellipse([W - 450, -150, W + 200, 500], fill=p_col + (35,))
    d.ellipse([-200, H - 450, 450, H + 200], fill=p_col + (25,))
    return bg, False


def draw_diecut_ticket(base_img, box, bg_fill, border_col, notch_col):
    """رسم تذكرة كوبون مقصوصة بأسنان جانبية وخط متقطع"""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1

    # ظل التذكرة
    shadow = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow, "RGBA")
    sd.rounded_rectangle([x1 + 8, y1 + 14, x2 + 8, y2 + 14], radius=26, fill=(0, 0, 0, 65))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    base_img.alpha_composite(shadow)

    draw = ImageDraw.Draw(base_img, "RGBA")
    draw.rounded_rectangle(box, radius=24, fill=bg_fill, outline=border_col, width=5)

    # إطار داخلي متقطع
    inset = 16
    ix1, iy1, ix2, iy2 = x1 + inset, y1 + inset, x2 - inset, y2 - inset
    for x in range(ix1 + 15, ix2 - 15, 22):
        draw.line([(x, iy1), (x + 11, iy1)], fill=border_col, width=3)
        draw.line([(x, iy2), (x + 11, iy2)], fill=border_col, width=3)

    # خط القص العمودي
    split_x = x1 + 52
    for y in range(y1 + 22, y2 - 22, 20):
        draw.line([(split_x, y), (split_x, y + 10)], fill=border_col, width=3)

    # أنصاف الدوائر المقصوصة على الجانبين
    r_big = 22
    cy = (y1 + y2) // 2
    draw.ellipse([x1 - r_big, cy - r_big, x1 + r_big, cy + r_big], fill=notch_col)
    draw.ellipse([x2 - r_big, cy - r_big, x2 + r_big, cy + r_big], fill=notch_col)


def design_coupon_card(row):
    ensure_arabic_fonts()
    W, H = 1080, 1080

    p_color = hex_to_rgb(row.get("primary_color", "#D93829"))
    lum = 0.299 * p_color[0] + 0.587 * p_color[1] + 0.114 * p_color[2]
    accent = (220, 45, 38) if lum > 205 else p_color

    img, has_ai_bg = generate_ai_background(row, W, H)

    # طبقة حماية خفيفة لوضوح النصوص فوق الصورة
    is_dark_brand = any(w in row.get("brand_name", "").lower() for w in ["damas", "داماس"])
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    if is_dark_brand:
        od.rectangle([0, 0, W, H], fill=(15, 10, 6, 95))
        title_col = (235, 192, 105)
        sub_col = (255, 255, 255)
        ticket_bg = (22, 18, 14, 240)
        code_col = (235, 192, 105)
        border_col = (212, 168, 83, 255)
    else:
        od.rectangle([0, 0, W, H], fill=(252, 249, 244, 115))
        title_col = (20, 22, 28)
        sub_col = (35, 40, 48)
        ticket_bg = (255, 255, 255, 248)
        code_col = accent
        border_col = accent + (255,)

    img.alpha_composite(overlay)
    draw = ImageDraw.Draw(img, "RGBA")

    # الخطوط
    f_hook = ImageFont.truetype(FONT_EXTRA, 74)
    f_brand = ImageFont.truetype(FONT_BOLD, 44)
    f_cta = ImageFont.truetype(FONT_BOLD, 34)
    f_code = ImageFont.truetype(FONT_EXTRA, 96)
    f_badge = ImageFont.truetype(FONT_BOLD, 32)
    f_ig = ImageFont.truetype(FONT_BOLD, 28)

    # 1. شعار الصفحة الدائري في الزاوية العلوية اليمنى (بدون أي مربع أبيض)
    if os.path.exists(PAGE_LOGO_FILE):
        logo = Image.open(PAGE_LOGO_FILE).convert("RGBA")
        logo.thumbnail((175, 175), Image.Resampling.LANCZOS)
        img.paste(logo, (W - logo.width - 42, 38), logo)

    # 2. العنوان التسويقي الجذاب
    hooks = [
        "وفّر أكثر على طلبك!",
        "تسوق بذكاء وخصم!",
        "كودك الجاهز للتوفير!",
        "اطلبها بأقل سعر!"
    ]
    day_num = get_riyadh_now().timetuple().tm_yday
    hook_text = hooks[(day_num + len(row["code"])) % len(hooks)]

    # رسم العنوان مع شريط ملون خلف السطر الثاني
    draw.text((85, 130), hook_text, fill=title_col, font=f_hook, anchor="lm")

    # شريط اسم المتجر ونسبة الخصم
    brand_label = row["brand_name"].split("|")[-1].strip()
    discount_label = row["badge_text"].strip()
    sub_line = brand_label + "  •  " + discount_label

    bbox = draw.textbbox((85, 235), sub_line, font=f_brand, anchor="lm")
    draw.rounded_rectangle(
        [bbox[0] - 18, bbox[1] - 12, bbox[2] + 22, bbox[3] + 14],
        radius=16,
        fill=accent + (245,)
    )
    draw.text((85, 235), sub_line, fill=(255, 255, 255), font=f_brand, anchor="lm")

    # 3. عبارة التوجيه فوق التذكرة
    draw.text((340, 355), "انسخ واستخدم كود الخصم", fill=sub_col, font=f_cta, anchor="mm")

    # 4. تذكرة الكوبون المقصوصة (Die-cut Ticket)
    ticket_box = [75, 395, 615, 595]
    notch_sample = img.getpixel((75, 495))
    draw_diecut_ticket(img, ticket_box, ticket_bg, border_col, notch_sample)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((360, 495), row["code"].strip().upper(), fill=code_col, font=f_code, anchor="mm")

    # 5. زر "استخدمه عند الدفع" أسفل التذكرة
    btn_box = [135, 625, 545, 695]
    draw.rounded_rectangle(btn_box, radius=18, fill=accent + (255,))
    draw.text((340, 660), "استخدمه عند الدفع", fill=(255, 255, 255), font=f_badge, anchor="mm")

    # 6. شريط حساب إنستغرام في الأسفل
    ig_box = [42, H - 92, 370, H - 36]
    draw.rounded_rectangle(ig_box, radius=28, fill=(20, 22, 28, 220))
    # أيقونة كاميرا إنستغرام مبسطة
    ix, iy = 72, H - 64
    draw.rounded_rectangle([ix - 13, iy - 13, ix + 13, iy + 13], radius=6, outline=(255, 255, 255), width=3)
    draw.ellipse([ix - 5, iy - 5, ix + 5, iy + 5], outline=(255, 255, 255), width=2)
    draw.text((100, H - 64), IG_HANDLE, fill=(255, 255, 255), font=f_ig, anchor="lm")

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
        "اكتب منشوراً تسويقياً قصيراً وجذاباً باللهجة السعودية والإماراتية لكوبون خصم:",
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
        "gemini-1.5-flash"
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
