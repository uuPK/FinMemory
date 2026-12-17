"""Replay independent examples against a fixed plan snapshot, without writing state."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path

from . import Message, Plan, extract, validate


def replay(data: dict, user_id: str):
    plans = [Plan(**row) for row in data["plans"] if row["user_id"] == user_id]
    for row in data["messages"]:
        if row["user_id"] != user_id:
            raise ValueError("Message owner does not match the caller")
        when = datetime.fromisoformat(row.get("sent_at") or data["sent_at"])
        message = Message(**{**row, "sent_at": when})
        candidate = extract(message, plans)
        decision = validate(message, candidate, plans, user_id=user_id)
        yield candidate, decision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 JSON with plans and messages")
    parser.add_argument("--user", required=True, help="Trusted demo user ID")
    parser.add_argument("--jsonl", action="store_true", help="Include full candidate evidence")
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        for candidate, decision in replay(data, args.user):
            if args.jsonl:
                result = {"candidate": asdict(candidate), "decision": asdict(decision)}
                print(json.dumps(result, default=lambda value: value.isoformat(), ensure_ascii=False))
            else:
                print(candidate.message_id, decision.action, decision.reason, decision.detail)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
