# -*- coding: utf-8 -*-
"""Chạy trên GitHub Actions: đọc yêu cầu tìm máy từ biến môi trường, quét, gửi email.
Nhật ký (log) chỉ in số lượng — không in link, model hay email, vì log của kho public ai cũng xem được."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scraper  # noqa: E402
import mailer   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_urls(text):
    urls, seen_keys = [], set()
    for line in re.split(r"[\r\n]+", text or ""):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("http"):
            line = "https://" + line
        key = re.sub(r"^https?://(www\.)?", "", line).rstrip("/").lower()
        if key not in seen_keys:
            seen_keys.add(key)
            urls.append(line)
    return urls


def to_int(v, default):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def check_secrets():
    missing = [k for k in ("MAIL_TO", "SMTP_HOST", "SMTP_USER", "SMTP_PASS") if not os.environ.get(k, "").strip()]
    if missing:
        print("LỖI: Chưa tạo secret: %s" % ", ".join(missing))
        print("Vào Settings → Secrets and variables → Actions → New repository secret để tạo.")
        sys.exit(1)


def summarize_errors(log):
    kinds = {}
    for line in log:
        if "✖" in line:
            m = re.search(r"HTTP (\d{3})", line)
            k = "HTTP %s" % m.group(1) if m else ("hết thời gian chờ" if "timed out" in line.lower() else "khác")
            kinds[k] = kinds.get(k, 0) + 1
    return ", ".join("%d lỗi %s" % (v, k) for k, v in kinds.items())


def main():
    check_secrets()
    env = os.environ.get
    links_text = env("IN_LINKS", "")
    if not links_text.strip():  # không dán link -> dùng file links.txt trong kho
        p = os.path.join(ROOT, "links.txt")
        if os.path.exists(p):
            links_text = open(p, encoding="utf-8").read()
    urls = parse_urls(links_text)
    models = [m.strip() for m in re.split(r"[,;\n]+", env("IN_MODELS", "")) if m.strip()]
    brand = re.sub(r"\s+", " ", env("IN_BRAND", "")).strip()
    brand_only = bool(brand) and not models
    if brand_only:  # chỉ điền hãng -> tìm mọi máy của hãng
        models = [brand.upper()]
    elif brand:  # ghép hãng vào trước model, trừ khi đã gõ sẵn hãng trong model
        models = [m if m.upper().startswith(brand.upper() + " ") else "%s %s" % (brand.upper(), m) for m in models]
    yf, yt = to_int(env("IN_YEAR_FROM"), 1960), to_int(env("IN_YEAR_TO"), 2049)
    if yf > yt:
        yf, yt = yt, yf
    opts = {
        "max_pages": max(5, min(500, to_int(env("IN_MAX_PAGES"), 60))),
        "max_depth": 3,
        "delay": max(1.0, float(env("IN_DELAY") or 2)),
        "use_browser": env("IN_USE_BROWSER", "false").lower() == "true",
        "drop_unknown_year": env("IN_DROP_UNKNOWN", "false").lower() == "true",
        "brand_only": brand_only,
    }
    if not urls or not models:
        print("Thiếu link, hoặc thiếu cả thương hiệu lẫn model.")
        sys.exit(1)

    job = scraper.Job(urls, models, yf, yt, opts)
    print("Bắt đầu: %d website, %d model" % (len(urls), len(models)))
    scraper.run_job(job)
    err = summarize_errors(job.log)
    stats = "đã đọc %d trang" % job.pages_done + ("; " + err if err else "")
    print("Xong: %d kết quả, %s" % (len(job.results), stats))
    if job.pages_done == 0:
        print("GỢI Ý: Không đọc được trang nào. Website có thể chặn máy chủ hoặc cần bật 'Dùng trình duyệt thật'.")

    what = ("Hãng: %s (mọi model)" % models[0]) if brand_only else ("Model: %s" % ", ".join(models))
    criteria = "%s | Năm: %d–%d | %d website" % (what, yf, yt, len(urls))
    try:
        mailer.send_results(job.results, criteria, stats, job.site_stats)
    except Exception as e:
        name = type(e).__name__
        print("LỖI GỬI EMAIL (%s)." % name)
        if "Authentication" in name:
            print("→ Sai SMTP_USER hoặc SMTP_PASS. Với Gmail phải dùng Mật khẩu ứng dụng 16 ký tự, viết liền không dấu cách.")
        elif "gaierror" in name or "Connect" in name or "timeout" in str(e).lower():
            print("→ Sai SMTP_HOST hoặc SMTP_PORT (Gmail: smtp.gmail.com / 587).")
        else:
            print("→ Chi tiết: %s" % str(e)[:200])
        sys.exit(1)
    print("Đã gửi email.")


if __name__ == "__main__":
    main()
