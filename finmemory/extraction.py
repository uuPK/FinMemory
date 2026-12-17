"""Recognize a single Chinese monthly investment instruction with source spans."""
import re
from collections.abc import Sequence

from .models import Candidate, Evidence, Message, Plan
from .values import CODES, CURRENCY, MONTH, NUMBER, amount_fen, month_start, next_month

ACTION = re.compile(
    r"(?P<pause>先停投?|暂停定投|暂停|停投)\s*(?:一个月|一期)?"
    r"|(?P<set>增加到|加到|提高到|降到|改成|改到|改为|调到|调整为|调整到|设为|定投|投入|投)"
    r"|(?P<add>额外增加|额外加|额外投|再加|追加|增加|加投|多投)"
)
TIME = re.compile(rf"(?P<prefix>只有|仅限|仅|只在|只|从|自)?(?P<month>{MONTH})(?P<suffix>开始|起)?")
FREQUENCY = re.compile(r"每个月|每月|按月|每周|每年|每天")
AMOUNT = re.compile(
    rf"\s*(?P<prefix>人民币|美元|港元|欧元|CNY|USD|HKD|EUR|¥|￥|\$)?\s*"
    rf"(?P<number>{NUMBER})\s*(?P<scale>万|千)?\s*(?P<suffix>{CURRENCY})?", re.I
)
DEFAULT_GOALS = ("养老", "教育金", "买房", "应急金")
# A previous amount is evidence, never a second instruction.
PRIOR = re.compile(
    rf"(?:我)?(?:之前|原来|原先)(?P<goal>[^，,。\s]{{1,16}}?)(?:每月|每个月)"
    rf"(?:定投|投入|投)(?P<number>{NUMBER})\s*(?P<scale>万|千)?元?\s*[，,]"
)


def parse_money(match: re.Match) -> tuple[int | None, str | None]:
    prefix, suffix = match["prefix"], match["suffix"]
    try:
        amount = amount_fen(match["number"], match["scale"] or "")
    except ValueError:
        amount = None
    symbols = {"¥": "CNY", "￥": "CNY", "$": "USD"}
    codes = {symbols.get(part, CODES.get(part, part.upper())) for part in (prefix, suffix) if part}
    return amount, ("conflict" if len(codes) > 1 else next(iter(codes), None))


def goal_spans(text: str, plans: Sequence[Plan]) -> list[re.Match]:
    names = sorted(set(DEFAULT_GOALS).union(p.goal for p in plans), key=lambda s: (-len(s), s))
    return list(re.finditer("|".join(map(re.escape, names)), text))


def extract(message: Message, plans: Sequence[Plan] = ()) -> Candidate:
    """Propose fields only. A candidate, including a complete one, is never permission to write."""
    text = message.text
    owned = [p for p in plans if p.user_id == message.user_id]
    evidence = []
    missing = []

    def record(field, match):
        start, end = match.span()
        evidence.append(Evidence(field, text[start:end], start, end))

    prior = PRIOR.match(text)
    if prior:
        record("prior", prior)
    offset = prior.end() if prior else 0
    goals = goal_spans(text, owned)
    names = {m.group() for m in goals}
    goal = next(iter(names)) if len(names) == 1 else None
    for match in goals:
        record("goal", match)
    targets = [p for p in owned if p.goal == goal]
    plan = targets[0] if len(targets) == 1 else None
    if not goal:
        missing.append("goal")
    elif len(targets) > 1:
        missing.append("plan")

    actions = list(ACTION.finditer(text, offset))
    action = actions[0] if len(actions) == 1 else None
    operation = action.lastgroup if action else None
    if action:
        record("operation", action)
    else:
        missing.append("operation")

    freqs = list(FREQUENCY.finditer(text, offset))
    for freq in freqs:
        record("frequency", freq)
    frequency = plan.frequency if plan else None
    frequency_source = "plan" if plan else None
    if freqs:
        frequency = {"每周": "weekly", "每年": "yearly", "每天": "daily"}.get(freqs[0].group(), "monthly")
        frequency_source = "message"
    if not frequency:
        missing.append("frequency")

    amount = currency = currency_source = None
    if operation != "pause":
        pos = action.end() if action else offset
        while pos < len(text) and text[pos].isspace():
            pos += 1
        after_action = FREQUENCY.match(text, pos)
        if after_action:
            pos = after_action.end()
        money = AMOUNT.match(text, pos)
        if money:
            record("amount", money)
            amount, currency = parse_money(money)
            if currency:
                currency_source = "message"
        if amount is None:
            missing.append("amount")
    if not currency and plan:
        currency, currency_source = plan.currency, "plan"
    if not currency:
        missing.append("currency")

    start = end = None
    times = list(TIME.finditer(text, offset))
    for match in times:
        record("time", match)
    if len(times) == 1:
        tm = times[0]
        ongoing = bool(tm["suffix"] or tm["prefix"] in ("从", "自"))
        single = bool(tm["prefix"] in ("只有", "仅限", "仅", "只在", "只")
                      or re.search(r"只加一次|仅一次|停(?:投)?(?:一个月|一期)", text))
        if ongoing and single:
            missing.append("duration")
        else:
            try:
                start = month_start(tm["month"], message.sent_at.date())
                if not ongoing:
                    end = next_month(start)
            except ValueError:
                start = None
    elif not times and operation and (freqs or re.search(r"以后|今后", text)):
        start = message.sent_at.date().replace(day=1)
    if not start:
        missing.append("time")
    if not plan and goal and not targets:
        if action and action.group() in {"定投", "投入", "投"} and freqs:
            operation = "create"
        else:
            missing.append("plan")

    return Candidate(
        message.message_id, message.user_id, message.role, message.sent_at,
        plan.plan_id if plan else None, goal, operation, amount, currency, currency_source,
        frequency, frequency_source, start, end,
        tuple(sorted(evidence, key=lambda item: item.start)), tuple(missing),
    )
