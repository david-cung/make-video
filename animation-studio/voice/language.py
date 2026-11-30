"""Speech-side Vietnamese normalization. The authored subtitle is kept verbatim."""
import re
import unicodedata

DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()
DIALECTS = {"southern": {"filler": "lẻ"}, "northern": {"filler": "linh"}, "central": {"filler": "lẻ"}}
PRONUNCIATION = {"Wi-Fi": "quai phai", "USB": "iu ét bi", "AI": "ây ai",
                 "YouTube": "diu túp", "QR": "kiu a", "TP.HCM": "thành phố Hồ Chí Minh"}


def number(value, dialect):
    n = int(value)
    if n < 0:
        return "âm " + number(-n, dialect)
    if n > 999_999_999_999:
        return " ".join(DIGITS[int(d)] for d in str(n))
    if n < 10:
        return DIGITS[n]
    groups = []
    for power, name in ((10**9, "tỷ"), (10**6, "triệu"), (1000, "ngàn"), (1, "")):
        chunk, n = divmod(n, power)
        if not chunk:
            continue
        hundreds, rest = divmod(chunk, 100)
        tens, units = divmod(rest, 10)
        words = []
        if hundreds or groups and chunk < 100:
            words += [DIGITS[hundreds], "trăm"]
            if not tens and units:
                words.append(DIALECTS[dialect]["filler"])
        if tens == 1:
            words.append("mười")
        if tens > 1:
            words += [DIGITS[tens], "mươi"]
        if units:
            endings = {1: "mốt"} if tens > 1 else {}
            if tens:
                endings[5] = "lăm"
            words.append(endings.get(units, DIGITS[units]))
        words.append(("nghìn" if dialect == "northern" else name) if power == 1000 else name)
        groups.append(" ".join(filter(None, words)))
    return " ".join(groups)


def normalize(line, dialect, pronunciation=None):
    if dialect not in DIALECTS:
        raise ValueError(f"Unknown Vietnamese dialect: {dialect}")
    line = unicodedata.normalize("NFC", line).replace("’", "'")
    lexicon = {**PRONUNCIATION, **(pronunciation or {})}
    for term, reading in sorted(lexicon.items(), key=lambda item: -len(item[0])):
        # A Vietnamese question word such as “ai” must stay distinct from “AI”.
        flags = 0 if term.isupper() else re.I
        line = re.sub(r"(?<!\w)" + re.escape(term) + r"(?!\w)", lambda _: reading, line, flags=flags)
    plain = lambda s: number(s, dialect)
    line = re.sub(r"\b(?:(ngày)\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b",
                  lambda m: f"{m[1] or 'ngày'} {plain(m[2])} tháng {plain(m[3])}" +
                  (f" năm {plain(m[4])}" if m[4] else ""), line, flags=re.I)
    line = re.sub(r"(?<!\w)(-?\d{1,3}(?:\.\d{3})+|-?\d+)\s*(?:₫|VNĐ|VND|đ\b)",
                  lambda m: plain(m[1].replace(".", "")) + " đồng", line, flags=re.I)
    line = re.sub(r"(?<!\w)-?\d+\.\d{3}(?:\.\d{3})*(?!\d)",
                  lambda m: plain(m[0].replace(".", "")), line)
    line = re.sub(r"(?<!\w)(-?\d+),(\d+)\b",
                  lambda m: plain(m[1]) + " phẩy " + " ".join(DIGITS[int(d)] for d in m[2]), line)
    line = re.sub(r"(?<!\w)-?\d+(?!\w)", lambda m: plain(m[0]), line)
    line = re.sub(r"\s*%", " phần trăm", line)
    return re.sub(r"\s+", " ", line).strip()
