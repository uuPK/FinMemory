"""Exact currency amounts and month windows. No implicit wall-clock defaults."""
import re
from datetime import date
from decimal import Decimal

DIGITS = "零一二三四五六七八九"
UNITS = {"十": 10, "百": 100, "千": 1000}
NUMBER = r"(?:[0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?|[零〇一二两三四五六七八九十百千]+)"
CURRENCY = r"人民币|美元|美金|港元|欧元|元|块钱|块|CNY|USD|HKD|EUR"
CODES = {"人民币": "CNY", "元": "CNY", "块": "CNY", "块钱": "CNY",
         "美元": "USD", "美金": "USD", "港元": "HKD", "欧元": "EUR"}


def chinese_integer(text: str) -> int:
    text = text.replace("两", "二").replace("〇", "零")
    if len(text) == 1 and text in DIGITS:
        return DIGITS.index(text)
    if text.startswith("十"):
        text = "一" + text
    if not text or text.startswith("零") or not re.fullmatch(
        r"(?:[一二三四五六七八九]千)?(?:零?[一二三四五六七八九]百)?"
        r"(?:零?[一二三四五六七八九]十)?(?:零?[一二三四五六七八九])?", text
    ):
        raise ValueError("Unsupported Chinese number")
    total, previous = 0, 10000
    for part in re.finditer(r"(零?)([一二三四五六七八九])([千百十]?)", text):
        zero, digit, scale = part.groups()
        unit = UNITS.get(scale, 1)
        if total and (previous > unit * 10) != bool(zero):
            raise ValueError("Ambiguous abbreviated number")
        total += DIGITS.index(digit) * unit
        previous = unit
    return total


def amount_fen(number: str, multiplier: str) -> int:
    if len(number) > 20:
        raise ValueError("Amount too long")
    if number.isascii():
        if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", number):
            raise ValueError("Invalid thousands grouping")
        value = Decimal(number.replace(",", ""))
    else:
        value = Decimal(chinese_integer(number))
    minor = value * {"": 1, "万": 10000, "千": 1000}[multiplier] * 100
    if minor != minor.to_integral_value() or minor > 2**63 - 1:
        raise ValueError("Amount cannot be represented exactly in minor units")
    return int(minor)


MONTH = r"(?:(?:[0-9]{4}年)?(?:[0-9]{1,2}|[一二三四五六七八九十]{1,2})月|下个?月|本月|这个月|当月|本期|下期)"


def month_start(raw: str, local_day: date) -> date:
    if raw in {"下月", "下个月", "下期"}:
        return next_month(local_day)
    if raw in {"本月", "这个月", "当月", "本期"}:
        return local_day.replace(day=1)
    year, _, month = raw[:-1].rpartition("年")
    m = int(month) if month.isascii() else chinese_integer(month)
    if not year and m < local_day.month:
        raise ValueError("Past month needs explicit year")
    return date(int(year) if year else local_day.year, m, 1)


def next_month(day: date) -> date:
    return date(day.year + (day.month == 12), day.month % 12 + 1, 1)
