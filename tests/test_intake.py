import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from finmemory import Message, Plan, extract, validate
from finmemory.__main__ import replay

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "plans.json"
NOW = datetime.fromisoformat("2026-03-27T15:00:00+08:00")
PLANS = (Plan("ret", "demo", "养老", 500000), Plan("edu", "demo", "教育金", 200000))


def msg(text, sent_at=NOW):
    return Message("m1", "demo", "user", text, sent_at)


def run_case(text, plans=PLANS, sent_at=NOW):
    m = msg(text, sent_at)
    return validate(m, extract(m, plans), plans, user_id="demo")


class Acceptance(unittest.TestCase):
    def test_review_examples(self):
        expected = {
            "01": ("allow", "verified", "ret", "set", 300000, "2026-04-01", "2026-05-01"),
            "02": ("allow", "verified", "ret", "set", 300000, "2026-04-01", None),
            "03": ("allow", "verified", "ret", "add", 300000, "2026-04-01", "2026-05-01"),
            "04": ("allow", "verified", "edu", "set", 1200000, "2026-05-01", None),
            "05": ("clarify", "goal"), "06": ("clarify", "currency"),
            "07": ("skip", "hypothetical"), "08": ("skip", "third_party"),
            "09": ("skip", "role"), "10": ("skip", "no_change"),
            "11": ("skip", "negative"),
            "12": ("allow", "verified", "ret", "pause", None, "2026-04-01", "2026-05-01"),
        }
        rows = list(replay(json.loads(FIXTURE.read_text(encoding="utf-8")), "demo"))
        self.assertEqual([c.message_id for c, d in rows], list(expected))
        self.assertEqual(Counter(d.action for c, d in rows), {"allow": 5, "skip": 5, "clarify": 2})
        for c, d in rows:
            with self.subTest(case=c.message_id):
                found = (d.action, d.reason)
                if d.change:
                    self.assertEqual((c.currency, c.frequency), ("CNY", "monthly"))
                    found += (c.plan_id, c.operation, c.amount_fen, c.start.isoformat(),
                              c.end.isoformat() if c.end else None)
                self.assertEqual(found, expected[c.message_id])

    def test_source_spans(self):
        m = msg("养老这笔只有下个月改成三千。")
        c = extract(m, PLANS)
        self.assertEqual([e.quote for e in c.evidence], ["养老", "只有下个月", "改成", "三千"])
        for e in c.evidence:
            self.assertEqual(m.text[e.start:e.end], e.quote)
        self.assertEqual((c.frequency_source, c.currency_source), ("plan", "plan"))
        self.assertFalse(c.missing)

    def test_creation(self):
        d = run_case("我养老每月定投3000元。", ())
        self.assertEqual(d.action, "allow")
        self.assertEqual(d.change.operation, "create")
        self.assertEqual(d.change.currency_source, "message")
        self.assertEqual(d.change.frequency_source, "message")
        self.assertIsNone(d.change.plan_id)

    def test_previous_value_is_not_new_value(self):
        text = "我之前养老每月定投5000元，只有下个月改成3000元。"
        d = run_case(text)
        self.assertEqual(d.action, "allow")
        self.assertEqual(d.change.amount_fen, 300000)
        self.assertEqual(run_case(text.replace("5000", "8000")).reason, "prior")

    def test_exact_minor_units(self):
        cases = {"1.2 万元": 1200000, "3,000.50元": 300050, "两千五百": 250000,
                 "三千零五元": 300500, "人民币0.01元": 1, "3千元": 300000, "十万元": 10000000}
        for text, amount in cases.items():
            with self.subTest(amount=text):
                d = run_case("养老从四月起改为" + text)
                self.assertEqual(d.action, "allow")
                self.assertEqual(d.change.amount_fen, amount)

    def test_year_rollover_and_explicit_year(self):
        when = datetime.fromisoformat("2026-12-31T23:55:00+08:00")
        d = run_case("养老只有下月改到3000元", sent_at=when)
        self.assertEqual((d.change.start, d.change.end), (date(2027, 1, 1), date(2027, 2, 1)))
        d = run_case("养老从2027年1月起改到3000元")
        self.assertEqual(d.change.start, date(2027, 1, 1))
        self.assertIsNone(d.change.end)

    def test_ambiguous_or_out_of_scope(self):
        for s in ("养老改成三千", "养老四月改成0元", "养老四月改成12,34元", "养老四月改成三千五",
                  "养老四月改成3000.001元", "养老四月改成3000份", "养老四月改成10%",
                  "养老四月改成3000元左右", "养老四月改成3000到5000元", "养老二月改成一万",
                  "养老只有四月起改成3000元", "养老从四月起每周改成3000元",
                  "养老四月改成3000元，教育金改成2000元", "教育金和养老四月改成三千",
                  "养老今年四月或五月改成三千", "养老四月改成三千美元", "养老四月改成三千万元以下"):
            with self.subTest(source=s):
                d = run_case(s)
                self.assertNotEqual(d.action, "allow")
                self.assertIsNone(d.change)

    def test_repeated_goal(self):
        d = run_case("养老下月改成三千", PLANS + (Plan("other", "demo", "养老", 12300),))
        self.assertEqual((d.action, d.reason), ("clarify", "plan"))

    def test_change_to_vs_change_by(self):
        self.assertEqual(run_case("养老从四月起增加到6000元").change.operation, "set")
        self.assertEqual(run_case("养老从四月起增加1000元").change.operation, "add")
        self.assertEqual(run_case("养老从四月起降到3000元").change.operation, "set")
        self.assertEqual(run_case("养老从四月起降到6000元").action, "clarify")
        self.assertEqual(run_case("养老从四月起增加到2000元").action, "clarify")

    def test_stranger_plan_cannot_supply_defaults(self):
        other = Plan("stranger", "someone", "养老", 100, "USD")
        d = run_case("养老只有下月改成3000元", PLANS + (other,))
        self.assertEqual(d.change.plan_id, "ret")
        self.assertEqual(d.change.currency, "CNY")

    def test_new_plan_needs_currency(self):
        d = run_case("养老每月定投3000", ())
        self.assertEqual((d.action, d.reason), ("clarify", "currency"))

    def test_empty_candidate_never_creates_memory(self):
        self.assertEqual(run_case("").action, "skip")
        self.assertEqual(run_case("下个月天气怎么样").action, "skip")

    def test_role_and_ownership(self):
        for s in ("如果养老四月改为3000元", "我朋友养老四月改成5000元", "养老四月改成100元吗？",
                  "建议养老从四月起改成100元", "不要把养老下月改到3000元", "已扣款3000元"):
            with self.subTest(s=s):
                self.assertEqual(run_case(s).action, "skip")
        other = (Plan("someone_else", "abc", "养老", 100),)
        c = extract(msg("养老四月改到3000元"), other)
        self.assertIsNone(c.plan_id)
        self.assertEqual(run_case("养老四月改到3000元", other).action, "clarify")
        with self.assertRaises(ValueError):
            list(replay(json.loads(FIXTURE.read_text(encoding="utf-8")), "abc"))

    def test_original_offset_required(self):
        with self.assertRaises(ValueError):
            msg("养老下月改到3000元", datetime(2026, 1, 1))


class Validation(unittest.TestCase):
    def setUp(self):
        self.m = msg("养老这笔只有下个月改成三千。")
        self.c = extract(self.m, PLANS)

    def test_tampered_candidate_is_an_error(self):
        changes = dict(user_id="other", message_id="fake", role="assistant",
                       sent_at=NOW.replace(month=7), goal="教育金", plan_id="edu", operation="add",
                       amount_fen=3000000, currency="USD", currency_source="message",
                       frequency="weekly", frequency_source="message", start=date(2030, 4, 1),
                       end=None, missing=("time",), evidence=self.c.evidence[:-1])
        for field, value in changes.items():
            with self.subTest(field=field):
                changed = replace(self.c, **{field: value})
                d = validate(self.m, changed, PLANS, user_id="demo")
                self.assertEqual(d.action, "error")
                self.assertIsNone(d.change)

    def test_wrong_quote_and_changed_source(self):
        e = self.c.evidence[-1]
        for bad in (replace(e, quote="三万"), replace(e, start=-2), replace(e, end=400)):
            c = replace(self.c, evidence=self.c.evidence[:-1] + (bad,))
            self.assertEqual(validate(self.m, c, PLANS, user_id="demo").action, "error")
        changed = replace(self.m, text=self.m.text.replace("三千", "三万"))
        self.assertEqual(validate(changed, self.c, PLANS, user_id="demo").action, "error")

    def test_caller_is_trusted_separately(self):
        d = validate(self.m, self.c, PLANS, user_id="other")
        self.assertEqual(d.action, "error")
        self.assertIsNone(d.change)
