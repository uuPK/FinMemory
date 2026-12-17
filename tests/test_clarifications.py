"""Host contract, multi-turn completion and pending-token boundaries (no API keys)."""
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from finmemory.deepseek import Reply
from finmemory.ledger import Ledger
from finmemory.models import Message

NOW = datetime.fromisoformat("2026-03-27T15:00:00+08:00")


def send(db, mid, text, token=None, chat="a", role="user", sent_at=NOW):
    return db.submit(Message(mid, db.user_id, role, text, sent_at),
                     conversation_id=chat, pending_id=token)


class ClarificationTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"test.sqlite"
        self.db = self.open("u")

    def open(self, user):
        db = Ledger(self.path,user_id=user)
        self.addCleanup(db.close)
        return db

    def start(self):
        r = send(self.db,"first","每月定投1000元沪深300ETF")
        self.assertTrue(r["needs_clarification"])
        self.assertEqual(r["missing_fields"],["goal"])
        self.assertEqual(r["candidate"]["amount_fen"],100000)
        self.assertIn("资金目标",r["suggested_question"])
        self.assertIsNone(r["memory_id"])
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM versions").fetchone()[0],0)
        self.assertTrue(r["pending_id"])
        return r["pending_id"]

    def test_independent_sessions_and_model_skip(self):
        self.db.provider=Mock(return_value=Reply({"intent":"skip"},"mock",5))
        token=self.start()
        self.assertEqual(send(self.db,"other","教育金")["action"],"skip")
        self.assertEqual(send(self.db,"wrong","教育金",token,"other")["reason"],"invalid_pending")
        self.assertEqual(send(self.open("x"),"wrong","教育金",token)["action"],"error")
        with self.assertRaises(ValueError):
            send(self.db,"bad","教育金",token,role="assistant")
        self.assertEqual(self.db.provider.call_count,2)
        self.db.close()
        self.db=self.open("u")
        answer=send(self.db,"final","给孩子准备教育金",token)
        self.assertEqual(answer["action"],"written")
        self.assertFalse(answer["needs_clarification"])
        self.assertIsNone(answer["suggested_question"])
        self.assertIsNone(answer["pending_id"])
        self.assertEqual(answer["memory_id"],answer["plan_id"])
        self.assertEqual(answer["source_message_ids"],["first","final"])
        self.assertEqual(send(self.db,"final","给孩子准备教育金",token),answer)
        self.assertEqual(send(self.db,"retry","养老",token)["action"],"error")
        self.assertEqual(len(self.db.history(answer["memory_id"])),1)
        for e in answer["evidence"]:
            original=self.db.audit(e["message_id"])["text"]
            self.assertEqual(original[e["char_start"]:e["char_end"]],e["quote"])

    def test_query_and_conditional_are_not_opened(self):
        for i,text in enumerate(["我的定投","每月定投1000元合适吗？","如果暂停定投呢？","朋友建议暂停定投"]):
            r=send(self.db,str(i),text)
            self.assertEqual(r["action"],"skip")
            self.assertFalse(r["needs_clarification"])
            self.assertIsNone(r["pending_id"])

    def test_cancel_invalid_and_conflicting_reply(self):
        token=self.start()
        for mid,text in [("a","随便"),("b","养老还是教育金？"),("c","教育金，改成5000元")]:
            self.assertEqual(send(self.db,mid,text,token)["action"],"clarify")
        self.assertEqual(send(self.db,"d","算了",token)["reason"],"cancelled")
        self.assertEqual(send(self.db,"e","买房",token)["action"],"error")
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM versions").fetchone()[0],0)

    def test_expiry_and_stale_snapshot(self):
        with patch("finmemory.ledger.datetime",wraps=datetime) as clock:
            clock.now.return_value=NOW
            token=self.start()
            clock.now.return_value=NOW+timedelta(minutes=31)
            self.assertEqual(send(self.db,"late","教育金",token)["reason"],"invalid_pending")
        token=send(self.db,"again","每月定投1000元")["pending_id"]
        send(self.db,"new","养老每月定投5000元。")
        self.assertEqual(send(self.db,"stale","教育金",token)["reason"],"invalid_pending")

    def test_explicit_goal_collision_never_overwrites(self):
        pid=send(self.db,"old","教育金每月定投5000元。")["memory_id"]
        token=send(self.db,"start","每月定投1000元沪深300ETF")["pending_id"]
        r=send(self.db,"answer","教育金",token)
        self.assertEqual((r["action"],r["reason"]),("clarify","plan"))
        self.assertEqual(len(self.db.history(pid)),1)

    def test_preserves_relative_time_anchor_and_source(self):
        pid=send(self.db,"old","养老每月定投5000元。")["memory_id"]
        t=datetime.fromisoformat("2026-03-31T23:59:00+08:00")
        r=send(self.db,"req","养老从下月起每月改成2。",sent_at=t)
        self.assertEqual(r["missing_fields"],["amount"])
        self.assertIsNone(r["candidate"]["amount_fen"])
        r=send(self.db,"a","2000元",r["pending_id"],sent_at=t+timedelta(minutes=2))
        self.assertEqual(r["version"],2)
        self.assertEqual(self.db.history(pid)[-1]["valid_from"],"2026-04-01")

    def test_local_fixture(self):
        path=Path(__file__).resolve().parents[1]/"examples"/"clarifications.json"
        outcomes={}
        for row in json.loads(path.read_text("utf8"))["messages"]:
            token=outcomes[row["reply_to"]]["pending_id"] if "reply_to" in row else None
            msg=Message(row["message_id"],"u",row["role"],row["text"],datetime.fromisoformat(row["sent_at"]))
            outcomes[msg.message_id]=self.db.submit(msg,conversation_id=row["conversation_id"],pending_id=token)
        self.assertEqual([r["action"] for r in outcomes.values()],
                         ["clarify","written","clarify","written","clarify","clarify",
                          "written","clarify","written","clarify","skip"])
        self.assertEqual(outcomes["c2"]["missing_fields"],["time"])
        self.assertEqual(outcomes["c3"]["source_message_ids"],["c1","c2","c3"])
        history=self.db.history(outcomes["a2"]["memory_id"])
        self.assertEqual([v["after_fen"] for v in history],[100000,180000,0,200000])
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM pending").fetchone()[0],0)
