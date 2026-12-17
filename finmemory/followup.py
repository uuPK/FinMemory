"""Conservative local completion of a single, explicitly linked monthly instruction."""
from dataclasses import asdict, dataclass
from datetime import date
import re

from .extraction import DEFAULT_GOALS, TIME
from .models import Candidate, Decision, Evidence
from .validation import ASK, clarify
from .values import AMBIGUOUS, CURRENCY, UNITS_PER_MAJOR, currency_of, month_start, next_month

# Restrict the fallback to whole commands. Questions, comparisons and quoted examples
# must not become pending orders just because they mention a fund or an amount.
GOALS = "|".join(map(re.escape, DEFAULT_GOALS))
MONTH = r"(?:只有|只在|仅|从|自)?(?:下个?月|本月|这个月|本期|下期|(?:[0-9]{4}年)?[0-9一二三四五六七八九十]{1,2}月)(?:开始|起)?"
CASH = rf"(?i:(?:{CURRENCY})?\s*[0-9０-９,，.零〇一二两三四五六七八九十百千万]+\s*(?:{CURRENCY})?)"
FUND = re.compile(
    rf"(?P<goal>{GOALS})?(?P<frequency>每个月|每月|按月)(?:(?:[1-9]|[12]\d|3[01])[号日])?"
    rf"(?P<operation>定投|投入)(?P<amount>{CASH})"
    r"(?:[A-Za-z0-9一-龥]{1,16}(?:ETF|指数基金|基金)|[一-龥]{1,6}\d{2,4})?"
    r"(?:[，,](?:场内券商|银行代销))?(?:[，,]现在先买一期)?[。！!]?")
CONTROL = re.compile(
    rf"(?P<goal>{GOALS})?(?P<time>{MONTH})?(?P<operation>暂停|恢复|停止|停投)(?:定投)?[。！!]?")
UPDATE = re.compile(
    rf"(?P<goal>{GOALS})?(?P<time>{MONTH})?[，,]?(?:那一笔|这笔|那笔)?"
    rf"(?P<frequency>每月|每个月)?(?P<operation>改成|改为|改到|调整到|再加|追加)"
    rf"(?P<amount>{CASH})?[。！!]?")
UNIT_REPLY = re.compile(rf"(?:是|用)?(?P<currency>{CURRENCY})[。！!]?", re.I)
ANSWER = re.compile(
    rf"(?:给孩子准备|给孩子的|用来|用于|是给|是|给|算到|为了|就选|做)?"
    rf"(?P<goal>{GOALS})?(?:那笔|这笔)?[，, ]*"
    rf"(?P<time>{MONTH})?(?:一个月|一期)?[，, ]*(?:每月|改成|就是)?"
    rf"(?P<amount>{CASH})?[。！!]?")


@dataclass
class Draft:
    operation: str
    goal: str | None = None
    amount_fen: int | None = None
    start: str | None = None
    end: str | None = None
    currency: str | None = None
    ambiguous_amount: str | None = None

    def missing(self):
        fields = []
        if not self.goal:
            fields.append("goal")
        if self.ambiguous_amount:
            fields.append("currency")
        elif self.operation in ("create", "set", "add") and not self.amount_fen:
            fields.append("amount")
        if self.operation in ("set", "add", "pause") and not self.start:
            fields.append("time")
        if self.operation in ("resume", "stop") and self.goal:
            fields.append("operation")
        return fields


def _spans(match):
    return tuple(Evidence(k, match[k], *match.span(k)) for k in match.groupdict() if match[k])


def _fill(draft, match, day, *, initial=False):
    # Only fill an empty slot. A conflicting reply requires a new explicit instruction.
    from .hybrid import money
    for field in ("goal","amount","currency","time"):
        raw = match.groupdict().get(field)
        if not raw:
            continue
        if field not in draft.missing():
            raise ValueError("Unexpected field")
        if field=="goal":
            draft.goal=raw
        if field=="currency":
            unit=currency_of(raw)
            allowed=AMBIGUOUS[draft.ambiguous_amount[0]]
            if unit not in allowed:
                raise ValueError("Conflicting currency")
            amount,_=money(draft.ambiguous_amount[1:].strip(),unit)
            if not amount:
                raise ValueError("Invalid amount")
            draft.amount_fen,draft.currency=amount,unit
            draft.ambiguous_amount=None
        if field=="amount":
            amount, currency=money(raw)
            if currency not in UNITS_PER_MAJOR or not amount:
                if initial:
                    if raw[0] in AMBIGUOUS:
                        number, explicit = money(raw[1:].strip(),"CNY")
                        if number and explicit is None:
                            draft.ambiguous_amount=raw
                    # Retain the other slots. Never silently assign a unit to a bare number.
                    continue
                raise ValueError("Explicit amount and currency required")
            draft.amount_fen=amount
            draft.currency=currency
        if field=="time":
            tm=TIME.fullmatch(raw)
            if not tm:
                raise ValueError("Invalid month")
            ongoing=tm["prefix"] in ("从","自") or tm["suffix"]
            if ongoing and (draft.operation=="pause" or tm["prefix"] in ("只有","仅","只在")):
                raise ValueError("Ambiguous duration")
            start=month_start(tm["month"],day)
            if start<day.replace(day=1):
                raise ValueError("Past month")
            draft.start=start.isoformat()
            draft.end=None if ongoing else next_month(start).isoformat()


def begin(message):
    if message.role!="user":
        return None
    text=message.text
    match=FUND.fullmatch(text) or CONTROL.fullmatch(text) or UPDATE.fullmatch(text)
    if not match:
        return None
    op={"定投":"create","投入":"create","暂停":"pause","停投":"pause",
        "恢复":"resume","停止":"stop","再加":"add","追加":"add"}.get(match["operation"],"set")
    draft=Draft(op)
    if op=="create":
        draft.start=message.sent_at.date().replace(day=1).isoformat()
    if op in ("resume","stop") and match["goal"]:
        return None
    try:
        _fill(draft,match,message.sent_at.date(),initial=True)
    except ValueError:
        return None
    if draft.missing():
        return draft, _spans(match)
    return None


def candidate(draft, message, evidence, plans):
    matches=[p for p in plans if p.goal==draft.goal]
    plan=matches[0] if len(matches)==1 else None
    return Candidate(message.message_id,message.user_id,message.role,message.sent_at,
        plan.plan_id if plan else None,draft.goal,draft.operation,draft.amount_fen,
        draft.currency if draft.amount_fen else plan.currency if plan and not draft.ambiguous_amount else None,
        "message" if draft.amount_fen else "plan" if plan and not draft.ambiguous_amount else None,
        "monthly" if draft.operation=="create" or plan else None,
        "message" if draft.operation=="create" else "plan" if plan else None,
        date.fromisoformat(draft.start) if draft.start else None,
        date.fromisoformat(draft.end) if draft.end else None,evidence,tuple(draft.missing()))


def question(draft):
    field=draft.missing()[0]
    if field=="goal":
        verb={"pause":"暂停","resume":"恢复","stop":"停止"}.get(draft.operation)
        wording=f"你想{verb}哪一笔定投？" if verb else "这笔定投用于哪个资金目标？"
    elif field=="time" and draft.operation=="pause":
        wording="要暂停哪一个月的定投？"
    elif field=="currency":
        options="、".join(sorted(AMBIGUOUS[draft.ambiguous_amount[0]]))
        wording=f"请确认 {draft.ambiguous_amount} 的币种，可回复币种名称或代码（{options}）。"
    elif field=="operation":
        wording="目前支持单月暂停或设定月额。请重新说明要调整的月额和生效时间。"
    else:
        wording=ASK[field]
    return Decision("clarify",field,wording)


def answer(draft, message, plans):
    if re.fullmatch(r"(?:算了|不用了|取消|不改了|撤回)[。！!]?",message.text):
        return candidate(draft,message,(),plans), Decision("skip","cancelled","已取消待确认记录。"),None
    match=ANSWER.fullmatch(message.text) or UNIT_REPLY.fullmatch(message.text)
    if not match or not _spans(match):
        return candidate(draft,message,(),plans),question(draft),draft
    updated=Draft(**asdict(draft))
    try:
        _fill(updated,match,message.sent_at.date())
    except ValueError:
        return candidate(draft,message,(),plans),question(draft),draft
    c=candidate(updated,message,_spans(match),plans)
    if updated.missing()==["operation"]:
        return c,question(updated),None
    if updated.missing():
        return c,question(updated),updated
    targets=[p for p in plans if p.goal==c.goal]
    if c.operation=="create" and targets:
        return c,Decision("clarify","plan","该目标已有计划，请明确是新建还是修改原计划。"),None
    if c.operation!="create" and (len(targets)!=1 or targets[0].frequency!="monthly"):
        return c,clarify("plan"),None
    if c.currency not in UNITS_PER_MAJOR or (targets and targets[0].currency != c.currency):
        return c,clarify("currency"),None
    return c,Decision("allow","verified","补充信息与原指令已核对。",c),None


def public_candidate(c):
    return {k:getattr(c,k) for k in ("goal","operation","amount_fen","currency","frequency","start","end")}
