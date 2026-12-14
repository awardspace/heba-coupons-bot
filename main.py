import os
import io
import csv
import json
import time
import random
import datetime
import requests
from PIL import Image, ImageFilter


def get_env_clean(key):
    val = os.getenv(key)
    return val.strip() if val else ""


SHEET_CSV_URL = get_env_clean("SHEET_CSV_URL")
GEMINI_API_KEY = get_env_clean("GEMINI_API_KEY")
IMGBB_API_KEY = get_env_clean("IMGBB_API_KEY")

TG_BOT_TOKEN = get_env_clean("TG_BOT_TOKEN")
TG_CHANNEL_ID = get_env_clean("TG_CHANNEL_ID")

FB_PAGE_ID = get_env_clean("FB_PAGE_ID")
FB_ACCESS_TOKEN = get_env_clean("FB_ACCESS_TOKEN")

IG_USER_ID = get_env_clean("IG_USER_ID")
IG_ACCESS_TOKEN = get_env_clean("IG_ACCESS_TOKEN")

LOG_FILE = "posted_log.json"
IMAGES_DIR = "images"
PAGE_LOGO_FILE = "الشعار.jpg"
MIN_HOURS_BETWEEN_POSTS = 2


def get_riyadh_now():
    utc_now = datetime.datetime.now(datetime.timezone.utc)
    return utc_now + datetime.timedelta(hours=3)


def load_log():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data.get("posted_brands"), list):
            data["posted_brands"] = []
        if not isinstance(data.get("design_counters"), dict):
            data["design_counters"] = {}
        return data
    return {"posted_brands": [], "design_counters": {}, "last_post_ts": 0}


def save_log(log_data):
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)


def has_brand_logo(img):
    small = img.convert("RGB").resize((270, 270))
    px = small.load()
    step = 15
    win = 55
    for y in range(0, 270 - win, step):
        for x in range(0, 270 - win, step):
            teal_count = 0
            yellow_count = 0
            for dy in range(0, win, 2):
                for dx in range(0, win, 2):
                    r, g, b = px[x + dx, y + dy]
                    if 40 <= r <= 105 and g > r + 22 and b > r + 22:
                        teal_count += 1
                    elif r > 195 and g > 165 and b < 95:
                        yellow_count += 1
            if teal_count >= 55 and yellow_count >= 18:
                return True
    return False


def prepare_clean_images(image_path):
    base = Image.open(image_path).convert("RGBA")

    if has_brand_logo(base):
        print("Logo already present on design:", image_path)
    else:
        print("Logo missing, stamping logo onto:", image_path)
        if os.path.exists(PAGE_LOGO_FILE):
            logo = Image.open(PAGE_LOGO_FILE).convert("RGBA")
            w, h = logo.size
            logo_px = logo.load()
            for y in range(h):
                for x in range(w):
                    r, g, b, a = logo_px[x, y]
                    if r > 235 and g > 235 and b > 235:
                        logo_px[x, y] = (255, 255, 255, 0)

            target_w = int(base.width * 0.19)
            logo.thumbnail((target_w, target_w), Image.Resampling.LANCZOS)

            margin = int(base.width * 0.035)
            pos_x = base.width - logo.width - margin
            base.paste(logo, (pos_x, margin), logo)
        else:
            print("Warning: logo file not found, continuing without logo.")

    rgb_img = base.convert("RGB")
    clean_post_img = Image.frombytes("RGB", rgb_img.size, rgb_img.tobytes())
    clean_post_path = "ready_to_post.jpg"
    clean_post_img.save(clean_post_path, format="JPEG", quality=95, optimize=True)

    story_w, story_h = 1080, 1920
    bg_img = clean_post_img.resize((story_w, story_h), Image.Resampling.LANCZOS)
    bg_img = bg_img.filter(ImageFilter.GaussianBlur(radius=40))

    dark_overlay = Image.new("RGBA", (story_w, story_h), (0, 0, 0, 55))
    story_canvas = Image.alpha_composite(bg_img.convert("RGBA"), dark_overlay)

    fg_img = clean_post_img.copy()
    max_fg_w = int(story_w * 0.92)
    max_fg_h = int(story_h * 0.72)
    fg_img.thumbnail((max_fg_w, max_fg_h), Image.Resampling.LANCZOS)

    paste_x = (story_w - fg_img.width) // 2
    paste_y = (story_h - fg_img.height) // 2
    story_canvas.paste(fg_img, (paste_x, paste_y))

    story_rgb = story_canvas.convert("RGB")
    clean_story_img = Image.frombytes("RGB", story_rgb.size, story_rgb.tobytes())
    clean_story_path = "ready_story.jpg"
    clean_story_img.save(clean_story_path, format="JPEG", quality=95, optimize=True)

    return clean_post_path, clean_story_path


def find_brand_images(code):
    if not os.path.exists(IMAGES_DIR):
        return []
    code_clean = code.strip().upper()
    valid_ext = (".PNG", ".JPG", ".JPEG", ".WEBP")
    matched = []
    for root, _, files in os.walk(IMAGES_DIR):
        for fname in sorted(files):
            upper_name = fname.strip().upper()
            if upper_name.endswith(valid_ext) and (
                upper_name.startswith(code_clean + "_")
                or upper_name.startswith(code_clean + ".")
                or upper_name.startswith(code_clean + "-")
            ):
                matched.append(os.path.join(root, fname))
    return sorted(matched)


def get_next_eligible_brand(posted_brands, design_counters):
    res = requests.get(SHEET_CSV_URL, timeout=30)
    res.encoding = "utf-8"
    reader = csv.DictReader(io.StringIO(res.text))

    allowed = ["السعودية", "الإمارات", "الامارات", "الخليج", "الشرق الأوسط"]

    for row in reader:
        brand = row.get("brand_name", "").strip()
        code = row.get("code", "").strip()
        active = row.get("active", "").strip().upper()
        countries = row.get("countries", "").strip()

        if not brand or not code or active != "ON":
            continue
        if not any(k in countries for k in allowed):
            continue
        if brand in posted_brands:
            continue

        imgs = find_brand_images(code)
        if not imgs:
            print("Skipping (no design uploaded yet for code):", code)
            continue

        code_key = code.upper()
        current_idx = design_counters.get(code_key, 0)
        chosen_img = imgs[current_idx % len(imgs)]
        return row, chosen_img, current_idx + 1

    return None, None, 0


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
        "4. ممنوع نهائياً استخدام علامة النجمة (*) أو أي تنسيق ماركداون حول الكود أو الأقواس أو أي كلمة في النص.",
        "5. اختم المنشور بـ 7 هاشتاقات فقط لا غير: الأول ثابت وهو #كوبونات_الهبه ، والـ 6 هاشتاقات الباقية تكون رائجة ومتنوعة بين اسم المتجر بالعربي والإنجليزي ودول الخليج ونوع منتجات المتجر والترند الحالي في السعودية والإمارات."
    ]
    prompt = "\n".join(lines)

    models = [
        "gemini-2.0-flash",
        "gemini-flash-latest",
        "gemini-1.5-flash"
    ]

    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    for m in models:
        url = base + m + ":generateContent?key=" + GEMINI_API_KEY
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        try:
            res = requests.post(url, json=payload, timeout=30)
            if res.status_code == 200:
                print("Copy generated with:", m)
                data = res.json()
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return raw_text.replace("**", "").replace("*", "")
        except Exception as e:
            print("Model error:", m, str(e))

    fallback = [
        "🔥 وفّر على طلبك الآن من " + row["brand_name"] + "!",
        "",
        "• العرض: " + row["details"],
        "• كود الخصم: " + row["code"],
        "• انسخ الكود والصقه في خانة الكوبون قبل إتمام الدفع.",
        "",
        "#كوبونات_الهبه #كود_خصم #تخفيضات #عروض_السعودية #عروض_الامارات #تسوق_اونلاين #خصومات"
    ]
    return "\n".join(fallback)


def build_first_comment(brand_name, code):
    templates = [
        f"لا تدفع السعر كامل! 🛍️ انسخ كود خصم {brand_name} ({code}) والصقه في خانة الكوبون قبل إتمام الدفع.. ضبط معك الكود؟",
        f"وفّر على طلبك الحين من {brand_name} ✨ كود الخصم الفعّال: {code} — جربه في السلة قبل الدفع وشوف الفرق!",
        f"تذكير سريع قبل ما تطلب من {brand_name} 💡 لا تنسَ تستخدم الكود ({code}) في خانة الكوبون.. كم طلع لك الخصم؟",
        f"للي يجهزون سلتهم من {brand_name} الآن 🛒 هذا كود الخصم جاهز للنسخ: {code} — فعّله قبل الدفع ولا تفوّت التوفير!",
        f"كود خصم {brand_name} شغّال ومجرّب ✅ انسخ ({code}) وحطه في خانة الكوبون قبل الدفع.. شاركنا تجربتك!"
    ]
    return random.choice(templates)


def publish_stories(story_url):
    try:
        fb_upload_url = f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/photos"
        up_res = requests.post(
            fb_upload_url,
            data={"url": story_url, "published": "false", "access_token": FB_ACCESS_TOKEN},
            timeout=30
        ).json()
        if "id" in up_res:
            fb_story_url = f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/photo_stories"
            st_res = requests.post(
                fb_story_url,
                data={"photo_id": up_res["id"], "access_token": FB_ACCESS_TOKEN},
                timeout=30
            )
            print("Facebook Story:", st_res.status_code, st_res.text)
        else:
            print("Facebook Story Upload Error:", up_res)
    except Exception as e:
        print("Facebook Story Error:", str(e))

    try:
        ig_media_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
        c_res = requests.post(
            ig_media_url,
            data={"image_url": story_url, "media_type": "STORIES", "access_token": IG_ACCESS_TOKEN},
            timeout=30
        ).json()
        if "id" in c_res:
            time.sleep(10)
            ig_pub_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish"
            p_res = requests.post(
                ig_pub_url,
                data={"creation_id": c_res["id"], "access_token": IG_ACCESS_TOKEN},
                timeout=30
            )
            print("Instagram Story:", p_res.status_code, p_res.text)
        else:
            print("Instagram Story Create Error:", c_res)
    except Exception as e:
        print("Instagram Story Error:", str(e))


def publish_all(post_url, story_url, caption, brand_name, code):
    if TG_BOT_TOKEN and TG_CHANNEL_ID:
        tg_msg = caption + "\n\n✂️ <b>اضغط على الكود للنسخ:</b>\n<code>" + code + "</code>"
        tg_url = "https://api.telegram.org/bot" + TG_BOT_TOKEN + "/sendPhoto"
        r_tg = requests.post(
            tg_url,
            data={"chat_id": TG_CHANNEL_ID, "photo": post_url, "caption": tg_msg, "parse_mode": "HTML"},
            timeout=30
        )
        print("Telegram:", r_tg.status_code, r_tg.text)
    else:
        print("Telegram skipped.")

    fb_msg = "🏷️ كود الخصم: " + code + "\n\n" + caption
    targeting = json.dumps({"geo_locations": {"countries": ["SA", "AE"]}})
    fb_url = "https://graph.facebook.com/v21.0/" + FB_PAGE_ID + "/photos"
    r_fb = requests.post(
        fb_url,
        data={"url": post_url, "message": fb_msg, "feed_targeting": targeting, "access_token": FB_ACCESS_TOKEN},
        timeout=30
    )
    print("Facebook:", r_fb.status_code, r_fb.text)
    fb_post_id = None
    if r_fb.status_code == 200:
        fb_data = r_fb.json()
        fb_post_id = fb_data.get("post_id") or fb_data.get("id")

    ig_caption = "✂️ كود الخصم الفعّال: " + code + "\n\n" + caption
    ig_media_url = "https://graph.facebook.com/v21.0/" + IG_USER_ID + "/media"
    c_res = requests.post(
        ig_media_url,
        data={"image_url": post_url, "caption": ig_caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30
    ).json()

    ig_media_id = None
    if "id" in c_res:
        time.sleep(6)
        ig_pub_url = "https://graph.facebook.com/v21.0/" + IG_USER_ID + "/media_publish"
        p_res = requests.post(
            ig_pub_url,
            data={"creation_id": c_res["id"], "access_token": IG_ACCESS_TOKEN},
            timeout=30
        )
        print("Instagram:", p_res.status_code, p_res.text)
        if p_res.status_code == 200:
            ig_media_id = p_res.json().get("id")
    else:
        print("Instagram Create Error:", c_res)

    if fb_post_id or ig_media_id:
        print("Waiting 5 minutes before posting the first comment...")
        time.sleep(300)
        comment_text = build_first_comment(brand_name, code)

        if fb_post_id:
            try:
                fb_comment_url = f"https://graph.facebook.com/v21.0/{fb_post_id}/comments"
                r_fb_c = requests.post(
                    fb_comment_url,
                    data={"message": comment_text, "access_token": FB_ACCESS_TOKEN},
                    timeout=30
                )
                print("Facebook First Comment:", r_fb_c.status_code, r_fb_c.text)
            except Exception as e:
                print("Facebook Comment Error:", str(e))

        if ig_media_id:
            try:
                ig_comment_url = f"https://graph.facebook.com/v21.0/{ig_media_id}/comments"
                r_ig_c = requests.post(
                    ig_comment_url,
                    data={"message": comment_text, "access_token": IG_ACCESS_TOKEN},
                    timeout=30
                )
                print("Instagram First Comment:", r_ig_c.status_code, r_ig_c.text)
            except Exception as e:
                print("Instagram Comment Error:", str(e))

        print("Waiting 2 more minutes (7 minutes total after post) before publishing Stories...")
        time.sleep(120)
    else:
        print("Waiting 7 minutes before publishing Stories...")
        time.sleep(420)

    publish_stories(story_url)


if __name__ == "__main__":
    is_manual_test = os.getenv("TEST_NOW", "false").lower() == "true"
    log_data = load_log()
    now_ts = int(time.time())
    last_ts = int(log_data.get("last_post_ts", 0))

    # حماية من النشر المزدوج: منع أي نشر جديد إذا مر أقل من ساعتين على آخر منشور
    if not is_manual_test and (now_ts - last_ts) < (MIN_HOURS_BETWEEN_POSTS * 3600):
        print("Duplicate trigger blocked: a post was already published recently.")
        exit(0)

    if not is_manual_test:
        delay_seconds = random.randint(60, 1500)
        print(f"Cron-job run: waiting {delay_seconds // 60}m {delay_seconds % 60}s for natural timing...")
        time.sleep(delay_seconds)
        log_data = load_log()

    brand_row, selected_image, next_counter = get_next_eligible_brand(
        log_data["posted_brands"],
        log_data["design_counters"]
    )

    if not brand_row and log_data["posted_brands"]:
        print("Full cycle completed! Starting a new rotation...")
        log_data["posted_brands"] = []
        brand_row, selected_image, next_counter = get_next_eligible_brand(
            [],
            log_data["design_counters"]
        )

    if not brand_row:
        print("No eligible Gulf brands with designs found.")
    else:
        print("Publishing:", brand_row["brand_name"], "| Image:", selected_image)
        post_img_path, story_img_path = prepare_clean_images(selected_image)
        hosted_post_url = upload_to_imgbb(post_img_path)
        hosted_story_url = upload_to_imgbb(story_img_path)

        post_text = generate_marketing_copy(brand_row)
        publish_all(hosted_post_url, hosted_story_url, post_text, brand_row["brand_name"], brand_row["code"])

        log_data["posted_brands"].append(brand_row["brand_name"])
        log_data["design_counters"][brand_row["code"].strip().upper()] = next_counter
        log_data["last_post_ts"] = int(time.time())
        save_log(log_data)
