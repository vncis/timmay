# -*- coding: utf-8 -*-
"""Trích xuất thông tin máy từ một trang web: model, năm, giá, nước, loại người bán, SĐT di động."""
import re
from urllib.parse import urlparse

try:
    import phonenumbers
    from phonenumbers import PhoneNumberType
except Exception:  # thư viện tuỳ chọn
    phonenumbers = None

YEAR_RE = r"(19[6-9]\d|20[0-4]\d)"

# ---------------------------------------------------------------- model
def model_pattern(model: str):
    """'HD 12 VV' -> regex khớp 'HD12VV', 'hd-12 vv'... Không khớp HD120 khi gõ HD12."""
    chunks = re.findall(r"[A-Za-z]+|\d+", model)
    if not chunks:
        return None
    body = r"[\s\-_/.]?".join(re.escape(c) for c in chunks)
    tail = r"(?!\d)" if chunks[-1].isdigit() else r"(?![a-z])"
    return re.compile(r"(?<![a-z0-9])" + body + tail, re.I)


# ---------------------------------------------------------------- năm
YEAR_LABELS = (r"year\s*of\s*manufacture|manufacture\s*year|year\s*built|build\s*year|"
               r"model\s*year|year|yom|baujahr|ann[ée]e|bouwjaar|anno|a[ñn]o|"
               r"n[ăa]m\s*s[ảa]n\s*xu[ấa]t|年式|年份|製造年|연식")


def find_year(text: str, title: str, model_re):
    m = re.search(r"(?:%s)\s*[:\-]?\s*(?:\w+\s*){0,2}?%s\b" % (YEAR_LABELS, YEAR_RE), text, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"\b%s\b" % YEAR_RE, title or "")
    if m:
        return int(m.group(1))
    if model_re:
        for mm in model_re.finditer(text):
            seg = text[max(0, mm.start() - 60): mm.end() + 60]
            y = re.search(r"\b%s\b" % YEAR_RE, seg)
            if y:
                return int(y.group(1))
    return None


# ---------------------------------------------------------------- giá
CUR = r"(?:AUD|USD|EUR|GBP|JPY|NZD|CAD|SGD|CNY|KRW|VND|US\$|AU\$|A\$|NZ\$|C\$|\$|€|£|¥|￥|₩)"
NUM = r"\d{1,3}(?:[,.\s]\d{3})+(?:[.,]\d{1,2})?|\d{3,9}(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(r"(%s\s?(?:%s)(?:\s?(?:\+\s?)?(?:GST|VAT|ex|inc|excl|incl|AUD|USD|EUR)\b\.?)*|(?:%s)\s?%s)"
                      % (CUR, NUM, NUM, r"(?:AUD|USD|EUR|GBP|JPY|NZD|CAD|円|万円)"), re.I)
PRICE_LABELS = (r"price|asking|current\s*bid|starting\s*bid|buy\s*now|preis|prix|prijs|prezzo|"
                r"precio|gi[áa]|価格|販売価格|가격")
POA_RE = re.compile(r"\b(POA|price on application|call for price|contact for price|enquire for price|"
                    r"price on request|auf anfrage|sur demande|precio a consultar|consultar precio|"
                    r"pregunte el precio|solicitar precio|precio bajo petici[óo]n)\b", re.I)


def find_price(text: str):
    m = re.search(r"(?:%s)\s*[:\-]?\s*(?:[A-Za-z]{0,6}\s*){0,2}?(%s)" % (PRICE_LABELS, PRICE_RE.pattern), text, re.I)
    if m:
        return clean_space(m.group(1))
    m = PRICE_RE.search(text)
    if m:
        return clean_space(m.group(1))
    m = POA_RE.search(text)
    if m:
        return "Liên hệ (" + m.group(1) + ")"
    return ""


def clean_space(s):
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- đấu giá hay bán trực tiếp
AUCTION_DOMAINS = ("pickles", "ritchiebros", "rbauction", "ironplanet", "grays", "sbauction",
                   "smithbroughton", "manheim", "lloydsauctions", "euroauctions", "troostwijk",
                   "bidspotter", "proxibid", "govdeals", "allsurplus", "purplewave", "auction",
                   "hilco", "surplex", "jencorp", "klaravik", "vavato", "bva-auctions", "yahoo.co.jp", "aucnet")
AUCTION_WORDS = re.compile(r"\b(current bid|place (a )?bid|bid now|bidding|lot\s*(no|#|number)|auction ends|"
                           r"closing|starting bid|reserve|buyer'?s premium|auction|đấu giá|オークション|入札)\b", re.I)


def seller_type(url: str, text: str):
    host = urlparse(url).netloc.lower()
    if any(d in host for d in AUCTION_DOMAINS):
        return "Đấu giá"
    hits = len(AUCTION_WORDS.findall(text))
    return "Đấu giá" if hits >= 3 else "Nhà bán trực tiếp"


# ---------------------------------------------------------------- nước
COUNTRIES = {
    "Úc": ["australia", "nsw", "new south wales", "queensland", "qld", "victoria", "vic",
           "western australia", "south australia", "tasmania", "northern territory", "sydney",
           "melbourne", "brisbane", "perth", "adelaide", "darwin"],
    "Nhật Bản": ["japan", "japón", "tokyo", "osaka", "yokohama", "nagoya", "日本", "chiba", "narita", "saitama", "kanagawa",
                 "hokkaido", "fukuoka", "kobe", "hyogo", "aichi", "ibaraki", "tochigi", "gunma", "shizuoka",
                 "hiroshima", "sendai", "miyagi", "niigata", "okayama", "kumamoto"],
    "Hàn Quốc": ["korea", "seoul", "busan", "incheon"],
    "Trung Quốc": ["china", "shanghai", "beijing", "guangzhou", "shenzhen"],
    "Mỹ": ["united states", "usa", "u.s.a", "texas", "california", "florida", "estados unidos"],
    "Canada": ["canada", "canadá", "ontario", "alberta", "british columbia"],
    "New Zealand": ["new zealand", "auckland", "christchurch"],
    "Anh": ["united kingdom", "england", "scotland", "wales", "uk", "reino unido", "irlanda del norte"],
    "Đức": ["germany", "deutschland", "alemania"],
    "Hà Lan": ["netherlands", "nederland", "holland", "países bajos", "paises bajos", "holanda"],
    "Bỉ": ["belgium", "belgique", "belgië", "bélgica", "belgica"],
    "Pháp": ["france", "francia"],
    "Ý": ["italy", "italia"],
    "Tây Ban Nha": ["spain", "españa", "espana"],
    "Ba Lan": ["poland", "polska", "polonia"],
    "Thụy Điển": ["sweden", "sverige", "suecia"],
    "Đan Mạch": ["denmark", "danmark", "dinamarca"],
    "Na Uy": ["norway", "norge", "noruega"],
    "Phần Lan": ["finland", "suomi", "finlandia"],
    "Áo": ["austria", "österreich"],
    "Thụy Sĩ": ["switzerland", "schweiz", "suiza"],
    "Séc": ["czech republic", "czechia", "república checa", "republica checa", "chequia"],
    "Singapore": ["singapore"],
    "Malaysia": ["malaysia"],
    "Thái Lan": ["thailand"],
    "Indonesia": ["indonesia"],
    "Philippines": ["philippines"],
    "UAE": ["united arab emirates", "uae", "dubai"],
    "Đài Loan": ["taiwan"],
    "Hồng Kông": ["hong kong"],
    "Nam Phi": ["south africa"],
    "Việt Nam": ["vietnam", "viet nam", "việt nam"],
    "Litva": ["lithuania", "lituania", "kaunas", "vilnius"], "Latvia": ["latvia", "letonia", "riga"],
    "Estonia": ["estonia", "tallinn"], "Romania": ["romania", "rumanía", "rumania"], "Hungary": ["hungary", "hungría", "hungria"],
    "Ukraine": ["ukraine", "ucrania", "kyiv", "kiev"], "Thổ Nhĩ Kỳ": ["turkey", "türkiye", "turquía", "istanbul"],
    "Bồ Đào Nha": ["portugal"], "Hy Lạp": ["greece", "grecia"], "Ireland": ["ireland", "irlanda"],
    "Slovakia": ["slovakia", "eslovaquia"], "Slovenia": ["slovenia", "eslovenia"], "Croatia": ["croatia", "croacia"],
    "Bulgaria": ["bulgaria"], "Serbia": ["serbia"], "Ấn Độ": ["india"], "Ả Rập Xê Út": ["saudi arabia"],
}
TLD = {"au": "Úc", "jp": "Nhật Bản", "kr": "Hàn Quốc", "cn": "Trung Quốc", "nz": "New Zealand",
       "uk": "Anh", "de": "Đức", "nl": "Hà Lan", "be": "Bỉ", "fr": "Pháp", "it": "Ý", "es": "Tây Ban Nha",
       "pl": "Ba Lan", "se": "Thụy Điển", "dk": "Đan Mạch", "no": "Na Uy", "fi": "Phần Lan", "at": "Áo",
       "ch": "Thụy Sĩ", "cz": "Séc", "sg": "Singapore", "my": "Malaysia", "th": "Thái Lan",
       "id": "Indonesia", "ph": "Philippines", "ae": "UAE", "tw": "Đài Loan", "hk": "Hồng Kông",
       "za": "Nam Phi", "ca": "Canada", "us": "Mỹ", "vn": "Việt Nam", "lt": "Litva", "lv": "Latvia",
       "ee": "Estonia", "ro": "Romania", "hu": "Hungary", "ua": "Ukraine", "tr": "Thổ Nhĩ Kỳ", "pt": "Bồ Đào Nha",
       "gr": "Hy Lạp", "ie": "Ireland", "sk": "Slovakia", "si": "Slovenia", "hr": "Croatia", "bg": "Bulgaria"}
COUNTRY_TO_ISO = {v: k.upper() for k, v in TLD.items()}
COUNTRY_TO_ISO["Anh"] = "GB"
LOC_LABELS = (r"pa[ií]s|ubicaci[óo]n\s*de\s*la\s*m[áa]quina|delivery\s*yard|yard|machine\s*location|item\s*location|location|located\s*(?:in|at)?|country|standort|"
              r"land|lieu|pays|locatie|ubicaci[óo]n|v[ịi]\s*tr[íi]|所在地|保管場所|위치")


def _match_country(s: str):
    s = " " + s.lower() + " "
    best = None
    for vn, keys in COUNTRIES.items():
        for k in keys:
            m = re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", s)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), vn)
    return best[1] if best else None


HOST_COUNTRY = {"jencorp.net": "Nhật Bản", "pickles.com.au": "Úc"}


def find_country(url: str, text: str):
    host = urlparse(url).netloc.lower()
    if "mascus." in host:  # Mascus: đọc đúng khối "Ubicación de la máquina ... País ..." (tránh chữ España trên menu)
        for pat in (r"pa[ií]s\s*[:\-]?\s*(.{0,40})", r"ubicaci[óo]n\s*de\s*la\s*m[áa]quina\s*[:\-]?\s*(.{0,80})",
                    r"(?:country|location)\s*[:\-]?\s*(.{0,60})"):
            for m in re.finditer(pat, text, re.I):
                c = _match_country(m.group(1))
                if c and not re.search(r"cambiar|seleccion|idioma|language", text[max(0, m.start() - 40):m.start()], re.I):
                    return c
        return ""
    return _find_country_general(url, text)


def _find_country_general(url: str, text: str):
    for m in re.finditer(r"(?:%s)\s*[:\-]?\s*(.{0,60})" % LOC_LABELS, text, re.I):
        c = _match_country(m.group(1))
        if c:
            return c
    host = urlparse(url).netloc.lower()
    for h, c in HOST_COUNTRY.items():
        if host.endswith(h):
            return c
    if "mascus." in host:
        return _match_country(text[:3000]) or ""
    tld = host.rsplit(".", 1)[-1]
    if tld in TLD:
        return TLD[tld]
    c = _match_country(text[:3000])
    return c or ""


# ---------------------------------------------------------------- điện thoại di động
PHONE_CTX = re.compile(r"(phone|tel|mob|mobile|cell|call|ph\b|contact|whatsapp|điện thoại|携帯|電話|☎|📞)", re.I)
PHONE_RE = re.compile(r"(?<![\d\w])(\+?\(?\d[\d\s().\-]{7,17}\d)(?![\d])")

MOBILE_RULES = {  # (tiền tố quốc tế, tiền tố trong nước)
    "AU": ("614", "04"), "JP": (("8170", "8180", "8190"), ("070", "080", "090")),
    "KR": ("8210", "010"), "GB": ("447", "07"), "NZ": ("642", "02"), "DE": (("4915", "4916", "4917"), ("015", "016", "017")),
    "NL": ("316", "06"), "BE": ("324", "04"), "FR": (("336", "337"), ("06", "07")), "IT": ("393", "3"),
    "VN": (("843", "845", "847", "848", "849"), ("03", "05", "07", "08", "09")), "SG": (("658", "659"), ("8", "9")),
    "MY": ("601", "01"), "TH": (("666", "668", "669"), ("06", "08", "09")), "CN": ("861", "1"),
}
CC = {"61": "AU", "81": "JP", "82": "KR", "44": "GB", "64": "NZ", "49": "DE", "31": "NL", "32": "BE",
      "33": "FR", "39": "IT", "84": "VN", "65": "SG", "60": "MY", "66": "TH", "86": "CN", "1": "US"}


def _is_mobile_rule(digits: str, intl: bool, region: str):
    if intl:
        for cc in sorted(CC, key=len, reverse=True):
            if digits.startswith(cc):
                region = CC[cc]
                break
        rule = MOBILE_RULES.get(region)
        return bool(rule) and digits.startswith(rule[0])
    rule = MOBILE_RULES.get(region)
    return bool(rule) and digits.startswith(rule[1]) and 9 <= len(digits) <= 11


def find_mobiles(text: str, tel_links, country_vn: str):
    region = COUNTRY_TO_ISO.get(country_vn, "AU")
    candidates = list(tel_links)
    for m in PHONE_RE.finditer(text):
        ctx = text[max(0, m.start() - 40): m.start()]
        raw = m.group(1)
        if raw.strip().startswith("+") or PHONE_CTX.search(ctx):
            candidates.append(raw)
    out = []
    for raw in candidates:
        raw = raw.strip()
        digits = re.sub(r"\D", "", raw)
        if not 8 <= len(digits) <= 15 or re.fullmatch(r"(19|20)\d{2}", digits[:4]) and len(digits) < 9:
            continue
        intl = raw.startswith("+") or raw.startswith("00")
        if raw.startswith("00"):
            digits = digits[2:]
        ok = False
        if phonenumbers:
            try:
                num = phonenumbers.parse(raw if not raw.startswith("00") else "+" + digits, None if intl else region)
                ok = phonenumbers.is_valid_number(num) and phonenumbers.number_type(num) == PhoneNumberType.MOBILE
                if ok:
                    raw = phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
            except Exception:
                ok = False
        else:
            ok = _is_mobile_rule(digits, intl, region)
        if ok:
            raw = clean_space(raw)
            if raw not in out:
                out.append(raw)
    return out[:3]


# ---------------------------------------------------------------- model có hãng
BRANDS = {"cat", "caterpillar", "jcb", "case", "hamm", "bomag", "genie", "jlg", "komatsu", "hitachi", "kobelco",
          "dynapac", "ammann", "vogele", "vögele", "volvo", "sakai", "kubota", "yanmar", "doosan", "develon", "hyundai",
          "liebherr", "terex", "skyjack", "haulotte", "manitou", "bobcat", "takeuchi", "sumitomo", "kato", "tadano",
          "xcmg", "sany", "wirtgen", "deere", "mitsubishi", "isuzu", "hino", "vibromax", "sta", "furukawa", "airman",
          "mecalac", "wacker", "multipac", "neuson", "atlas", "copco", "nifty", "snorkel", "aichi", "dieci", "merlo"}


class Model:
    """'GENIE S125' -> hãng 'GENIE' (kiểm tra có trong trang) + mã 'S125' (khớp chính)."""

    def __init__(self, text, brand_only=False):
        self.name = text.strip()
        self.brand_only = brand_only
        if brand_only:  # tìm mọi máy của hãng: "mã máy" chính là tên hãng
            self.core = re.compile(r"(?<![a-z])" + r"[\s\-]?".join(map(re.escape, self.name.split())) + r"(?![a-z])", re.I)
            self.brand, self.brand_text = None, self.name
            return
        toks = self.name.split()
        brand_toks = []
        while len(toks) > 1 and toks[0].isalpha() and any(ch.isdigit() for ch in "".join(toks[1:])) and (
                toks[0].lower() in BRANDS or (not brand_toks and len(toks[0]) >= 4)):
            brand_toks.append(toks.pop(0))
        self.core = model_pattern(" ".join(toks))
        self.brand_text = " ".join(brand_toks)
        self.brand = re.compile(r"(?<![a-z])" + r"\s?".join(map(re.escape, brand_toks)) + r"(?![a-z])", re.I) \
            if brand_toks else None

    def ok(self):
        return self.core is not None

    def in_link(self, s):
        return bool(self.core.search(s))

    def in_page(self, head, text):
        hit_head = self.core.search(head)
        if not hit_head and not self.core.search(text[:6000]):
            return None
        if self.brand and not (self.brand.search(head) or self.brand.search(text[:20000])):
            # Trang không ghi hãng anh chọn: vẫn nhận, trừ khi ngay trước mã máy là một hãng KHÁC (vd "JLG S125")
            m = hit_head or self.core.search(text[:6000])
            src = head if hit_head else text
            before = src[max(0, m.start() - 25): m.start()].lower()
            if any(re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(b), before) for b in BRANDS):
                return None
        return "head" if hit_head else "text"
