# -*- coding: utf-8 -*-
"""Quét các website nhà cung cấp / đấu giá và lọc ra trang có máy cần tìm."""
import re
import time
import heapq
import threading
from urllib.parse import urljoin, urlparse, urldefrag, quote_plus, urlencode, unquote, parse_qsl

import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

import extract as ex

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

# Trang tìm kiếm đã kiểm tra của một số website (host -> link mẫu)
KNOWN_SEARCH = {
    "pickles.com.au": "https://www.pickles.com.au/used/search/items?search={model}",
}
# Website không có ô tìm kiếm: bắt đầu từ các trang danh mục (host -> danh sách link)
KNOWN_STARTS = {
    "jencorp.net": ["https://www.jencorp.net/en/net/model/list.html?id=%s" % i for i in
                    (1001, 1010, 1002, 1003, 1005, 115537, 115540, 115538, 1006, 1004, 1007)],
}

# Mascus: trang tìm kiếm (search.html) bị cấm robot -> dùng trang danh sách theo nhóm máy + hãng (được phép)
MASCUS_CATS = ["asfaltadoras", "compactadores-de-suelo", "rodillos-de-un-solo-tambor", "rodillos-de-doble-tambor",
               "rodillos-combinados", "rodillos-sobre-neumaticos", "otros-rodillos", "excavadoras-de-cadenas",
               "excavadoras-de-ruedas", "mini-excavadoras---7t", "excavadoras-7t-12t", "cargadoras-sobre-ruedas",
               "minicargadoras", "buldozer-sobre-oruga", "niveladoras", "maquinas-moledoras-de-asfalto-en-frio"]


def mascus_starts(models):
    brands = sorted({re.sub(r"[^a-z0-9]+", "-", m.brand_text.lower()).strip("-") for m in models if m.brand_text})
    return ["https://www.mascus.es/construccion/%s/%s" % (c, b) for b in brands for c in MASCUS_CATS]


SKIP_EXT = re.compile(r"\.(jpg|jpeg|png|gif|webp|svg|pdf|zip|mp4|mov|css|js|ico|xml|docx?|xlsx?)(\?|$)", re.I)
SKIP_PATH = re.compile(r"(login|logout|signin|sign-in|register|cart|checkout|account|privacy|terms|"
                       r"cookie|facebook\.com|twitter|linkedin|instagram|youtube|mailto:|javascript:|tel:|"
                       r"careers|about-us|contact|news|blog|faq|help|inquiry|enquiry|quote-request|request-quote|"
                       r"/print|download|share|wishlist|favou?rite|compare)", re.I)
PAGINATION = re.compile(r"([?&](p|pg|pn|[a-z_]*(page|offset|start)[a-z_]*)=\d+|/page/\d+|\bnext\b|›|»|次へ|次のページ)", re.I)
JS_HINT = re.compile(r"(no results? found|no items? found|0 items|loading\.\.\.|now loading|enable javascript|"
                     r"javascript is (disabled|required)|読み込み中|該当する.*ありません)", re.I)
PAGE_ANCHOR = re.compile(r"^\s*(\d{1,3}|>|>>|›|»|next|次へ)\s*$", re.I)
CATEGORY = re.compile(r"(search|result|listing|inventory|stock|equipment|machinery|machine|for-sale|forsale|"
                      r"used|catalog|lot|auction|excavator|roller|compactor|paver|loader|dozer|grader|"
                      r"crane|truck|construction|earthmoving|lift|boom|bagger|walze|list|category|categories|stock|"
                      r"type|kind|genre|class|all items|new arrival)", re.I)
SEARCH_NAMES = ("q", "query", "search", "keyword", "keywords", "kw", "k", "s", "term", "searchtext",
                "searchterm", "freetext", "text", "search_query", "searchquery")


class FetchError(Exception):
    def __init__(self, status, retry_after=None):
        super().__init__("HTTP %s" % status)
        self.status, self.retry_after = status, retry_after


class Job:
    def __init__(self, urls, models, year_from, year_to, opts):
        self.urls, self.models = urls, models
        self.year_from, self.year_to = year_from, year_to
        self.opts = opts
        self.results, self.log = [], []
        self.pages_done = 0
        self.site_stats = {}
        self.done = False
        self.lock = threading.Lock()
        self.seen_result_urls = set()

    def say(self, msg):
        with self.lock:
            self.log.append(time.strftime("%H:%M:%S ") + msg)


# ------------------------------------------------------------------ tải trang
class Fetcher:
    def __init__(self, use_browser=False):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.use_browser = use_browser
        self._pw = self._browser = None

    def get(self, url):
        if self.use_browser:
            return self._get_browser(url)
        r = self.session.get(url, timeout=25, allow_redirects=True)
        if r.status_code >= 400:
            ra = r.headers.get("Retry-After", "")
            raise FetchError(r.status_code, int(ra) if ra.isdigit() else None)
        if "html" not in r.headers.get("content-type", "html").lower():
            raise FetchError("không phải trang web")
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding
        return r.url, r.text

    def _get_browser(self, url):
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            try:  # trên máy văn phòng: dùng Chrome đã cài sẵn nếu có
                self._browser = self._pw.chromium.launch(headless=True, channel="chrome")
            except Exception:
                self._browser = self._pw.chromium.launch(headless=True)
            self._ctx = self._browser.new_context(user_agent=UA, locale="en-US")
        page = self._ctx.new_page()
        try:
            resp = page.goto(url, timeout=45000, wait_until="domcontentloaded")
            if resp and resp.status >= 400:
                raise FetchError(resp.status)
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            return page.url, page.content()
        finally:
            page.close()

    def close(self):
        try:
            if self._browser:
                self._browser.close()
                self._pw.stop()
        except Exception:
            pass


# ------------------------------------------------------------------ tiện ích
def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def bare_host(u):
    h = urlparse(u).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def same_site(a, b):
    return bare_host(a) == bare_host(b)


def is_homepage(u):
    path = urlparse(u).path.strip("/")
    return path == "" or re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", path, re.I) is not None


def find_search_template(url, html):
    """Tìm ô tìm kiếm (form GET) trên trang chủ -> link mẫu chứa {model}."""
    soup = BeautifulSoup(html, "lxml")
    for form in soup.find_all("form"):
        if (form.get("method") or "get").lower() != "get":
            continue
        field = None
        for inp in form.find_all("input"):
            name = (inp.get("name") or "").strip()
            typ = (inp.get("type") or "text").lower()
            if not name:
                continue
            if typ == "search" or (typ == "text" and name.lower() in SEARCH_NAMES):
                field = name
                break
        if not field:
            continue
        params = []
        for inp in form.find_all("input"):
            n, t = inp.get("name"), (inp.get("type") or "text").lower()
            if n and n != field and t == "hidden":
                params.append((n, inp.get("value", "")))
        action = urljoin(url, form.get("action") or url)
        if not same_site(action, url):
            continue
        qs = urlencode(params + [(field, "MODELX")])
        sep = "&" if "?" in action else "?"
        return (action + sep + qs).replace("MODELX", "{model}")
    return None


IGNORE_PARAMS = {"lang", "language", "page", "photo", "img", "image", "tab", "view", "sort", "ref", "utm_source",
                 "utm_medium", "utm_campaign", "model", "maker", "brand"}


def same_item(href, url):
    """Link trỏ về chính máy đang xem (bản tiếng khác, ảnh, nút đặt giá...)?"""
    a, b = urlparse(href), urlparse(url)
    strip = lambda p: re.sub(r"/(en|jp|ja|de|fr|nl|es|it|cn|zh|ko|vi)(?=/)", "", p.lower()).rstrip("/")
    if a.path == b.path and a.query == b.query:
        return True
    qa = {k.lower(): v for k, v in parse_qsl(a.query) if k.lower() not in IGNORE_PARAMS and len(v) >= 4}
    qb = {k.lower(): v for k, v in parse_qsl(b.query) if k.lower() not in IGNORE_PARAMS and len(v) >= 4}
    if qa and qa == qb:
        return True  # cùng mã lô / mã máy (vd lotno=26CK0556)
    return bool(qb) and strip(a.path) == strip(b.path) and any(qa.get(k) == v for k, v in qb.items())


def make_title(model, head, text, fallback):
    if model.core.search(head):
        return fallback[:150]
    m = model.core.search(text)  # tiêu đề trang không có model (vd "JEN AUCTION") -> lấy đoạn quanh model
    if m:
        before = text[max(0, m.start() - 40): m.start()]
        before = before.split(" ", 1)[1] if " " in before and m.start() > 40 else before
        after = text[m.end(): m.end() + 40].rsplit(" ", 1)[0]
        return clean(before + text[m.start():m.end()] + after)[:150]
    return fallback[:150]


def year_ok(y, job):
    if y is None:
        return not job.opts.get("drop_unknown_year")
    return job.year_from <= y <= job.year_to


# ------------------------------------------------------------------ phân tích trang
def analyse(job, url, html, models, depth, push, explore, st=None):
    soup = BeautifulSoup(html, "lxml")
    title = clean(soup.title.get_text()) if soup.title else ""
    h1 = clean(soup.find("h1").get_text()) if soup.find("h1") else ""
    tel_links = [a["href"][4:] for a in soup.select('a[href^="tel:"]')]
    links = []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(url, a["href"]))[0]
        if href.startswith("http") and same_site(href, url) and not SKIP_EXT.search(urlparse(href).path) \
                and not SKIP_PATH.search(urlparse(href).path):
            # chữ của link = chữ hiển thị + mô tả ảnh (alt) + title/aria-label (ô danh mục chỉ có hình)
            extra = " ".join(filter(None, [a.get("title"), a.get("aria-label")] +
                                    [i.get("alt") or i.get("title") for i in a.find_all("img")]))
            links.append((href, clean(a.get_text(" ") + " " + extra)[:200]))
    for t in soup(["script", "style", "noscript", "svg", "iframe"]):
        t.decompose()
    text = clean(soup.get_text(" "))
    if st is not None and (len(links) < 12 or JS_HINT.search(text[:20000])):
        st["js_hint"] = True

    model_links = 0
    for href, anchor in links:
        pu = urlparse(href)
        href_words = re.sub(r"[-_/=&?]+", " ", unquote(pu.path + " " + pu.query))
        hit = next((m for m in models if m.in_link(anchor) or m.in_link(href_words)), None)
        if hit and same_item(href, url):
            continue
        if hit:
            y = re.search(r"\b%s\b" % ex.YEAR_RE, anchor + " " + href_words)
            if y and not (job.year_from <= int(y.group(1)) <= job.year_to):
                continue
            model_links += 1
            push(href, depth + 1, 0)
        elif depth < job.opts["max_depth"]:
            if PAGINATION.search(href) or PAGINATION.search(anchor) or PAGE_ANCHOR.match(anchor):
                push(href, depth + 1, 1)
            elif explore and any(m.brand and (m.brand.search(anchor) or m.brand.search(href_words)) for m in models):
                push(href, depth + 1, 1)  # trang theo hãng (vd /construction/asphalt-pavers/dynapac) -> ưu tiên
            elif explore and (CATEGORY.search(href) or CATEGORY.search(anchor)):
                push(href, depth + 1, 2)

    head = title + " " + h1
    matched, where = None, None
    for m in models:
        where = m.in_page(head, text)
        if where:
            matched = m
            break
    # Trang chi tiết có bảng thông số "Year of manufacture: 2010", "Model: ..." ở phần đầu.
    # Trang chi tiết thường kèm khối "máy tương tự" có link cùng model -> không được coi là trang danh sách.
    detail_signals = bool(re.search(r"(?:%s)\s*[:\-]?\s*(?:[^\W\d]+\s+){0,2}%s\b" % (ex.YEAR_LABELS, ex.YEAR_RE),
                                    text[:8000], re.I)) \
        or bool(re.search(r"\b(model|modell|mod[eè]le|modelo|type)\s*:|marca\s*/\s*modelo|brand\s*/\s*model", text[:8000], re.I))
    if matched and matched.brand_only:
        # Chỉ tìm theo hãng: trang danh sách có rất nhiều link cùng hãng; trang máy có bảng thông số và ít link "máy tương tự"
        is_listing = where != "head" or not detail_signals or model_links >= 8
    elif where == "head":
        is_listing = model_links >= 3 and not detail_signals
    else:
        is_listing = model_links >= 1
    if not matched or is_listing:
        return model_links
    year = ex.find_year(text, head, matched.core)
    if not year_ok(year, job):
        return model_links
    country = ex.find_country(url, text)
    with job.lock:
        if url in job.seen_result_urls:
            return model_links
        job.seen_result_urls.add(url)
        job.results.append({
            "model": matched.name,
            "title": make_title(matched, head, text, h1 or title),
            "year": year or "?",
            "country": country,
            "price": ex.find_price(text),
            "type": ex.seller_type(url, text),
            "mobile": ", ".join(ex.find_mobiles(text, tel_links, country)),
            "url": url,
            "site": bare_host(url),
        })
        if st is not None:
            st["found"] = st.get("found", 0) + 1
    return model_links + 1


# ------------------------------------------------------------------ quét một website
def crawl_site(job, start_url, models):
    host = bare_host(start_url)
    st = {"pages": 0, "errors": {}, "note": "", "mode": ""}
    with job.lock:
        job.site_stats[start_url] = st
    fetcher = Fetcher(job.opts.get("use_browser"))
    queue, seen, counter = [], set(), [0]
    delay = job.opts.get("delay", 2.0)
    limited = [0]

    def push(u, depth, prio):
        if u not in seen and len(seen) < job.opts["max_pages"] * 8:
            seen.add(u)
            counter[0] += 1
            heapq.heappush(queue, (prio, depth, counter[0], u))

    def fetch(url):
        """Tải trang; gặp 429/503 thì chờ rồi thử lại một lần."""
        for attempt in range(2):
            try:
                return fetcher.get(url)
            except FetchError as e:
                if e.status in (429, 503) and attempt == 0:
                    limited[0] += 1
                    time.sleep(min(e.retry_after or 20, 60))
                    continue
                raise

    def err(e):
        if isinstance(e, FetchError) and e.status == 404 and st["mode"].startswith("danh sách Mascus"):
            return  # nhóm máy không có tin của hãng này -> không phải lỗi
        k = "HTTP %s" % e.status if isinstance(e, FetchError) else (
            "hết thời gian chờ" if "timed out" in str(e).lower() else "không kết nối được")
        st["errors"][k] = st["errors"].get(k, 0) + 1
        job.say("✖ %s" % k)

    # 1) Xác định điểm bắt đầu: link mẫu {model} > trang tìm kiếm đã biết > ô tìm kiếm trên trang chủ > quét dò
    explore = True
    if "{model}" in start_url:
        starts, explore, st["mode"] = expand_templates(start_url, job), False, "link tìm kiếm"
    elif re.match(r"mascus\.", host) and mascus_starts(models):
        starts, explore, st["mode"] = mascus_starts(models), False, "danh sách Mascus theo hãng"
    elif host in KNOWN_STARTS:
        starts, explore, st["mode"] = KNOWN_STARTS[host], False, "các trang danh mục của website"
    elif host in KNOWN_SEARCH:
        starts, explore, st["mode"] = expand_templates(KNOWN_SEARCH[host], job), False, "trang tìm kiếm của website"
    elif is_homepage(start_url):
        starts = [start_url]
        try:
            final, html = fetch(start_url)
            st["pages"] += 1
            tpl = find_search_template(final, html)
            if tpl:
                starts, explore, st["mode"] = expand_templates(tpl, job), False, "ô tìm kiếm trên trang chủ"
            else:
                st["mode"] = "dò từ trang chủ"
        except Exception as e:
            err(e)
            st["note"] = "Không mở được trang chủ"
    else:
        starts, st["mode"] = [start_url], "dò từ link đã cho"
    for u in starts:
        push(u, 0, 0)

    hits = [0]
    fetched = 0
    limit = max(job.opts["max_pages"], 120) if st["mode"].startswith("danh sách Mascus") else job.opts["max_pages"]
    try:
        while queue and fetched < limit:
            if limited[0] >= 3:
                st["note"] = "Website giới hạn truy cập (429) — đã dừng để tránh bị chặn"
                break
            _, depth, _, url = heapq.heappop(queue)
            try:
                final, html = fetch(url)
            except Exception as e:
                err(e)
                continue
            fetched += 1
            st["pages"] += 1
            with job.lock:
                job.pages_done += 1
            try:
                hits[0] += analyse(job, final, html, models, depth, push, explore, st) or 0
            except Exception as e:
                job.say("✖ lỗi phân tích (%s)" % type(e).__name__)
            time.sleep(delay)
    finally:
        fetcher.close()

    # 3) Không thấy dấu vết model nào -> có thể trang hiện máy bằng JavaScript: thử lại bằng trình duyệt thật
    if hits[0] == 0 and fetched > 0 and st.get("js_hint") and not job.opts.get("use_browser") and browser_available() \
            and job.opts.get("auto_browser", True):
        st["mode"] += " + trình duyệt thật"
        bf = Fetcher(use_browser=True)
        queue.clear(); seen.clear()
        for u in starts:
            push(u, 0, 0)
        n = 0
        try:
            while queue and n < min(25, job.opts["max_pages"]):
                _, depth, _, url = heapq.heappop(queue)
                try:
                    final, html = bf.get(url)
                except Exception as e:
                    err(e)
                    continue
                n += 1
                st["pages"] += 1
                with job.lock:
                    job.pages_done += 1
                try:
                    analyse(job, final, html, models, depth, push, explore, st)
                except Exception as e:
                    job.say("✖ lỗi phân tích (%s)" % type(e).__name__)
                time.sleep(delay)
        finally:
            bf.close()
    if not st["note"] and fetched == 0 and st["errors"]:
        st["note"] = "Website chặn hoặc không truy cập được"


def browser_available():
    try:
        import playwright  # noqa: F401
        return True
    except Exception:
        return False


def expand_templates(url, job):
    url = url.replace("{year_from}", str(job.year_from)).replace("{year_to}", str(job.year_to))
    if "{model}" not in url:
        return [url]
    return [url.replace("{model}", quote_plus(m)) for m in job.models]


def run_job(job):
    models = [m for m in (ex.Model(x, job.opts.get("brand_only", False)) for x in job.models) if m.ok()]
    workers = 2 if job.opts.get("use_browser") else min(6, max(1, len(job.urls)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda u: crawl_site(job, u, models), job.urls))
    for st in job.site_stats.values():
        st.setdefault("found", 0)
    job.results.sort(key=lambda r: (r["model"], -(r["year"] if isinstance(r["year"], int) else 0)))
