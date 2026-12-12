# -*- coding: utf-8 -*-
"""Quét các website nhà cung cấp / đấu giá và lọc ra trang có máy cần tìm."""
import re
import time
import heapq
import threading
from urllib.parse import urljoin, urlparse, urldefrag, quote_plus
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

import extract as ex

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}

SKIP_EXT = re.compile(r"\.(jpg|jpeg|png|gif|webp|svg|pdf|zip|mp4|mov|css|js|ico|xml|docx?|xlsx?)(\?|$)", re.I)
SKIP_PATH = re.compile(r"(login|logout|signin|sign-in|register|cart|checkout|account|privacy|terms|"
                       r"cookie|facebook\.com|twitter|linkedin|instagram|youtube|mailto:|javascript:|tel:)", re.I)
PAGINATION = re.compile(r"([?&](page|p|pg|pagenum|offset|start)=\d+|/page/\d+|next|›|»|trang)", re.I)
CATEGORY = re.compile(r"(search|result|listing|inventory|stock|equipment|machinery|machine|for-sale|forsale|"
                      r"used|catalog|lot|auction|excavator|roller|compactor|paver|loader|dozer|grader|"
                      r"crane|truck|construction|earthmoving|bagger|walze)", re.I)


class Job:
    """Trạng thái một lượt tìm kiếm (để giao diện hiển thị tiến độ)."""

    def __init__(self, urls, models, year_from, year_to, opts):
        self.urls, self.models = urls, models
        self.year_from, self.year_to = year_from, year_to
        self.opts = opts
        self.results, self.log = [], []
        self.pages_done = 0
        self.done = False
        self.email_status = ""
        self.lock = threading.Lock()
        self.seen_result_urls = set()

    def say(self, msg):
        with self.lock:
            self.log.append(time.strftime("%H:%M:%S ") + msg)
            self.log = self.log[-300:]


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
        ctype = r.headers.get("content-type", "")
        if r.status_code >= 400 or "html" not in ctype.lower():
            raise RuntimeError("HTTP %s %s" % (r.status_code, ctype[:30]))
        r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
        return r.url, r.text

    def _get_browser(self, url):
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(headless=True)
            self._ctx = self._browser.new_context(user_agent=UA, locale="en-US")
        page = self._ctx.new_page()
        try:
            page.goto(url, timeout=45000, wait_until="domcontentloaded")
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


# ------------------------------------------------------------------ phân tích trang
def page_text(soup):
    for t in soup(["script", "style", "noscript", "svg", "iframe"]):
        t.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def same_site(a, b):
    ha, hb = urlparse(a).netloc.lower(), urlparse(b).netloc.lower()
    strip = lambda h: h[4:] if h.startswith("www.") else h
    return strip(ha) == strip(hb)


def year_ok(y, job):
    if y is None:
        return not job.opts.get("drop_unknown_year")
    return job.year_from <= y <= job.year_to


def analyse(job, url, html, model_res, depth, push):
    soup = BeautifulSoup(html, "lxml")
    title = clean(soup.title.get_text()) if soup.title else ""
    h1 = clean(soup.find("h1").get_text()) if soup.find("h1") else ""
    tel_links = [a["href"][4:] for a in soup.select('a[href^="tel:"]')]
    links = []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(url, a["href"]))[0]
        if href.startswith("http") and same_site(href, url) and not SKIP_EXT.search(href) and not SKIP_PATH.search(href):
            links.append((href, clean(a.get_text(" "))[:200]))
    text = page_text(soup)

    # Liên kết dẫn tới máy đúng model -> ưu tiên quét
    model_links = 0
    for href, anchor in links:
        hit = next((m for m, r in model_res if r.search(anchor) or r.search(href.replace("-", " ").replace("_", " "))), None)
        if hit:
            y = re.search(r"\b%s\b" % ex.YEAR_RE, anchor)
            if y and not (job.year_from <= int(y.group(1)) <= job.year_to):
                continue  # năm ghi ngay trên tiêu đề nằm ngoài khoảng -> bỏ
            model_links += 1
            push(href, depth + 1, 0)
        elif depth < job.opts["max_depth"]:
            if PAGINATION.search(href) or PAGINATION.search(anchor):
                push(href, depth + 1, 1)
            elif CATEGORY.search(href) or CATEGORY.search(anchor):
                push(href, depth + 1, 2)

    # Trang này có phải trang chi tiết của máy cần tìm?
    head = title + " " + h1
    matched = next((m for m, r in model_res if r.search(head)), None)
    # Trang danh sách: nhiều link tới máy, hoặc model chỉ xuất hiện trong link chứ không ở tiêu đề trang
    is_listing = model_links >= 3 or (model_links >= 1 and not matched)
    if not matched and not is_listing:
        matched = next((m for m, r in model_res if r.search(text[:6000])), None)
    if not matched or is_listing:
        return
    r = dict(model_res)[matched]
    year = ex.find_year(text, head, r)
    if not year_ok(year, job):
        return
    country = ex.find_country(url, text)
    with job.lock:
        if url in job.seen_result_urls:
            return
        job.seen_result_urls.add(url)
        job.results.append({
            "model": matched,
            "title": (h1 or title)[:150],
            "year": year or "?",
            "country": country,
            "price": ex.find_price(text),
            "type": ex.seller_type(url, text),
            "mobile": ", ".join(ex.find_mobiles(text, tel_links, country)),
            "url": url,
            "site": urlparse(url).netloc.replace("www.", ""),
        })
    job.say("✔ Tìm thấy: %s — %s" % (matched, url))


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ------------------------------------------------------------------ quét một website
def crawl_site(job, start_url, model_res):
    fetcher = Fetcher(job.opts.get("use_browser"))
    queue, seen, counter = [], set(), [0]

    def push(u, depth, prio):
        if u not in seen and len(seen) < job.opts["max_pages"] * 6:
            seen.add(u)
            counter[0] += 1
            heapq.heappush(queue, (prio, depth, counter[0], u))

    for u in expand_templates(start_url, job):
        push(u, 0, 0)
    fetched = 0
    host = urlparse(start_url).netloc
    job.say("→ Bắt đầu quét %s" % host)
    try:
        while queue and fetched < job.opts["max_pages"]:
            prio, depth, _, url = heapq.heappop(queue)
            try:
                final, html = fetcher.get(url)
            except Exception as e:
                job.say("  ✖ Lỗi tải %s (%s)" % (url[:90], str(e)[:60]))
                continue
            fetched += 1
            with job.lock:
                job.pages_done += 1
            try:
                analyse(job, final, html, model_res, depth, push)
            except Exception as e:
                job.say("  ✖ Lỗi phân tích %s (%s)" % (url[:90], str(e)[:60]))
            time.sleep(job.opts.get("delay", 1.0))
    finally:
        fetcher.close()
    job.say("■ Xong %s: đã đọc %d trang" % (host, fetched))


def expand_templates(url, job):
    """Cho phép link mẫu: https://site.com/search?q={model}&yf={year_from}&yt={year_to}"""
    if "{model}" not in url:
        return [url.replace("{year_from}", str(job.year_from)).replace("{year_to}", str(job.year_to))]
    return [url.replace("{model}", quote_plus(m)).replace("{year_from}", str(job.year_from))
            .replace("{year_to}", str(job.year_to)) for m in job.models]


def run_job(job):
    model_res = [(m, ex.model_pattern(m)) for m in job.models if ex.model_pattern(m)]
    workers = 2 if job.opts.get("use_browser") else min(6, max(1, len(job.urls)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda u: crawl_site(job, u, model_res), job.urls))
    job.results.sort(key=lambda r: (r["model"], -(r["year"] if isinstance(r["year"], int) else 0)))
    job.say("HOÀN TẤT: %d máy phù hợp, %d trang đã đọc." % (len(job.results), job.pages_done))
