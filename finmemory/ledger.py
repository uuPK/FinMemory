"""Append-only monthly plans. Each plan has one currency. No orders or FX trades."""
import json
import sqlite3
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .hybrid import Provider, evaluate
from . import followup
from .models import Message, Plan
from .validation import clarify
from .values import UNITS_PER_MAJOR

_SUPPORTED = ",".join(f"'{code}'" for code in UNITS_PER_MAJOR)
SCHEMA = f"""
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS messages(
 user_id TEXT, message_id TEXT, conversation_id TEXT NOT NULL, role TEXT NOT NULL,
 text TEXT NOT NULL, sent_at TEXT NOT NULL, PRIMARY KEY(user_id,message_id)
);
CREATE TABLE IF NOT EXISTS reviews(
 user_id TEXT, message_id TEXT, action TEXT NOT NULL, reason TEXT NOT NULL, detail TEXT NOT NULL,
 pipeline TEXT NOT NULL, model TEXT, prompt_version TEXT, tokens INTEGER NOT NULL, recorded_at TEXT NOT NULL,
 PRIMARY KEY(user_id,message_id), FOREIGN KEY(user_id,message_id) REFERENCES messages
);
CREATE TABLE IF NOT EXISTS evidence(
 user_id TEXT, message_id TEXT, field TEXT, char_start INTEGER, char_end INTEGER NOT NULL,
 PRIMARY KEY(user_id,message_id,field,char_start),
 FOREIGN KEY(user_id,message_id) REFERENCES reviews
);
CREATE TABLE IF NOT EXISTS versions(
 user_id TEXT, plan_id TEXT, version INTEGER CHECK(version>0), parent_version INTEGER,
 message_id TEXT NOT NULL, goal TEXT NOT NULL, operation TEXT NOT NULL,
 amount_fen INTEGER, before_fen INTEGER, after_fen INTEGER NOT NULL CHECK(after_fen>=0),
 currency TEXT NOT NULL CHECK(currency IN ({_SUPPORTED})), currency_source TEXT NOT NULL,
 frequency TEXT NOT NULL CHECK(frequency='monthly'), frequency_source TEXT NOT NULL,
 valid_from TEXT NOT NULL, valid_to TEXT, recorded_at TEXT NOT NULL,
 PRIMARY KEY(user_id,plan_id,version), UNIQUE(user_id,message_id),
 FOREIGN KEY(user_id,message_id) REFERENCES reviews,
 FOREIGN KEY(user_id,plan_id,parent_version) REFERENCES versions,
 CHECK(valid_to IS NULL OR valid_to>valid_from),
 CHECK(parent_version IS version-1 OR (version=1 AND parent_version IS NULL))
);
CREATE INDEX IF NOT EXISTS plan_source ON versions(user_id,goal,plan_id);
CREATE TABLE IF NOT EXISTS turn_metadata(
 user_id TEXT, message_id TEXT, reply_to TEXT, payload TEXT NOT NULL,
 PRIMARY KEY(user_id,message_id), FOREIGN KEY(user_id,message_id) REFERENCES reviews
);
CREATE TABLE IF NOT EXISTS pending(
 user_id TEXT, pending_id TEXT, conversation_id TEXT NOT NULL,
 draft TEXT NOT NULL, last_message_id TEXT NOT NULL, revision INTEGER NOT NULL, expires_at TEXT NOT NULL,
 PRIMARY KEY(user_id,pending_id), FOREIGN KEY(user_id,last_message_id) REFERENCES turn_metadata
);
CREATE TRIGGER IF NOT EXISTS approved BEFORE INSERT ON versions WHEN NOT EXISTS
 (SELECT 1 FROM reviews WHERE user_id=NEW.user_id AND message_id=NEW.message_id AND action='allow')
 BEGIN SELECT RAISE(ABORT,'review required'); END;
CREATE TRIGGER IF NOT EXISTS same_currency BEFORE INSERT ON versions WHEN EXISTS
 (SELECT 1 FROM versions WHERE user_id=NEW.user_id AND plan_id=NEW.plan_id
  AND currency<>NEW.currency)
 BEGIN SELECT RAISE(ABORT,'plan currency mismatch'); END;
"""


def _migrate_currency(db):
    """Rebuild the original CNY-only versions table atomically, preserving IDs and FK links."""
    query = "SELECT sql FROM sqlite_master WHERE type='table' AND name='versions'"
    legacy = "CHECK(currency='CNY')"
    if legacy not in db.execute(query).fetchone()[0]:
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        if legacy not in db.execute(query).fetchone()[0]:
            return
        objects = db.execute("""SELECT sql FROM sqlite_master WHERE tbl_name='versions'
                             AND type IN ('index','trigger') AND sql IS NOT NULL""").fetchall()
        start = SCHEMA.index("CREATE TABLE IF NOT EXISTS versions")
        ddl = SCHEMA[start:SCHEMA.index(";",start)]
        db.execute(ddl.replace("IF NOT EXISTS versions", "versions_new")
                   .replace("REFERENCES versions,", "REFERENCES versions_new,"))
        db.execute("INSERT INTO versions_new SELECT * FROM versions")
        db.execute("DROP TABLE versions")
        db.execute("ALTER TABLE versions_new RENAME TO versions")
        for obj in objects:
            db.execute(obj[0])
        # All amounts accepted by the old follow-up code were explicitly CNY.
        for row in db.execute("SELECT user_id,pending_id,draft FROM pending").fetchall():
            draft = json.loads(row["draft"])
            if draft.get("amount_fen") and "currency" not in draft:
                draft["currency"] = "CNY"
                db.execute("UPDATE pending SET draft=? WHERE user_id=? AND pending_id=?",
                           (json.dumps(draft),row["user_id"],row["pending_id"]))
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise sqlite3.IntegrityError("Legacy history contains a broken reference")


def utc(dt):
    if dt.utcoffset() is None:
        raise ValueError("A timezone offset is required")
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


class Ledger:
    """Use a trusted user ID from the caller, and one connection per worker."""
    def __init__(self, path: str | Path, *, user_id: str, provider: Provider | None = None,
                 pending_ttl: timedelta = timedelta(minutes=30)):
        if not user_id.strip():
            raise ValueError("User ID is required")
        self.user_id, self.provider = user_id, provider
        if pending_ttl <= timedelta(0):
            raise ValueError("Pending lifetime must be positive")
        self.pending_ttl = pending_ttl
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        _migrate_currency(self.db)
        for table in ("messages","reviews","evidence","versions","turn_metadata"):
            for verb in ("UPDATE","DELETE"):
                self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS keep_{table}_{verb}
                    BEFORE {verb} ON {table}
                    BEGIN SELECT RAISE(ABORT,'history is append-only'); END""")

    def close(self):
        self.db.close()

    def lookup(self, plan_id: str, day: date, *, known_at: datetime | None = None):
        """Last committed revision covering day, as known at an optional system time."""
        cutoff = utc(known_at) if known_at else None
        row = self.db.execute("""SELECT * FROM versions WHERE user_id=? AND plan_id=?
            AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)
            AND (? IS NULL OR recorded_at<=?) ORDER BY version DESC LIMIT 1""",
            (self.user_id,plan_id,day.isoformat(),day.isoformat(),cutoff,cutoff)).fetchone()
        return dict(row) if row else None

    def history(self, plan_id: str):
        return [dict(row) for row in self.db.execute("""SELECT * FROM versions
                WHERE user_id=? AND plan_id=? ORDER BY version""",(self.user_id,plan_id))]

    def audit(self, message_id: str):
        params = (self.user_id,message_id)
        row = self.db.execute("""SELECT m.*,r.action,r.reason,r.detail,r.pipeline,r.model,
            r.prompt_version,r.tokens,r.recorded_at,v.plan_id,v.version FROM messages m
            JOIN reviews r USING(user_id,message_id) LEFT JOIN versions v USING(user_id,message_id)
            WHERE m.user_id=? AND m.message_id=?""",params).fetchone()
        if row is None:
            return None
        meta = self.db.execute("SELECT * FROM turn_metadata WHERE user_id=? AND message_id=?",params).fetchone()
        payload = json.loads(meta["payload"]) if meta else {}
        evidence = []
        for source_id in payload.get("source_message_ids",[message_id]):
            spans = self.db.execute("""SELECT e.field,e.char_start,e.char_end,m.text FROM evidence e
                JOIN messages m USING(user_id,message_id)
                WHERE e.user_id=? AND e.message_id=? ORDER BY e.char_start""",(self.user_id,source_id))
            for e in spans:
                evidence.append(dict(message_id=source_id,field=e["field"],char_start=e["char_start"],
                                     char_end=e["char_end"],quote=e["text"][e["char_start"]:e["char_end"]]))
        return dict(row,evidence=evidence,reply_to=meta["reply_to"] if meta else None,**payload)

    @staticmethod
    def _response(row):
        # Audit keeps the original decision. The host sees "written" only after COMMIT.
        ask = row["action"]=="clarify"
        return {**row, "action":"written" if row["version"] is not None else row["action"],
                "memory_id":row["plan_id"], "needs_clarification":ask,
                "suggested_question":row["detail"] if ask else None,
                "missing_fields":row.get("missing_fields",[row["reason"]] if ask else []),
                "candidate":row.get("candidate"),"pending_id":row.get("pending_id")}

    def _plans(self, day):
        plans = []
        for r in self.db.execute("""SELECT plan_id,goal,after_fen,currency,frequency FROM versions
                WHERE user_id=? AND version=1""",(self.user_id,)):
            active = self.lookup(r["plan_id"],day)
            current = active or r
            plans.append(Plan(r["plan_id"],self.user_id,r["goal"],current["after_fen"],
                              current["currency"],current["frequency"]))
        return plans

    def _revision(self):
        return self.db.execute("SELECT COUNT(*) FROM versions WHERE user_id=?",(self.user_id,)).fetchone()[0]

    def _duplicate(self, m, conversation, pending_id):
        row = self.audit(m.message_id)
        if row and (row["conversation_id"],row["sent_at"],row["role"],row["text"]) != (
                conversation,m.sent_at.isoformat(),m.role,m.text):
            raise ValueError("Message ID reused with different input")
        if row and row["reply_to"]!=pending_id:
            raise ValueError("Message ID reused with a different pending request")
        return self._response(row) if row else None

    def submit(self, message: Message, *, conversation_id: str, pending_id: str | None = None):
        if message.user_id!=self.user_id or not conversation_id.strip():
            raise ValueError("Invalid owner or conversation")
        if pending_id is not None and (not pending_id or message.role!="user"):
            raise ValueError("Invalid pending reply")
        previous = self._duplicate(message,conversation_id,pending_id)
        if previous:
            return previous
        revision = self._revision()
        plans = self._plans(message.sent_at.date())
        sources = []
        reply = None
        if pending_id is None:
            result = evaluate(message,plans,user_id=self.user_id,provider=self.provider)
            c,d,reply,draft = result.candidate,result.decision,result.reply,result.draft
            if d.action=="error" and d.reason=="model":
                # A transport failure can be retried with the same message ID.
                return self._response({"message_id":message.message_id,"action":"error","reason":"model",
                        "detail":d.detail,"version":None,"plan_id":None,"tokens":0})
        ids = (self.user_id,message.message_id)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            previous = self._duplicate(message,conversation_id,pending_id)
            if previous:
                return previous
            if revision!=self._revision():
                raise RuntimeError("Plans changed during extraction. Retry from a fresh snapshot.")
            now = utc(datetime.now(timezone.utc))
            self.db.execute("DELETE FROM pending WHERE user_id=? AND expires_at<=?",(self.user_id,now))
            if pending_id is not None:
                record = self.db.execute("""SELECT * FROM pending WHERE user_id=? AND pending_id=?
                    AND conversation_id=? AND revision=?""",
                    (self.user_id,pending_id,conversation_id,revision)).fetchone()
                if not record:
                    return self._response(dict(message_id=message.message_id,action="error",
                        reason="invalid_pending",detail="待确认记录无效、过期或计划已变，请重新说明。",version=None,
                        plan_id=None,tokens=0))
                last = self.audit(record["last_message_id"])
                if message.sent_at < datetime.fromisoformat(last["sent_at"]):
                    raise ValueError("Reply predates the instruction")
                sources = last["source_message_ids"]
                c,d,draft = followup.answer(followup.Draft(**json.loads(record["draft"])),message,plans)
                self.db.execute("DELETE FROM pending WHERE user_id=? AND pending_id=?",(self.user_id,pending_id))
            if d.change:
                plan_id = c.plan_id or uuid4().hex
                old = self.lookup(plan_id,c.start)
                history = self.history(plan_id)
                before = old["after_fen"] if old else None
                if c.operation!="create" and old is None:
                    d=clarify("plan")
                elif c.currency not in UNITS_PER_MAJOR or (old and c.currency!=old["currency"]):
                    d=clarify("currency")
                elif c.operation=="add" and any(
                        c.start.isoformat()<t and (not c.end or t<c.end.isoformat())
                        for v in history for t in (v["valid_from"],v["valid_to"]) if t):
                    # A single increment across differing base amounts needs separate intervals.
                    d=clarify("scope")
                elif c.operation=="add" and before+c.amount_fen>2**63-1:
                    d=clarify("amount")
            self.db.execute("INSERT INTO messages VALUES (?,?,?,?,?,?)",
                (*ids,conversation_id,message.role,message.text,message.sent_at.isoformat()))
            self.db.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?,?,?)",
                (*ids,d.action,d.reason,d.detail,"followup-fx-v1" if pending_id else "finance-v4" if reply else "rules-fx-v1",
                 reply.model if reply else None,reply.prompt_version if reply else None,
                 reply.tokens if reply else 0,now))
            token = None
            if draft and d.action=="clarify":
                token = pending_id or uuid4().hex
            missing = draft.missing() if token else [d.reason] if d.action=="clarify" else []
            payload = dict(source_message_ids=[*sources,message.message_id],pending_id=token,
                           missing_fields=missing,candidate=followup.public_candidate(c) if d.action in ("clarify","allow") else None)
            self.db.execute("INSERT INTO turn_metadata VALUES (?,?,?,?)",
                            (*ids,pending_id,json.dumps(payload,default=str,ensure_ascii=False)))
            if token:
                expiry = record["expires_at"] if pending_id else utc(datetime.fromisoformat(now)+self.pending_ttl)
                self.db.execute("INSERT INTO pending VALUES (?,?,?,?,?,?,?)",
                    (self.user_id,token,conversation_id,json.dumps(asdict(draft)),message.message_id,revision,expiry))
            for e in c.evidence:
                if not 0<=e.start<e.end<=len(message.text) or message.text[e.start:e.end]!=e.quote:
                    raise ValueError("Broken evidence")
                self.db.execute("INSERT INTO evidence VALUES (?,?,?,?,?)",(*ids,e.field,e.start,e.end))
            if d.change:
                if c.operation=="add":
                    after=before+c.amount_fen
                elif c.operation=="pause":
                    after=0
                else:
                    after=c.amount_fen
                parent=len(history) or None
                self.db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (self.user_id,plan_id,len(history)+1,parent,message.message_id,c.goal,c.operation,
                     c.amount_fen,before,after,c.currency,c.currency_source,c.frequency,c.frequency_source,
                     c.start.isoformat(),c.end.isoformat() if c.end else None,now))
        return self._response(self.audit(message.message_id))
