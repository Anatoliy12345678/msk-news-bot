import os
import re
import html
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

def u(parts, path=""):
    return "https://" + ".".join(parts) + path

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

CITIES = {
    "moscow": ["москв", "собянин", "столиц", "мцд", "метро"],
    "odintsovo": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "вязем"],
    "lyubertsy": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин"],
    "khimki": ["химк", "сходн", "шереметьев", "куркин"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск", "опалих", "путилков"],
    "podolsk": ["подольск", "климовск", "щербинк", "домодедов"],
    "mytishchi": ["мытищ", "пироговск", "медведков"],
    "korolev": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков"],
}

CITY_QUERIES = {
    "moscow": ["Москва новости сегодня", "Москва транспорт Собянин новости"],
    "odintsovo": ["Одинцово новости сегодня", "Одинцовский округ Звенигород Голицыно новости"],
    "lyubertsy": ["Люберцы новости сегодня", "городской округ Люберцы Котельники новости"],
    "balashikha": ["Балашиха новости сегодня", "Балашиха Железнодорожный новости"],
    "khimki": ["Химки новости сегодня", "городской округ Химки новости"],
    "krasnogorsk": ["Красногорск новости сегодня", "Красногорск Нахабино новости"],
    "podolsk": ["Подольск новости сегодня", "городской округ Подольск Климовск новости"],
    "mytishchi": ["Мытищи новости сегодня", "городской округ Мытищи новости"],
    "korolev": ["Королёв новости сегодня", "Королев Подмосковье новости"],
}

DIRECT_FEEDS = [
    (u(["mosregtoday", "ru"], "/rss/"), "Подмосковье сегодня", None),
    (u(["tass", "ru"], "/rss/v2.xml"), "ТАСС", "moscow"),
    (u(["rssexport", "rbc", "ru"], "/rbcnews/news/30/full.rss"), "РБК", "moscow"),
    (u(["ria", "ru"], "/export/rss2/archive/index.xml"), "РИА Новости", "moscow"),
    (u(["www", "mskagency", "ru"], "/rss/news.xml"), "АГН «Москва»", "moscow"),
    (u(["www", "vesti", "ru"], "/vesti.rss"), "Вести.Ru", "moscow"),
    (u(["lenta", "ru"], "/rss/news"), "Lenta.ru", "moscow"),
]
def http_get(url: str, timeout: int = 12) -> tuple:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.geturl(), resp.read()

def resolve_and_enrich(url: str, current_img: str) -> tuple:
    gn_host = ".".join(["news", "google", "com"])
    final_url = url
    img_url = current_img
    try:
        resolved, raw_bytes = http_get(url, timeout=8)
        if resolved and gn_host not in resolved:
            final_url = resolved
        page = raw_bytes.decode("utf-8", errors="ignore")
        if gn_host in final_url:
            m_au = re.search(r'data-n-au=["\'](https?://[^"\']+)["\']', page)
            if m_au and gn_host not in m_au.group(1):
                final_url = m_au.group(1)
                _, raw_bytes = http_get(final_url, timeout=8)
                page = raw_bytes.decode("utf-8", errors="ignore")
        if not img_url:
            m_og = re.search(
                r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']',
                page,
                re.I,
            ) or re.search(
                r'<meta[^>]+content=["\'](https?://[^"\']+)["\'][^>]+property=["\']og:image["\']',
                page,
                re.I,
            )
            if m_og:
                img_url = m_og.group(1)
    except Exception:
        pass
    return final_url, img_url

def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def extract_image(item, description_raw: str) -> str:
    enclosure = item.find("enclosure")
    if enclosure is not None:
        url = enclosure.attrib.get("url", "")
        if url.startswith("http"):
            return url
    for child in item:
        tag = child.tag.lower()
        if "content" in tag or "thumbnail" in tag:
            url = child.attrib.get("url", "")
            if url.startswith("http"):
                return url
    if description_raw:
        m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', description_raw, re.I)
        if m:
            return m.group(1)
    return ""

def detect_cities(text: str, default_city: str = None) -> list:
    low = text.lower()
    matched = []
    for city, keywords in CITIES.items():
        if city == "moscow":
            continue
        if any(kw in low for kw in keywords):
            matched.append(city)
    if matched:
        return matched
    if default_city:
        return [default_city]
    return ["moscow"]

def fetch_1tv_news() -> list:
    items = []
    base_1tv = u(["www", "1tv", "ru"])
    try:
        _, raw_bytes = http_get(base_1tv + "/news", timeout=12)
        page_text = raw_bytes.decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\'](/news/\d{4}-\d{2}-\d{2}/[^"\']+)["\'][^>]*>(.*?)</a>',
            page_text,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = base_1tv + path
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25:
                continue
            seen.add(full_url)
            _, og_img = resolve_and_enrich(full_url, "")
            items.append({
                "title": title,
                "body": "Главные новости дня — эфир и репортажи Первого канала.",
                "source_name": "Первый канал",
                "source_url": full_url,
                "image_url": og_img,
                "cities": detect_cities(title, "moscow"),
            })
            if len(items) >= 15:
                break
    except Exception as e:
        print(f"1tv warning: {e}")
    return items
def fetch_rss(url: str, fallback_source: str, default_city: str = None, limit: int = 20) -> list:
    results = []
    gn_host = ".".join(["news", "google", "com"])
    try:
        _, content = http_get(url, timeout=12)
        root = ET.fromstring(content)
        for item in root.findall(".//item")[:limit]:
            title = clean_text(item.findtext("title", ""))
            desc_raw = item.findtext("description", "")
            body = clean_text(desc_raw)
            link = clean_text(item.findtext("link", ""))
            source_el = item.find("source")
            source_name = clean_text(source_el.text) if (source_el is not None and source_el.text) else fallback_source

            if " - " in title and fallback_source == "Новости города":
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                if len(parts[1].strip()) < 35:
                    source_name = parts[1].strip()

            if len(title) < 15 or not link:
                continue

            if not body or body == title:
                body = f"Подробности события читайте в материале источника «{source_name}»."
            elif len(body) > 260:
                body = body[:257].rsplit(" ", 1)[0] + "..."

            rss_img = extract_image(item, desc_raw)
            direct_link, final_img = resolve_and_enrich(link, rss_img)
            if gn_host in direct_link:
                continue

            results.append({
                "title": title,
                "body": body,
                "source_name": source_name,
                "source_url": direct_link,
                "image_url": final_img,
                "cities": detect_cities(f"{title} {body}", default_city),
            })
    except Exception as e:
        print(f"RSS error ({url}): {e}")
    return results

def fetch_ads_from_supabase() -> list:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        url = f"{SUPABASE_URL}/rest/v1/feed_items?is_approved=eq.true&item_type=eq.ad&order=created_at.desc&limit=100"
        req = urllib.request.Request(
            url,
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return []

def main():
    all_raw = []
    all_raw.extend(fetch_1tv_news())

    for feed_url, src_name, def_city in DIRECT_FEEDS:
        all_raw.extend(fetch_rss(feed_url, src_name, def_city, limit=25))

    gn_base = u(["news", "google", "com"], "/rss/search?q=")
    for city, queries in CITY_QUERIES.items():
        for q in queries:
            encoded_q = urllib.parse.quote(q)
            gn_url = f"{gn_base}{encoded_q}&hl=ru&gl=RU&ceid=RU:ru"
            all_raw.extend(fetch_rss(gn_url, "Новости города", default_city=city, limit=10))

    existing_ads = fetch_ads_from_supabase()
    seen_keys = set()
    now_iso = datetime.now(timezone.utc).isoformat()
    news_records = []

    for item in all_raw:
        for city in item["cities"]:
            raw_key = f"{city}|{item['title']}"
            if raw_key in seen_keys:
                continue
            seen_keys.add(raw_key)
            news_records.append({
                "location_id": city,
                "title": item["title"],
                "body": item["body"],
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "image_url": item["image_url"] or "",
                "is_approved": True,
                "created_at": now_iso,
            })

    combined = existing_ads + news_records
    with open("feed.json", "w", encoding="utf-8") as f:
        json.dump(combined[:600], f, ensure_ascii=False)
    print(f"Сохранено прямых новостей с фото: {len(combined[:600])}")

if __name__ == "__main__":
    main()
