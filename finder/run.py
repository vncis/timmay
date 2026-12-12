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
    urls = []
    for line in re.split(r"[\r\n]+", text or ""):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("http"):
            line = "https://" + line
        if line not in urls:
            urls.append(line)
    return urls


def to_int(v, default):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def main():
    env = os.environ.get
    links_text = env("IN_LINKS", "")
    if not links_text.strip():  # không dán link -> dùng file links.txt trong kho
        p = os.path.join(ROOT, "links.txt")
        if os.path.exists(p):
            links_text = open(p, encoding="utf-8").read()
    urls = parse_urls(links_text)
    models = [m.strip() for m in re.split(r"[,;\n]+", env("IN_MODELS", "")) if m.strip()]
    yf, yt = to_int(env("IN_YEAR_FROM"), 1960), to_int(env("IN_YEAR_TO"), 2049)
    if yf > yt:
        yf, yt = yt, yf
    opts = {
        "max_pages": max(5, min(500, to_int(env("IN_MAX_PAGES"), 60))),
        "max_depth": 3,
        "delay": 1.0,
        "use_browser": env("IN_USE_BROWSER", "false").lower() == "true",
        "drop_unknown_year": env("IN_DROP_UNKNOWN", "false").lower() == "true",
    }
    if not urls or not models:
        print("Thiếu link hoặc model.")
        sys.exit(1)

    job = scraper.Job(urls, models, yf, yt, opts)
    print("Bắt đầu: %d website, %d model" % (len(urls), len(models)))
    scraper.run_job(job)
    errors = sum(1 for l in job.log if "✖" in l)
    stats = "đã đọc %d trang, %d lỗi tải trang" % (job.pages_done, errors)
    print("Xong: %d kết quả, %s" % (len(job.results), stats))

    criteria = "Model: %s | Năm: %d–%d | %d website" % (", ".join(models), yf, yt, len(urls))
    mailer.send_results(job.results, criteria, stats)
    print("Đã gửi email.")


if __name__ == "__main__":
    main()
