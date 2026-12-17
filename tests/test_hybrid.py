import json
import sqlite3
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from finmemory import Message, Plan
from finmemory.deepseek import Reply, ModelError, TemporaryError, propose
from finmemory.hybrid import evaluate
from finmemory.ledger import Ledger


NOW = datetime.fromisoformat("2026-03-27T15:00:00+08:00")
APRIL = date(2026, 4, 1)
MAY = date(2026, 5, 1)


def message(text, mid="m", user="u", role="user"):
    return Message(mid, user, role, text, NOW)


def response(amount="3000元", **kwargs):
    fields = dict(intent="change", operation="set", verb="改成", goal="养老",
                  amount=amount, time="四月", frequency="", prior="")
    return Reply({**fields, **kwargs}, "mock", 30)


class HybridTest(unittest.TestCase):
    def test_retry_bound(self):
        with patch("finmemory.deepseek.time.sleep"), patch("finmemory.deepseek._request") as call:
            call.side_effect = [TemporaryError("network"),response()]
            self.assertEqual(propose(message("x"),()).tokens,30)
            self.assertEqual(call.call_count,2)
            call.side_effect = TemporaryError("network")
            with self.assertRaises(TemporaryError):
                propose(message("x"),())
            self.assertEqual(call.call_count,4)

    def test_after_this_month(self):
        d = self.check("过完这个月，养老每个月改成3000元。",
                       response(time="过完这个月",frequency="每个月"))
        self.assertEqual((d.change.start,d.change.end),(APRIL,None))

    def check(self, text, proposed):
        return evaluate(message(text), [Plan("ret","u","养老",500000)], user_id="u",
                        provider=lambda *_: proposed).decision

    def test_correction(self):
        text = "养老四月改成4500元，不对，我说错了，是3500元。"
        self.assertEqual(self.check(text, response("3500元")).change.amount_fen, 350000)
        self.assertIsNone(self.check(text, response("4500元")).change)

    def test_exact_match(self):
        for raw, expected in [("一万二千元",1200000), ("２５００元",250000),
                              ("壹万元",1000000), ("1.25万元",1250000),
                              ("一万零三元",1000300)]:
            with self.subTest(raw=raw):
                d = self.check("养老四月改成"+raw, response(raw))
                self.assertEqual(d.change.amount_fen,expected)
                self.assertEqual(d.change.evidence[-1].quote,raw)

    def test_unsupported_or_hallucinated(self):
        for text, raw in [("养老四月改成3000元","9000元"), ("养老四月改成一万二千元","一万"),
                          ("养老四月改成3000美元","3000"), ("养老四月改成3000万","3000"),
                          ("养老四月改成3000.31元","3000"), ("养老四月改成1.5","1.5"),
                          ("养老四月改成2","2"), ("养老四月改成三千五","三千五"),
                          ("如果养老四月改成3000元","3000元"), ("养老四月改成3000元左右","3000元"),
                          ("养老四月改成3000元还是3000元","3000元")]:
            with self.subTest(text=text):
                self.assertIsNone(self.check(text,response(raw)).change)
        self.assertIsNone(self.check("养老四月改成3000元", response(time="五月")).change)
        self.assertIsNone(self.check("养老四月改成3000元", response(9)).change)

    def test_provider_guard(self):
        provider = Mock(return_value=response())
        plans = [Plan("ret","other","养老",500000)]
        with self.assertRaises(ValueError):
            evaluate(message("x"),plans,user_id="other",provider=provider)
        evaluate(message("x",role="assistant"),plans,user_id="u",provider=provider)
        provider.assert_not_called()
        d = evaluate(message("养老四月改成3000元"),plans,user_id="u",provider=provider)
        self.assertFalse(provider.call_args.args[1])
        self.assertIsNone(d.decision.change)

    def test_model_failure_does_not_fall_back_to_rules(self):
        provider = Mock(side_effect=ModelError("offline"))
        d = evaluate(message("养老每月定投3000元"),(),user_id="u",provider=provider)
        self.assertEqual(d.decision.action,"error")
        self.assertIsNone(d.decision.change)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"plans.sqlite"
        self.store = Ledger(self.path,user_id="u")
        self.addCleanup(self.store.close)
        self.plan_id = self.write("1","养老每月定投5000元。")["plan_id"]

    def write(self, mid, text):
        return self.store.submit(message(text, mid),conversation_id="chat"+mid)

    def test_history_as_of_evidence_and_isolation(self):
        r = self.write("2","养老只有下个月改成三千。")
        self.assertEqual(self.write("3","假如养老下月改成2000元")["action"],"skip")
        self.assertEqual(self.write("4","养老四月改成3500元")["version"],3)
        self.assertEqual(self.write("5","养老改成7000元")["action"],"clarify")
        self.assertEqual(len(self.store.history(self.plan_id)),3)
        self.assertEqual(self.store.lookup(self.plan_id,APRIL)["before_fen"],300000)
        self.assertEqual(self.store.lookup(self.plan_id,APRIL)["after_fen"],350000)
        self.assertEqual(self.store.lookup(self.plan_id,MAY)["after_fen"],500000)
        at = datetime.fromisoformat(r["recorded_at"])
        self.assertEqual(self.store.lookup(self.plan_id,APRIL,known_at=at)["after_fen"],300000)
        self.assertEqual(self.store.audit("2")["evidence"][-1]["quote"],"三千")
        other = Ledger(self.path,user_id="x")
        self.addCleanup(other.close)
        self.assertIsNone(other.lookup(self.plan_id,APRIL))
        self.assertIsNone(other.audit("2"))
        with self.assertRaises(ValueError):
            other.submit(message("养老四月暂停"),conversation_id="c")

    def test_add_pause_and_replay(self):
        r = self.write("2","养老四月再加600元。")
        self.assertEqual(self.write("2","养老四月再加600元。"),r)
        self.assertEqual(self.store.lookup(self.plan_id,APRIL)["after_fen"],560000)
        self.assertEqual(self.write("3","养老从四月起再加600元。")["action"],"clarify")
        self.write("4","养老五月暂停定投。")
        self.assertEqual(self.store.lookup(self.plan_id,MAY)["after_fen"],0)
        self.assertEqual(self.store.lookup(self.plan_id,date(2026,6,1))["after_fen"],500000)
        with self.assertRaises(ValueError):
            self.write("2","养老四月再加800元。")

    def test_write_protection(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.db.execute("UPDATE versions SET after_fen=0")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.db.execute("DELETE FROM messages")

    def test_pipeline(self):
        # Replay mock model decisions for the same ordered fixture used by the CLI.
        fixture = Path(__file__).resolve().parents[1]/"examples"/"sequence.json"
        data = json.loads(fixture.read_text("utf8"))
        provider = Mock(side_effect=[
            response("5000元",operation="create",verb="定投",time="",frequency="每月"),
            response("三千",time="只有下个月"),
            response("2000元",intent="skip"),
            response("3500元",time="仅四月"),
            response("一万二千元",time="从六月起"),
            response("2",time="从七月起",frequency="每月"),
        ])
        store = Ledger(self.path,user_id="demo",provider=provider)
        self.addCleanup(store.close)
        for _ in range(2):
            for r in data["messages"]:
                m=Message(r["message_id"],"demo","user",r["text"],datetime.fromisoformat(r["sent_at"]))
                store.submit(m,conversation_id=r["conversation_id"])
        self.assertEqual(provider.call_count,6)
        pid=store.audit("m01")["plan_id"]
        self.assertEqual([v["after_fen"] for v in store.history(pid)],[500000,300000,350000,1200000])
        self.assertEqual(store.audit("m04")["evidence"][-1]["quote"],"3500元")
        self.assertEqual(store.audit("m06")["action"],"clarify")
        self.assertEqual(store.db.execute("PRAGMA foreign_key_check").fetchall(),[])
