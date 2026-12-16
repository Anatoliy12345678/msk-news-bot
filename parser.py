import os
import re
import html
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone




SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()


# Сколько верхних новостей каждого города обогащаем
# картинкой и полным текстом. 0 = не обогащаем вовсе:
# тап по новости ведёт на первоисточник.
ENRICH_LIMIT = 0




def u(parts, path=""):
    return "https://" + ".".join(parts) + path




HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}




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
    # Города России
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
    # Спортивные источники
    (u(["www", "sports", "ru"], "/rss/topnews.xml"), "Sports.ru", True),
    (u(["www", "championat", "com"], "/rss/news/"), "Чемпионат", True),
    (u(["rssexport", "rbc", "ru"], "/rbcnews/sport/30/full.rss"), "РБК Спорт", True),
]




def http_get(url: str, timeout: int = 12) -> tuple:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.geturl(), resp.read()




def fetch_og_image(url: str, current_img: str) -> str:
    if current_img and current_img.startswith("http"):
        return current_img
    try:
        _, raw_bytes = http_get(url, timeout=6)
        page = raw_bytes.decode("utf-8", errors="ignore")
        m_og = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']',
            page,
            re.I,
        ) or re.search(
            r'<meta[^>]+content=["\'](https?://[^"\']+)["\'][^>]+property=["\']og:image["\']',
            page,
            re.I,
        ) or re.search(
            r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\'](https?://[^"\']+)["\']',
            page,
            re.I,
        )
        if m_og:
            return m_og.group(1)
    except Exception:
        pass
    return ""




def fetch_full_text(url: str) -> str:
    """Вытаскивает основной текст статьи со страницы новости."""
    text = ""
    try:
        _, raw_bytes = http_get(url, timeout=10)
        page = raw_bytes.decode("utf-8", errors="ignore")
        # Убираем служебные блоки, чтобы не тащить мусор из меню и футера.
        page = re.sub(
            r"<(script|style|nav|header|footer|aside|form)[^>]*>.*?</\1>",
            " ",
            page,
            flags=re.S | re.I,
        )
        # Если на странице есть тег article — берём текст из него.
        m = re.search(r"<article[^>]*>(.*?)</article>", page, re.S | re.I)
        chunk = m.group(1) if m else page
        paragraphs = []
        for p in re.findall(r"<p[^>]*>(.*?)</p>", chunk, re.S | re.I):
            t = clean_text(p)
            if len(t) > 40:
                paragraphs.append(t)
        text = "\n\n".join(paragraphs)
        if len(text) > 4000:
            text = text[:4000]
        # Запасной способ 1: текст статьи в разметке JSON-LD.
        if len(text) < 200:
            m3 = re.search(r'"articleBody"\s*:\s*"((?:[^"\\]|\\.)*?)"', page)
            if m3:
                try:
                    text = json.loads('"' + m3.group(1) + '"')
                    text = re.sub(r"\s+", " ", text).strip()
                except Exception:
                    pass
        # Запасной способ 2: мета-описание страницы.
        if len(text) < 200:
            m2 = re.search(
                r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']{80,})["\']',
                page,
                re.I,
            ) or re.search(
                r'<meta[^>]+content=["\']([^"\']{80,})["\'][^>]+name=["\']description["\']',
                page,
                re.I,
            )
            if m2:
                text = clean_text(m2.group(1))
    except Exception:
        text = ""
    return text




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




def detect_cities(text: str, allow_moscow: bool = True) -> list:
    """Находит упомянутые города в тексте. Ищем с начала слова,
    чтобы «тоОМСК» не засчитывался как Омск."""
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
            img = fetch_og_image(full_url, "")
            results.append({
                "title": title,
                "body": f"События и новости округа: {city_ru}.",
                "source_name": f"Подмосковье сегодня • {city_ru}",
                "source_url": full_url,
                "image_url": img,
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
            img = fetch_og_image(full_url, "")
            results.append({
                "title": title,
                "body": f"Городская лента новостей: {city_ru}.",
                "source_name": f"Regions.ru • {city_ru}",
                "source_url": full_url,
                "image_url": img,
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
            og_img = fetch_og_image(full_url, "")
            items.append({
                "title": title,
                "body": "Главные новости дня — эфир и репортажи Первого канала.",
                "source_name": "Первый канал",
                "source_url": full_url,
                "image_url": og_img,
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


            rss_img = extract_image(item, desc_raw)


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




def enrich_top(items: list, limit: int = ENRICH_LIMIT) -> None:
    """Для верхних новостей города подтягивает og-картинку и полный текст."""
    ok_img = 0
    ok_text = 0
    for item in items[:limit]:
        url = item.get("source_url", "")
        if not url.startswith("http"):
            continue
        if not item.get("image_url"):
            item["image_url"] = fetch_og_image(url, "")
        if item.get("image_url"):
            ok_img += 1
        content = fetch_full_text(url)
        # Полный текст записываем, только если он длиннее анонса из RSS.
        if content and len(content) > len(item.get("body", "")):
            item["content"] = content
        if item.get("content"):
            ok_text += 1
    print(
        f"Обогащение топ-{limit}: картинка у {ok_img}, полный текст у {ok_text}."
    )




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
        print(f"Город {city}: {len(items)} уникальных новостей, обогащаю топ-{ENRICH_LIMIT}...")
        enrich_top(items, ENRICH_LIMIT)
        news_records.extend(items[:60])


    combined = existing_ads + news_records
    with open("feed.json", "w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False)
    print(f"Всего сохранено в feed.json: {len(combined)}")




if __name__ == "__main__":
    main()
