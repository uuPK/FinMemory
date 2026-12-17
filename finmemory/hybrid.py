"""Model selects text spans. Python owns identity, evidence, arithmetic and eligibility."""
import re
import unicodedata
from dataclasses import dataclass
from typing import Callable, Sequence

from .deepseek import ModelError, Reply
from . import followup
from .extraction import AMOUNT, TIME, DEFAULT_GOALS, extract, parse_money
from .models import Candidate, Decision, Evidence, Message, Plan
from .validation import clarify, error, validate
from .values import CURRENCY, UNITS_PER_MAJOR, chinese_integer, month_start, next_month, small_without_unit

Provider = Callable[[Message, Sequence[Plan]], Reply]


@dataclass(frozen=True)
class Intake:
    candidate: Candidate
    decision: Decision
    reply: Reply | None = None
    draft: followup.Draft | None = None


def evaluate(message: Message, plans: Sequence[Plan], *, user_id: str,
             provider: Provider | None = None) -> Intake:
    if not user_id or message.user_id != user_id:
        raise ValueError("Owner mismatch")
    owned = tuple(p for p in plans if p.user_id == user_id)
    if provider is None or message.role != "user":
        c = extract(message, owned)
        result = Intake(c, validate(message, c, owned, user_id=user_id))
        if message.role == "user" and re.fullmatch(r"(?:查看|查询)?我的定投(?:计划)?[。]?", message.text):
            return Intake(c, Decision("skip","query","仅查看现有计划。"))
        if (result.decision.change and c.currency_source=="plan"
                and small_without_unit(c.amount_fen,c.currency)):
            result = Intake(c, clarify("amount"))
    else:
        try:
            reply = provider(message, owned)
        except ModelError:
            return Intake(extract(message, owned), Decision("error", "model", "模型请求失败，没有提交变更。"))
        result = grounded(message, owned, reply)
    if result.decision.action in ("clarify","skip") and not CONDITIONAL.search(message.text):
        partial = followup.begin(message)
        if partial:
            draft, evidence = partial
            c = followup.candidate(draft, message, evidence, owned)
            return Intake(c, followup.question(draft), result.reply, draft)
    return result


def normalize(s):
    return unicodedata.normalize("NFKC", s).translate(str.maketrans("壹贰叁肆伍陆柒捌玖拾佰仟萬", "一二三四五六七八九十百千万"))


def money(raw, inherited=None):
    s = normalize(raw)
    # Parse the low group explicitly, never silently truncate 一万二千 to 一万.
    zh = re.fullmatch(rf"({CURRENCY})?([零一二两三四五六七八九十百千]+)万([零一二两三四五六七八九十百千]+)({CURRENCY})?", s, re.I)
    if zh:
        low = zh[3]
        if low.startswith("零"):
            low = low[1:]
            if not low or "千" in low:
                return None, None
        elif "千" not in low:
            return None, None
        try:
            s = (zh[1] or "") + str(chinese_integer(zh[2])*10000 + chinese_integer(low)) + (zh[4] or "")
        except ValueError:
            return None, None
    m = AMOUNT.fullmatch(s)
    return parse_money(m, inherited) if m else (None, None)


def window(text, sent, op, freq):
    if "过完这个月" in text and not TIME.search(text.replace("过完这个月","")):
        return next_month(sent), None, "过完这个月"
    matches = list(TIME.finditer(text))
    if len(matches) > 1:
        return None, None, None
    if not matches:
        if freq or re.search("以后|今后", text):
            return sent.replace(day=1), None, None
        return None, None, None
    m = matches[0]
    ongoing = bool(m["suffix"] or m["prefix"] in ("从", "自"))
    single = m["prefix"] in ("只有", "仅限", "仅", "只在", "只") or re.search(
        r"只加一次|仅一次|一个月|一期|仅本月|就这一次", text)
    if (ongoing and single) or (not ongoing and freq and not single and op != "create"):
        return None, None, m[0]
    try:
        start = month_start(m["month"], sent)
        return start, None if ongoing else next_month(start), m[0]
    except ValueError:
        return None, None, m[0]


# Block contingent instructions even when a provider incorrectly returns "change".
CONDITIONAL = re.compile(r"如果|假如|假设")
NUMBER_EDGE = r"[\d零〇一二两三四五六七八九十百千万亿]"


def currency_omitted(text, span):
    """An adjacent currency or foreign unit cannot be dropped from a model quote."""
    left = normalize(text[:span.start]).rstrip()
    right = normalize(text[span.end:]).lstrip()
    return (re.search(rf"(?:{CURRENCY}|[A-Z]{{3}}|[₹₽₫]|卢比|泰铢|台币|卢布)$", left, re.I)
            or re.match(rf"(?:{CURRENCY}|[A-Z]{{3}}|[₹₽₫]|卢比|泰铢|台币|新台币|卢布|比索)", right, re.I))


def unsafe_amount(text, span):
    """Check the selected quantity locally. Other numbers may be rates or annual totals."""
    left = normalize(text[:span.start]).rstrip()
    right = normalize(text[span.end:]).lstrip()
    return (re.search(NUMBER_EDGE + r"$|\d[,.]$|[+~约负-]$|合计$|总额$", left)
            or re.match(NUMBER_EDGE + r"|[,.]\d|元|块|[年月日号%份]|左右|上下|[~—-]|(?:到|至|或)\s*" + NUMBER_EDGE, right)
            or re.search(r"不对|说错|作废了", right) or right.startswith("作废"))


def grounded(m: Message, plans: Sequence[Plan], reply: Reply) -> Intake:
    text, f = m.text, reply.fields
    keys = ("intent", "goal", "operation", "verb", "amount", "time", "frequency", "prior")
    if not isinstance(f,dict) or any(not isinstance(f.get(k,""),str) for k in keys):
        return Intake(extract(m,plans),error("model_schema"),reply)
    intent,goal,op,verb,raw,when,freq,prior = (f.get(k,"").strip() for k in keys)
    proof, issues = [], []

    def mark(field, phrase):
        if not phrase:
            return None
        pos = text.find(phrase)
        if pos < 0 or text.find(phrase,pos+1) >= 0:
            issues.append(field)
            return None
        e = Evidence(field,phrase,pos,pos+len(phrase))
        proof.append(e)
        return e

    mark("goal",goal)
    mark("operation",verb)
    mark("frequency",freq)
    mark("prior",prior)
    amount_span = mark("amount",raw)
    targets = [p for p in plans if p.goal == goal]
    plan = targets[0] if len(targets)==1 else None
    start,end,date_phrase = window(text,m.sent_at.date(),op,freq)
    if when and (when not in text or not date_phrase):
        issues.append("time")
    if when and date_phrase and when not in date_phrase and date_phrase not in when:
        issues.append("time")
    mark("time",date_phrase)
    amount,ccy = money(raw, plan.currency if plan else None)
    currency = ccy or (plan.currency if plan else None)
    frequency = ({"每月":"monthly","每个月":"monthly","按月":"monthly","月投":"monthly"}.get(freq)
                 if freq else plan.frequency if plan else None)
    if op=="pause" and not raw:
        amount=None
    missing = [k for k,v in (("goal",goal),("operation",verb),("currency",currency),
                              ("frequency",frequency),("time",start),("amount",amount or op=="pause")) if not v]
    c = Candidate(m.message_id,m.user_id,m.role,m.sent_at,plan.plan_id if plan else None,
                  goal or None,op or None,amount,currency,"message" if ccy else "plan" if plan else None,
                  frequency,"message" if freq else "plan" if plan else None,start,end,
                  tuple(sorted(proof,key=lambda e:e.start)),tuple(missing))

    def judge():
        if intent not in ("skip", "ask", "change"):
            return error("model_schema")
        if intent == "skip" or CONDITIONAL.search(text):
            return Decision("skip", "not_instruction", "未确认本人要求修改计划。")
        if raw and (currency not in UNITS_PER_MAJOR or
                    (plan and currency != plan.currency) or
                    (amount_span and currency_omitted(text, amount_span))):
            return clarify("currency")
        if not ccy and small_without_unit(amount, currency):
            return clarify("amount")
        if issues or intent == "ask":
            return clarify("scope")
        if missing:
            return clarify(missing[0])
        if op not in ("create", "set", "add", "pause"):
            return clarify("operation")
        if op == "create":
            if targets or goal not in DEFAULT_GOALS:
                return clarify("plan")
        elif not plan or plan.frequency != "monthly":
            return clarify("plan")
        if frequency != "monthly" or re.search(r"每周|每天|每年|季度|按周|\d+(?:号|日(?!元))", text):
            return clarify("frequency")
        if currency not in UNITS_PER_MAJOR or (plan and plan.currency != currency):
            return clarify("currency")
        if start < m.sent_at.date().replace(day=1) or re.search(r"下周|明年|年底", text):
            return clarify("time")
        if prior:
            old, old_ccy = money(prior, plan.currency if plan else None)
            if not plan or old != plan.amount_fen or (old_ccy and old_ccy != plan.currency):
                return clarify("prior")
        if op == "pause":
            if raw or not end or re.search(r"[\d万千]+\s*元", text):
                return clarify("duration")
        elif not amount or not amount_span or unsafe_amount(text, amount_span):
            return clarify("amount")
        if op == "add" and "加到" in text:
            return clarify("operation")
        if op == "set" and plan:
            if re.search("再加|追加|额外|多投", verb):
                return clarify("operation")
            if (("加到" in verb or "提高到" in verb) and amount < plan.amount_fen
                    or "降到" in verb and amount > plan.amount_fen):
                return clarify("amount")
        return Decision("allow", "verified", "原话与计划校验通过。", c)

    return Intake(c, judge(), reply)
