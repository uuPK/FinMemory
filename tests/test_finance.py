"""No external data. Regression checks for the financial verifier and host handoff."""
from unittest import TestCase
from unittest.mock import Mock
from finmemory.ledger import Ledger
from tests.test_hybrid import message, response
from finmemory.hybrid import evaluate
from finmemory.models import Plan


class FinanceTests(TestCase):
    def decide(self, text, **fields):
        return evaluate(message(text), [Plan("ret", "u", "养老", 500000)],
                        user_id="u", provider=lambda *_: response(**fields)).decision

    def test_action_word_and_context_outside_amount(self):
        self.assertEqual(self.decide("养老四月定为3000元。", verb="定为").action, "allow")
        self.assertEqual(self.decide("收益率不到3%，养老四月改成3000元。").action, "allow")

    def test_no_invented_change(self):
        for text, args in [
            ("养老四月改成3000元。", {"intent": "ask"}),
            ("养老四月改成3000元。", {"intent": "skip"}),
            ("养老四月改成3000元。", {"verb": "调整到"}),
            ("养老四月改成3000元到4000元。", {}),
            ("养老四月加到3000元。", {"verb":"加到", "operation":"add"}),
            ("养老四月改成3000元。", {"operation":"resume"}),
        ]:
            with self.subTest(text=text, args=args):
                self.assertIsNone(self.decide(text, **args).change)

    def test_model_ask_then_local_answer(self):
        provider = Mock(return_value=response(intent="ask",goal="",verb="定投",
                       time="",frequency="每月",operation="create"))
        db = Ledger(":memory:", user_id="u", provider=provider)
        self.addCleanup(db.close)
        draft = db.submit(message("每月定投3000元"), conversation_id="c")
        self.assertEqual(draft["missing_fields"],["goal"])
        done = db.submit(message("教育金","next"),conversation_id="c",pending_id=draft["pending_id"])
        self.assertEqual(done["action"],"written")
        self.assertEqual(done["source_message_ids"],["m","next"])
        self.assertEqual(provider.call_count,1)
        self.assertEqual(db.audit("m")["pipeline"], "finance-v4")
