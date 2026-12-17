"""Currency paths through model validation, rule extraction, clarification and persistence."""
import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock
from datetime import date

from finmemory.hybrid import evaluate, money
from finmemory.ledger import Ledger, SCHEMA, _SUPPORTED
from finmemory.models import Plan
from finmemory.values import UNITS_PER_MAJOR
from tests.test_hybrid import message, response


class CurrencyTests(TestCase):
    def test_every_code_rules_and_model(self):
        for code, scale in UNITS_PER_MAJOR.items():
            raw = "215 " + code.lower()
            msg = message("养老每月定投" + raw + "。")
            model = Mock(return_value=response(raw, operation="create", verb="定投",
                                               frequency="每月",time=""))
            for provider in (None,model):
                with self.subTest(code=code, model=provider is not None):
                    c = evaluate(msg,(),user_id="u",provider=provider).decision.change
                    self.assertEqual((c.currency,c.amount_fen),(code,215*scale))
                    self.assertEqual(c.currency_source,"message")

    def test_precision_and_aliases(self):
        for raw,units,code in [
            ("1.2万美金",1200000,"USD"),("HK$1,200.50",120050,"HKD"),
            ("1.003科威特第纳尔",1003,"KWD"),("一万二千日元",12000,"JPY"),
            ("€300.25",30025,"EUR"),("250港币",25000,"HKD"),
            ("£180",18000,"GBP"),("₩1500",1500,"KRW"),("港元100",10000,"HKD"),
            ("0.01美元",1,"USD"),("US$50",5000,"USD"),("￥300人民币",30000,"CNY"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(money(raw),(units,code))
        for raw in ["1.1日元","0.01韩元","2.0001KWD","100.123美元",
                    "USD300欧元","¥200","$1.50","100BTC"]:
            self.assertIsNone(money(raw)[0])

    def test_model_cannot_strip_currency_or_switch_plan(self):
        plan = Plan("p","u","养老",10000,"USD")
        for written,quoted in [("500港币","500"),("500欧元","500欧元"),
                                ("JPY500","500"),("500元","500元"),("500卢比","500"),
                                ("500日元","500"),("500元","500美元")]:
            with self.subTest(text=written,amount=quoted):
                r=evaluate(message("养老四月改成"+written),[plan],user_id="u",
                           provider=Mock(return_value=response(quoted)))
                self.assertIsNone(r.decision.change)
        r=evaluate(message("养老原来100欧元，四月改成300美元"),[plan],user_id="u",
                   provider=Mock(return_value=response("300美元",prior="100欧元")))
        self.assertEqual(r.decision.reason,"prior")

    def test_yen_not_day_of_month(self):
        p = Plan("ret","u","养老",20000,"JPY")
        model = Mock(return_value=response("15000日元"))
        d = evaluate(message("养老四月改成15000日元"),[p],user_id="u",provider=model).decision
        self.assertEqual((d.change.amount_fen,d.change.currency),(15000,"JPY"))
        d = evaluate(message("养老四月15日改成15000日元"),[p],user_id="u",provider=model).decision
        self.assertIsNone(d.change)

    def test_plan_inheritance_and_history(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/"demo.sqlite"
            db=Ledger(p,user_id="u")
            pid=db.submit(message("养老每月定投12000日元。","new"),conversation_id="c")["memory_id"]
            db.close()
            db=Ledger(p,user_id="u")
            try:
                def send(mid,text):
                    return db.submit(message(text,mid),conversation_id="d")
                self.assertEqual(send("m","养老下月起改成15000。")["action"],"written")
                self.assertEqual(send("a","养老四月再加500日元。")["action"],"written")
                self.assertEqual(send("b","养老四月再加500美元。")["action"],"clarify")
                self.assertEqual(send("p","养老五月暂停定投。")["action"],"written")
                self.assertEqual([r["after_fen"] for r in db.history(pid)],[12000,15000,15500,0])
                self.assertTrue(all(r["currency"]=="JPY" for r in db.history(pid)))
                self.assertEqual(db.lookup(pid,date(2026,6,1))["after_fen"],15000)
            finally:
                db.close()

    def test_clarification_carries_currency(self):
        db=Ledger(":memory:",user_id="u")
        self.addCleanup(db.close)
        def send(mid,text,token=None):
            return db.submit(message(text,mid),conversation_id="c",pending_id=token)
        r=send("1","养老每月定投$500")
        self.assertEqual(r["missing_fields"],["currency"])
        self.assertEqual(send("2","日元",r["pending_id"])["action"],"clarify")
        r=send("3","加元",r["pending_id"])
        self.assertEqual(r["action"],"written")
        self.assertEqual(r["candidate"]["currency"],"CAD")
        self.assertEqual(r["evidence"][-1]["quote"],"加元")
        q=send("4","每月定投400港币")
        approved=send("5","教育金",q["pending_id"])
        self.assertEqual(approved["candidate"]["currency"],"HKD")
        q=send("6","教育金改成600美元。")
        self.assertEqual(send("7","下期",q["pending_id"])["reason"],"currency")
        self.assertEqual(len(db.history(approved["memory_id"])),1)

    def test_atomic_legacy_migration(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/"legacy.sqlite"
            con=sqlite3.connect(path)
            con.executescript(SCHEMA.replace("currency IN ("+_SUPPORTED+")","currency='CNY'"))
            con.close()
            # Populate using the old constraint. Do not touch any real user database.
            from unittest.mock import patch
            with patch("finmemory.ledger._migrate_currency"):
                old=Ledger(path,user_id="u")
                r=old.submit(message("养老每月定投3000元。","old"),conversation_id="i")
                pid=r["memory_id"]
                old.submit(message("养老四月改成2000元。","old2"),conversation_id="i")
                oldrows=old.history(pid)
                pending=old.submit(message("每月定投200元","orig"),conversation_id="i")
                with old.db:
                    old.db.execute("UPDATE pending SET draft=json_remove(draft,'$.currency')")
                old.close()
            new=Ledger(path,user_id="u")
            try:
                self.assertEqual(new.history(pid),oldrows)
                self.assertEqual(new.db.execute("PRAGMA foreign_key_check").fetchall(),[])
                completed=new.submit(message("买房","reply"),conversation_id="i",
                                     pending_id=pending["pending_id"])
                self.assertEqual(completed["candidate"]["currency"],"CNY")
                self.assertEqual(completed["action"],"written")
                self.assertEqual(new.submit(message("教育金每月定投200美元。"),conversation_id="i")["action"],"written")
                with self.assertRaises(sqlite3.IntegrityError):
                    new.db.execute("UPDATE versions SET currency='USD'")
            finally:
                new.close()
