import os
import re
import html
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

ENRICH_LIMIT = 60

def u(parts, path=""):
    return "https://" + ".".join(parts) + path

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

BAD_IMG_MARKERS = (
    "dummy",
    "placeholder",
    "default",
    "article-image.png",
    "no-image",
    "no_image",
    "favicon",
    "sprite",
    "1x1",
    "pixel",
    "counter",
    "banner",
)

CITIES = {
    "moscow": ["москв", "собянин", "столиц", "мцд", "метро"],
    "odintsovo": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "вязем", "жаворонк", "лесной городок", "трехгорк", "трёхгорк"],
    "lyubertsy": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила", "октябрьск", "красков"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин", "заря", "павлин"],
    "khimki": ["химк", "сходн", "шереметьев", "куркин", "подрезков", "фирсановк", "левобережн"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск", "опалих", "путилков", "архангельск", "ильинск"],
    "podolsk": ["подольск", "климовск", "щербинк", "домодедов", "львовск", "дубровиц", "кузнечик"],
    "mytishchi": ["мытищ", "пироговск", "медведков", "перловк", "тайнинск", "вешк"],
    "korolev": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков", "фрязин", "мытищинск"],
    "spb": ["санкт-петербург", "петербург", "спб"],
    "novosibirsk": ["новосибирск"],
    "ekaterinburg": ["екатеринбург", "екб"],
    "kazan": ["казан"],
    "nizhny_novgorod": ["нижегород", "нижний новгород", "нижнего новгорода", "нижнем новгороде"],
    "chelyabinsk": ["челябинск"],
    "samara": ["самар"],
    "omsk": ["омск"],
    "rostov": ["ростов"],
    "ufa": ["уфа", "уфим"],
    "krasnoyarsk": ["красноярск"],
    "voronezh": ["воронеж"],
    "perm": ["перм"],
    "volgograd": ["волгоград"],
    "krasnodar": ["краснодар"],
    "saratov": ["саратов"],
    "tolyatti": ["тольятти"],
    "tyumen": ["тюмен"],
    "izhevsk": ["ижевск"],
    "barnaul": ["барнаул"],
    "ulyanovsk": ["ульяновск"],
    "irkutsk": ["иркутск"],
    "khabarovsk": ["хабаровск"],
    "yaroslavl": ["ярослав"],
    "vladivostok": ["владивосток"],
    "makhachkala": ["махачкал"],
    "tomsk": ["томск"],
    "orenburg": ["оренбург"],
    "kemerovo": ["кемеров"],
    "ryazan": ["рязан"],
    "astrakhan": ["астрахан"],
    "penza": ["пенз"],
    "lipetsk": ["липецк"],
    "tula": ["тул"],
    "kirov": ["киров"],
    "cheboksary": ["чебоксар"],
    "kaliningrad": ["калининград"],
    "bryansk": ["брянск"],
    "kursk": ["курск"],
    "tver": ["твер"],
    "belgorod": ["белгород"],
    "stavropol": ["ставропол"],
    "sochi": ["сочи"],
    "ivanovo": ["иванов"],
}

CITY_NAMES_RU = {
    "odintsovo": "Одинцово",
    "lyubertsy": "Люберцы",
    "balashikha": "Балашиха",
    "khimki": "Химки",
    "krasnogorsk": "Красногорск",
    "podolsk": "Подольск",
    "mytishchi": "Мытищи",
    "korolev": "Королёв",
}

DIRECT_FEEDS = [
    (u(["mosregtoday", "ru"], "/rss/"), "Подмосковье сегодня", False),
    (u(["riamo", "ru"], "/rss/"), "РИАМО", False),
    (u(["regions", "ru"], "/rss"), "Regions.ru", False),
    (u(["www", "m24", "ru"], "/rss.xml"), "Москва 24", True),
    (u(["tass", "ru"], "/rss/v2.xml"), "ТАСС", True),
    (u(["rssexport", "rbc", "ru"], "/rbcnews/news/30/full.rss"), "РБК", True),
    (u(["ria", "ru"], "/export/rss2/archive/index.xml"), "РИА Новости", True),
    (u(["lenta", "ru"], "/rss/news"), "Lenta.ru", True),
    (u(["rg", "ru"], "/xml/index.xml"), "Российская газета", True),
    (u(["aif", "ru"], "/rss/news.php"), "Аргументы и Факты", True),
    (u(["www", "gazeta", "ru"], "/export/rss/lenta.xml"), "Газета.Ru", True),
    (u(["www", "sports", "ru"], "/rss/topnews.xml"), "Sports.ru", True),
    (u(["www", "championat", "com"], "/rss/news/"), "Чемпионат", True),
    (u(["rssexport", "rbc", "ru"], "/rbcnews/sport/30/full.rss"), "РБК Спорт", True),
]
def is_valid_image_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    low = url.strip().lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return False
    if low.endswith(".svg") or low.endswith(".gif"):
        return False
    for marker in BAD_IMG_MARKERS:
        if marker in low:
            return False
    return True


def normalize_img_url(img_url: str, page_url: str) -> str:
    if not img_url:
        return ""
    img_url = html.unescape(img_url.strip())
    if img_url.startswith("//"):
        img_url = "https:" + img_url
    elif img_url.startswith("/"):
        parsed = urllib.parse.urlparse(page_url)
        img_url = f"{parsed.scheme}://{parsed.netloc}{img_url}"
    if img_url.startswith("http://"):
        img_url = "https://" + img_url[7:]
    return img_url if is_valid_image_url(img_url) else ""


def http_get(url: str, timeout: int = 12, referer: str = "") -> tuple:
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.geturl(), resp.read()


def fetch_og_image(url: str, current_img: str = "") -> str:
    norm_current = normalize_img_url(current_img, url)
    if norm_current:
        return norm_current
    try:
        parsed = urllib.parse.urlparse(url)
        referer = f"{parsed.scheme}://{parsed.netloc}/"
        final_url, raw_bytes = http_get(url, timeout=8, referer=referer)
        page = raw_bytes.decode("utf-8", errors="ignore")

        meta_patterns = [
            r'<meta[^>]+(?:property|name)=["\'](?:og:image:secure_url|og:image|twitter:image|twitter:image:src|vk:image)["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image:secure_url|og:image|twitter:image|twitter:image:src|vk:image)["\']',
            r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)["\']',
        ]
        for pat in meta_patterns:
            for m in re.finditer(pat, page, re.I | re.S):
                candidate = normalize_img_url(m.group(1), final_url)
                if candidate:
                    return candidate

        json_ld_matches = re.findall(
            r'"image"\s*:\s*(?:\[\s*)?["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
            page,
            re.I,
        )
        for cand in json_ld_matches:
            candidate = normalize_img_url(cand, final_url)
            if candidate:
                return candidate

        img_tags = re.findall(
            r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
            page,
            re.I,
        )
        for cand in img_tags:
            candidate = normalize_img_url(cand, final_url)
            if candidate and not any(x in candidate.lower() for x in ("logo", "icon", "avatar", "author", "150x150", "100x100")):
                return candidate

    except Exception:
        pass
    return ""


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_image(item, description_raw: str, link: str = "") -> str:
    for enclosure in item.findall("enclosure"):
        enc_type = enclosure.attrib.get("type", "").lower()
        url = enclosure.attrib.get("url", "")
        if (not enc_type or "image" in enc_type) and url:
            norm = normalize_img_url(url, link)
            if norm:
                return norm

    for child in item:
        tag = child.tag.lower()
        if any(k in tag for k in ("content", "thumbnail", "image", "photo", "enclosure")):
            url = child.attrib.get("url", "") or (child.text or "").strip()
            norm = normalize_img_url(url, link)
            if norm:
                return norm

    all_xml_str = ET.tostring(item, encoding="unicode")
    for m in re.finditer(r'(?:src|url)=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', all_xml_str, re.I):
        norm = normalize_img_url(m.group(1), link)
        if norm:
            return norm

    if description_raw:
        m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', description_raw, re.I)
        if m:
            norm = normalize_img_url(m.group(1), link)
            if norm:
                return norm
    return ""


def detect_cities(text: str, allow_moscow: bool = True) -> list:
    low = text.lower()
    matched = []
    for city, keywords in CITIES.items():
        if city == "moscow":
            continue
        for kw in keywords:
            if re.search(r"\b" + kw, low):
                matched.append(city)
                break
    if matched:
        return matched
    if allow_moscow:
        return ["moscow"]
    return []
def fetch_mosreg_city_search(city_id: str, city_ru: str) -> list:
    results = []
    base = u(["mosregtoday", "ru"])
    q = urllib.parse.quote(city_ru)
    stem = city_ru.lower()[:5]
    try:
        _, raw_bytes = http_get(f"{base}/search/?q={q}", timeout=10)
        page = raw_bytes.decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\'](/news/[^"\']+)["\'][^>]*>(.*?)</a>',
            page,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = base + path
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25 or stem not in title.lower():
                continue
            seen.add(full_url)
            results.append({
                "title": title,
                "body": f"События и новости округа: {city_ru}.",
                "source_name": f"Подмосковье сегодня • {city_ru}",
                "source_url": full_url,
                "image_url": "",
                "cities": [city_id],
            })
            if len(results) >= 15:
                break
    except Exception as e:
        print(f"Mosreg ({city_id}) warning: {e}")
    return results


def fetch_regions_city_search(city_id: str, city_ru: str) -> list:
    results = []
    base = u(["regions", "ru"])
    slug = "mytischi" if city_id == "mytishchi" else city_id
    try:
        _, raw_bytes = http_get(f"{base}/{slug}", timeout=10)
        page = raw_bytes.decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\'](/[^"\']+/(?:novosti|zhkh|transport|obschestvo|proisshestviya|stroitelstvo|zdravoohranenie|sport|kriminal|bls)/[^"\']+)["\'][^>]*>(.*?)</a>',
            page,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = base + path
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25:
                continue
            seen.add(full_url)
            results.append({
                "title": title,
                "body": f"Городская лента новостей: {city_ru}.",
                "source_name": f"Regions.ru • {city_ru}",
                "source_url": full_url,
                "image_url": "",
                "cities": [city_id],
            })
            if len(results) >= 20:
                break
    except Exception as e:
        print(f"Regions ({city_id}) warning: {e}")
    return results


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
            items.append({
                "title": title,
                "body": "Главные новости дня — эфир и репортажи Первого канала.",
                "source_name": "Первый канал",
                "source_url": full_url,
                "image_url": "",
                "cities": detect_cities(title, allow_moscow=True),
            })
            if len(items) >= 15:
                break
    except Exception as e:
        print(f"1tv warning: {e}")
    return items


def fetch_rss(url: str, fallback_source: str, allow_moscow: bool = True, limit: int = 200) -> list:
    results = []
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

            if len(title) < 15 or not link:
                continue

            if not body or body == title:
                body = f"Подробности события читайте в материале источника «{source_name}»."
            elif len(body) > 260:
                body = body[:257].rsplit(" ", 1)[0] + "..."

            cities = detect_cities(f"{title} {body}", allow_moscow=allow_moscow)
            if not cities:
                continue

            rss_img = extract_image(item, desc_raw, link)

            results.append({
                "title": title,
                "body": body,
                "source_name": source_name,
                "source_url": link,
                "image_url": rss_img,
                "cities": cities,
            })
    except Exception as e:
        print(f"RSS error ({url}): {e}")
    return results


def enrich_all_parallel(records: list) -> None:
    urls_to_fetch = set()
    for item in records:
        url = item.get("source_url", "")
        cur_img = item.get("image_url", "")
        if url.startswith("http") and not is_valid_image_url(cur_img):
            urls_to_fetch.add(url)

    print(f"Нужно догрузить картинки для {len(urls_to_fetch)} уникальных ссылок...")
    url_to_img = {}

    with ThreadPoolExecutor(max_workers=12) as pool:
        future_map = {pool.submit(fetch_og_image, u_link, ""): u_link for u_link in urls_to_fetch}
        for fut in as_completed(future_map):
            u_link = future_map[fut]
            try:
                url_to_img[u_link] = fut.result()
            except Exception:
                url_to_img[u_link] = ""

    filled = 0
    for item in records:
        url = item.get("source_url", "")
        if not is_valid_image_url(item.get("image_url", "")):
            item["image_url"] = url_to_img.get(url, "")
        if item.get("image_url"):
            filled += 1

    print(f"Итого новостей с картинками: {filled} из {len(records)}")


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

    for feed_url, src_name, allow_moscow in DIRECT_FEEDS:
        all_raw.extend(fetch_rss(feed_url, src_name, allow_moscow=allow_moscow, limit=250))

    for city_id, city_ru in CITY_NAMES_RU.items():
        all_raw.extend(fetch_mosreg_city_search(city_id, city_ru))
        all_raw.extend(fetch_regions_city_search(city_id, city_ru))

    existing_ads = fetch_ads_from_supabase()
    seen_keys = set()
    now = datetime.now(timezone.utc)
    ts_counter = 0
    by_city = {c: [] for c in CITIES}

    for item in all_raw:
        src_url = item.get("source_url", "") or ""
        if "https://google.com" in src_url:
            continue
        for city in item["cities"]:
            raw_key = f"{city}|{item['title']}"
            if raw_key in seen_keys:
                continue
            seen_keys.add(raw_key)
            ts = (now - timedelta(seconds=ts_counter)).isoformat()
            ts_counter += 1
            by_city[city].append({
                "location_id": city,
                "title": item["title"],
                "body": item["body"],
                "content": item.get("content", ""),
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "image_url": item["image_url"] or "",
                "is_approved": True,
                "created_at": ts,
            })

    news_records = []
    for city, items in by_city.items():
        news_records.extend(items[:ENRICH_LIMIT])

    enrich_all_parallel(news_records)

    combined = existing_ads + news_records
    with open("feed.json", "w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False)
    print(f"Всего сохранено в feed.json: {len(combined)}")


if __name__ == "__main__":
    main()
