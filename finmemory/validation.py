"""Fail closed on unsupported statements, ambiguous targets and corrupt evidence."""
import re
from collections.abc import Sequence

from .extraction import ACTION, AMOUNT, FREQUENCY, PRIOR, TIME, goal_spans, parse_money
from .models import Candidate, Decision, Message, Plan
from .values import UNITS_PER_MAJOR, month_start, next_month

NON_INSTRUCTIONS = (
    ("hypothetical", r"假[如设使]|如果|要是|比如|举例|试算|模拟|可能|考虑|打算|计划外|或许|想知道|能否|要不要|怎么样|[?？]|[吗呢么]"),
    ("third_party", r"朋友|别人|同事|客户|家人|父亲|母亲|爸|妈|他|她|他们|室友|邻居"),
    ("suggestion", r"建议|推荐|助手|听说|引用|[“”「」『』\"‘’]"),
    ("negative", r"别|不要|不想|不改|不用|不再|不打算|取消修改|保持|照旧|没打算|不需要|无需"),
    ("observation", r"已经扣|已扣|已成交|买入了|实际扣|已买|已投|到账|成交了"),
)
ASK = {
    "goal": "要调整哪一个资金目标？",
    "plan": "请确认具体计划，或说明是否需要新建计划。",
    "time": "请确认从哪年哪月开始，以及调整多久。",
    "duration": "这次只调整一期，还是此后每期都调整？",
    "operation": "请确认要改到某个金额、增加金额，还是暂停。",
    "amount": "请确认准确的金额和单位。",
    "currency": "请明确金额和币种。修改已有计划时请使用原币种，系统不自动换汇。",
    "frequency": "请确认这笔计划的投入周期。",
    "prior": "原金额与已有计划不一致，请确认要修改的计划。",
    "scope": "请一次说明一笔计划的金额、变更方式和生效期。",
}


def clarify(field: str) -> Decision:
    return Decision("clarify", field, ASK[field])


def error(field: str) -> Decision:
    return Decision("error", field, "候选与原始证据或可信上下文不一致，禁止提交。")


def validate(message: Message, candidate: Candidate, plans: Sequence[Plan], *, user_id: str) -> Decision:
    """Trust the caller's authenticated identity and original message, not the candidate."""
    if not user_id or message.user_id != user_id or candidate.user_id != user_id:
        return error("owner")
    if (message.message_id != candidate.message_id or message.role != candidate.role
            or message.sent_at.isoformat() != candidate.sent_at.isoformat()):
        return error("source")
    if message.role != "user":
        return Decision("skip", "role", "仅接受用户本人的明确决定。")
    text = message.text
    for reason, pattern in NON_INSTRUCTIONS:
        if re.search(pattern, text):
            return Decision("skip", reason, "这段话不能作为本人计划变更的依据。")

    # Require literal, positioned evidence even if the proposed value looks plausible.
    proof = {}
    covered = list(text)
    for e in candidate.evidence:
        if not (0 <= e.start < e.end <= len(text)) or text[e.start:e.end] != e.quote:
            return error("quote")
        proof.setdefault(e.field, []).append((e.start, e.end))
        covered[e.start:e.end] = " " * (e.end - e.start)

    owned = [p for p in plans if p.user_id == user_id]
    if candidate.plan_id and not any(p.plan_id == candidate.plan_id for p in owned):
        return error("owner")
    prior = PRIOR.match(text)
    offset = prior.end() if prior else 0
    actions = list(ACTION.finditer(text, offset))
    if not actions:
        return Decision("skip", "no_change", "没有识别到定投计划变更。")
    if len(actions) != 1:
        return clarify("scope")
    action = actions[0]
    goals = goal_spans(text, owned)
    times = list(TIME.finditer(text, offset))
    freqs = list(FREQUENCY.finditer(text, offset))
    expected = {
        "operation": [action.span()],
        "goal": [m.span() for m in goals],
        "time": [m.span() for m in times],
        "frequency": [m.span() for m in freqs],
        "prior": [prior.span()] if prior else [],
    }
    if action.lastgroup != "pause":
        pos = action.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
        adjacent = FREQUENCY.match(text, pos)
        money = AMOUNT.match(text, adjacent.end() if adjacent else pos)
        if not money:
            return clarify("amount")
        expected["amount"] = [money.span()]
    if proof != {k: v for k, v in expected.items() if v}:
        return error("evidence")

    names = {g.group() for g in goals}
    if len(names) != 1:
        return clarify("goal")
    goal = names.pop()
    if candidate.goal != goal:
        return error("goal")
    targets = [p for p in owned if p.goal == goal]
    if len(targets) > 1:
        return clarify("plan")
    plan = targets[0] if targets else None
    if candidate.plan_id != (plan.plan_id if plan else None):
        return error("plan")
    if plan and sum(p.plan_id == plan.plan_id for p in owned) != 1:
        return error("plan")
    if prior:
        old, unit = parse_money(prior, plan.currency if plan else None)
        if not plan or (unit and unit != plan.currency) or plan.amount_fen != old or prior["goal"] != goal:
            return clarify("prior")

    operation = action.lastgroup
    if not plan:
        if action.group() not in {"定投", "投入", "投"} or not freqs:
            return clarify("plan")
        operation = "create"
    if operation != candidate.operation:
        return error("operation")
    if len(freqs) > 1 or (freqs and freqs[0].group() not in {"每月", "每个月", "按月"}):
        return clarify("frequency")
    if plan and plan.frequency != "monthly":
        return clarify("frequency")
    if candidate.frequency != "monthly" or candidate.frequency_source != ("message" if freqs else "plan"):
        return error("frequency")

    amount = explicit_currency = None
    if operation != "pause":
        amount, explicit_currency = parse_money(money, plan.currency if plan else None)
        if (explicit_currency or (plan.currency if plan else None)) not in UNITS_PER_MAJOR:
            return clarify("currency")
        if amount is None or amount <= 0:
            return clarify("amount")
        if type(candidate.amount_fen) is not int:
            return error("amount")
    if candidate.amount_fen != amount:
        return error("amount")
    currency = explicit_currency or (plan.currency if plan else None)
    if not currency or currency == "conflict" or (plan and currency != plan.currency):
        return clarify("currency")
    if currency not in UNITS_PER_MAJOR:
        return clarify("currency")
    if candidate.currency != currency or candidate.currency_source != ("message" if explicit_currency else "plan"):
        return error("currency")
    if plan and amount is not None:
        if action.group() in {"增加到", "加到", "提高到"} and amount < plan.amount_fen:
            return clarify("amount")
        if action.group() == "降到" and amount > plan.amount_fen:
            return clarify("amount")

    # A partial parse must not silently discard a qualifier, second instruction or unit.
    remainder = re.sub(r"\s+", "", "".join(covered))
    if not re.fullmatch(r"(?:我|的|把|将|这笔|这个|计划|账户|资金|以后|今后|只加一次|仅一次|[，,。！!、])*", remainder):
        return clarify("scope")
    if len(times) > 1:
        return clarify("time")
    if times:
        tm = times[0]
        ongoing = bool(tm["suffix"] or tm["prefix"] in {"从", "自"})
        single = tm["prefix"] in {"只有", "仅限", "仅", "只在", "只"} or bool(
            re.search(r"只加一次|仅一次|停(?:投)?(?:一个月|一期)", text))
        if ongoing and single:
            return clarify("duration")
        if not ongoing and (freqs or "以后" in text or "今后" in text) and not single:
            return clarify("duration")
        try:
            start = month_start(tm["month"], message.sent_at.date())
            end = None if ongoing else next_month(start)
        except ValueError:
            return clarify("time")
    else:
        if "只加一次" in text or "仅一次" in text:
            return clarify("time")
        if not freqs and not re.search(r"以后|今后", text):
            return clarify("time")
        start, end = message.sent_at.date().replace(day=1), None
    if operation == "pause" and end is None:
        return clarify("duration")
    if (candidate.start, candidate.end) != (start, end):
        return error("time")
    if candidate.missing:
        return error("incomplete")
    return Decision("allow", "verified", "证据与计划一致，可提交给后续更新模块。", candidate)
