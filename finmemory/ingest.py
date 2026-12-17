"""Process ordered messages into a local SQLite ledger."""
import argparse
import json
from pathlib import Path
from datetime import date, datetime

from .deepseek import propose
from .ledger import Ledger
from .models import Message


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path, help="JSON with messages in arrival order")
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--user", required=True, help="Offline demo identity")
    p.add_argument("--mode", choices=["rules","deepseek"], default="rules",
                   help="deepseek sends user text and plan names to the DeepSeek API")
    args = p.parse_args()
    data = json.loads(args.input.read_text("utf-8-sig"))
    if "plans" in data:
        p.error("Use a sequential fixture, not a fixed snapshot. Create plans with messages.")
    ledger = Ledger(args.db, user_id=args.user, provider=propose if args.mode=="deepseek" else None)
    try:
        for row in data["messages"]:
            msg = Message(row["message_id"],args.user,row["role"],row["text"],
                          datetime.fromisoformat(row["sent_at"]))
            if row.get("user_id",args.user)!=args.user:
                p.error("Wrong user in data")
            token = row.get("pending_id")
            if "reply_to" in row:
                prior = ledger.audit(row["reply_to"])
                if not prior or not prior.get("pending_id"):
                    p.error("reply_to must reference a pending clarification")
                token = prior["pending_id"]
            result = ledger.submit(msg, conversation_id=row["conversation_id"], pending_id=token)
            print(json.dumps(result, ensure_ascii=False),flush=True)
            if result["action"]=="error":
                p.error(result["detail"])
        for q in data.get("queries",[]):
            origin = ledger.audit(q["creation_id"])
            if not origin or not origin["plan_id"]:
                p.error("No committed plan for this query")
            ans = ledger.lookup(origin["plan_id"],date.fromisoformat(q["day"]))
            print(json.dumps({"day":q["day"],"version":ans},ensure_ascii=False))
    finally:
        ledger.close()


if __name__=="__main__":
    main()
