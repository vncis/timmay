# -*- coding: utf-8 -*-
"""Tạo file Excel kết quả và gửi email."""
import io
import os
import smtplib
from html import escape
from email.message import EmailMessage

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

COLUMNS = [("STT", 6), ("Model", 14), ("Tiêu đề tin", 45), ("Năm SX", 9), ("Nước (vị trí máy)", 16),
           ("Giá niêm yết", 20), ("Đấu giá / Nhà bán", 18), ("SĐT di động", 22), ("Website", 22), ("Link xem máy", 60)]


def rows(results):
    for i, r in enumerate(results, 1):
        yield [i, r["model"], r["title"], r["year"], r["country"], r["price"], r["type"], r["mobile"], r["site"], r["url"]]


def build_excel(results, criteria):
    wb = Workbook()
    ws = wb.active
    ws.title = "Kết quả tìm máy"
    ws.append([criteria])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([c for c, _ in COLUMNS])
    for i, (_, w) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=2, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in rows(results):
        ws.append(row)
        c = ws.cell(row=ws.max_row, column=len(COLUMNS))
        c.hyperlink = row[-1]
        c.font = Font(color="0563C1", underline="single")
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = "A2:%s%d" % (get_column_letter(len(COLUMNS)), ws.max_row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_html(results, criteria):
    th = "".join('<th style="background:#1F4E79;color:#fff;padding:6px;border:1px solid #ccc">%s</th>' % c
                 for c, _ in COLUMNS)
    trs = []
    for row in rows(results):
        cells = [escape(str(v)) for v in row[:-1]]
        cells.append('<a href="%s">Mở xem</a>' % escape(row[-1], quote=True))
        trs.append("<tr>" + "".join('<td style="padding:5px;border:1px solid #ccc">%s</td>' % c for c in cells) + "</tr>")
    if not trs:
        trs = ['<tr><td colspan="%d" style="padding:8px">Không tìm thấy máy phù hợp.</td></tr>' % len(COLUMNS)]
    return ('<div style="font-family:Arial,sans-serif;font-size:13px"><p><b>%s</b></p>'
            '<table style="border-collapse:collapse">%s%s</table>'
            '<p style="color:#777">File Excel đính kèm có cùng danh sách.</p></div>') % (escape(criteria), "<tr>%s</tr>" % th, "".join(trs))


def send_results(results, criteria, stats=""):
    """Gửi kết quả. Người nhận CHỈ lấy từ GitHub Secret MAIL_TO — không có trong code, không nhận từ giao diện."""
    to_addr = os.environ["MAIL_TO"]
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT") or 587)
    user, password = os.environ["SMTP_USER"], os.environ["SMTP_PASS"]
    msg = EmailMessage()
    msg["Subject"] = "[Tìm máy] %d kết quả — %s" % (len(results), criteria)
    msg["From"] = "Tim May <%s>" % user
    msg["To"] = to_addr
    msg.set_content("Danh sách máy tìm được ở file Excel đính kèm.")
    msg.add_alternative(build_html(results, criteria + (" | " + stats if stats else "")), subtype="html")
    msg.add_attachment(build_excel(results, criteria), maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename="ket_qua_tim_may.xlsx")
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=30)
    else:
        server = smtplib.SMTP(host, port, timeout=30)
        server.starttls()
    with server:
        server.login(user, password)
        server.send_message(msg)
