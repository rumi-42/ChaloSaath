import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .language import extract, missing, normalize, room_details
from .planner import approval_signature, evaluate, rank

DB = Path(os.getenv("CHALOSAATH_DB", "data/trips.sqlite"))
CATALOGUE = json.loads(Path(__file__).with_name("destinations.json").read_text(encoding="utf-8"))
IST = timezone(timedelta(hours=5, minutes=30))

def today():
    return datetime.now(IST).date()

def encode(obj):
    return json.dumps(obj, ensure_ascii=False)

@contextmanager
def connection(write=False):
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        finally:
            if not write:
                db.rollback()

@asynccontextmanager
async def lifespan(_):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS rooms (
            code TEXT PRIMARY KEY, data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS members (
            id TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES rooms(code),
            token_hash TEXT NOT NULL, data TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS destinations (id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS revisions (
            room TEXT REFERENCES rooms(code), number INTEGER, data TEXT NOT NULL,
            PRIMARY KEY (room, number)
        );
        """)
        db.executemany("INSERT OR REPLACE INTO destinations VALUES (?,?)",
                       [(d["id"], encode(d)) for d in CATALOGUE])
        db.commit()
    yield

app = FastAPI(lifespan=lifespan)

class Create(BaseModel):
    speech: str = Field(min_length=1, max_length=500)
    name: str = Field(default="Trip creator", max_length=60)
    language: str = Field(default="en-IN", pattern="^(en-IN|hi-IN|hinglish)$")
    reunion: bool = False
    demo: bool = False

class Join(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    language: str = Field(default="en-IN", pattern="^(en-IN|hi-IN|hinglish)$")

class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=1500)

class Decision(Speech):
    revision: int = Field(ge=1)

class Proposal(BaseModel):
    destination: str
    version: int

def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()

def room(db, code):
    row = db.execute("SELECT * FROM rooms WHERE code=?", (code,)).fetchone()
    if not row:
        raise HTTPException(404, "Room code was not found.")
    return json.loads(row["data"]), row["version"]

def members(db, code):
    return [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM members WHERE room=? ORDER BY rowid", (code,))]

def require(db, code, auth):
    token = auth.removeprefix("Bearer ")
    row = db.execute("SELECT data FROM members WHERE room=? AND token_hash=?",
                     (code, hash_token(token))).fetchone()
    if not row:
        raise HTTPException(401, "Join this room to continue.")
    return json.loads(row["data"])

def save(db, code, info):
    db.execute("UPDATE rooms SET data=?, version=version+1 WHERE code=?", (encode(info), code))

def save_member(db, member):
    db.execute("UPDATE members SET data=? WHERE id=?", (encode(member), member["id"]))

def new_member(db, code, name, language, **values):
    token = secrets.token_urlsafe(32)
    member = {"id": secrets.token_hex(8), "name": name.strip() or "Traveller", "language": language,
              "prefs": {}, "confirmed": False, "approval": "Pending", "change": "", **values}
    db.execute("INSERT INTO members VALUES (?,?,?,?)", (member["id"], code, hash_token(token), encode(member)))
    return member, {"code": code, "token": token, "id": member["id"], "name": member["name"]}

def public_plan(plan, me):
    if not plan:
        return None
    return {**{k: v for k, v in plan.items() if k != "personal"},
            "scores": {k: v["score"] for k, v in plan["personal"].items()},
            "mine": plan["personal"].get(me)}

def public_member(m):
    return {k: m[k] for k in ("id", "name", "language", "confirmed", "approval")} | {
        "preferences": {k: v for k, v in m["prefs"].items() if k in
                        ("categories", "activities", "transport", "stay", "access", "diet")} if m["confirmed"] else {}
    }

def view(db, code, me):
    info, version = room(db, code)
    group = members(db, code)
    proposals, conflicts, question = rank(group, CATALOGUE, info["mode"] == "reunion")
    return {
        **{k: v for k, v in info.items() if k != "plan"}, "code": code, "version": version,
        "plan": public_plan(info.get("plan"), me["id"]), "me": me,
        "members": [public_member(m) for m in group], "proposals": [public_plan(p, me["id"]) for p in proposals],
        "conflicts": conflicts, "question": question,
        "final": bool(info.get("plan") and all(m["approval"] == "Approved" and m["confirmed"] for m in group)),
    }

def install_plan(db, code, info, group, plan):
    previous = info.get("plan")
    if previous == plan:
        return
    affected = []
    for m in group:
        same = previous and plan and m["id"] in previous["personal"] and m["id"] in plan["personal"]
        if not same or approval_signature(previous, m["id"]) != approval_signature(plan, m["id"]):
            m["approval"] = "Pending"
            m["change"] = ""
            save_member(db, m)
            affected.append(m["name"])
    info["plan"] = plan
    info["revision"] += 1
    info["notice"] = (
        "Review requested for " + ", ".join(affected) + "." if plan
        else "The previous itinerary no longer meets the confirmed requirements. Review the ranked alternatives."
    )
    db.execute("INSERT INTO revisions VALUES (?,?,?)", (code, info["revision"], encode(plan)))

@app.get("/api/health")
def health():
    with connection() as db:
        return {"status": "ok", "destinations": db.execute("SELECT count(*) FROM destinations").fetchone()[0]}

@app.post("/api/rooms", status_code=201)
def create(body: Create):
    with connection(True) as db:
        while True:
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
            if not db.execute("SELECT 1 FROM rooms WHERE code=?", (code,)).fetchone():
                break
        info = room_details(body.speech, today()) | {"revision": 0, "plan": None, "notice": "", "demo": body.demo}
        if body.reunion or body.demo:
            info["mode"] = "reunion"
        db.execute("INSERT INTO rooms (code,data) VALUES (?,?)", (code, encode(info)))
        _, session = new_member(db, code, body.name, body.language)
        sessions = [session]
        if body.demo:
            start = today() + timedelta(days=(5 - today().weekday()) % 7 + 7)
            base = {"start": start.isoformat(), "end": (start + timedelta(days=2)).isoformat(), "budget": 11000, "city": "Delhi"}
            sample = [
                ("Asha", {"categories": ["mountains"], "budget": 8000}),
                ("Kabir", {"activities": ["rafting", "adventure"]}),
                ("Meera", {"activities": ["cafés", "sightseeing"]}),
                ("Raj", {"access": ["limited walking", "comfortable transport"], "stay": ["comfortable"], "diet": ["vegetarian"]}),
                ("Tara", {"city": "Patna", "late": 1}),
                ("Dev", {"early": 1, "budget": 7000}),
            ]
            for i, (name, prefs) in enumerate(sample):
                if i == 0:
                    m = require(db, code, session["token"])
                    m.update(name=name, prefs=base | prefs, confirmed=True)
                    save_member(db, m)
                    session["name"] = name
                else:
                    _, item = new_member(db, code, name, "hi-IN" if i == 3 else "en-IN",
                                         prefs=base | prefs, confirmed=True)
                    sessions.append(item)
        return {**session, "demo_members": sessions if body.demo else []}

@app.post("/api/rooms/{code}/join", status_code=201)
def join(code: str, body: Join):
    with connection(True) as db:
        info, _ = room(db, code)
        group = members(db, code)
        if len(group) >= 24:
            raise HTTPException(409, "This prototype supports up to 24 members per room.")
        _, session = new_member(db, code, body.name, body.language)
        if info["plan"]:
            install_plan(db, code, info, group, None)
        save(db, code, info)
        return session

@app.get("/api/rooms/{code}")
def get_room(code: str, authorization: str = Header(default="")):
    with connection() as db:
        return view(db, code, require(db, code, authorization))

@app.post("/api/rooms/{code}/preferences")
def preferences(code: str, body: Speech, authorization: str = Header(default="")):
    with connection(True) as db:
        me = require(db, code, authorization)
        info, _ = room(db, code)
        value = normalize(body.text)
        try:
            prefs = me.get("draft", me["prefs"])
            patch, questions = extract(body.text, today(), prefs)
        except ValueError:
            return {"question": "Please repeat the dates with a valid day, month and optional year."}
        if patch:
            name = patch.pop("name", None)
            if name:
                me["name"] = name
            me["draft"] = prefs | patch
            me["clarification"] = next(iter(questions), None) if questions or "budget" in patch else me.get("clarification")
        elif questions:
            me["clarification"] = questions[0]
        elif value.strip(" .!,।") in {"yes", "yes correct", "yes, correct", "yes correct है", "yes correct", "correct", "confirm", "haan", "haan sahi hai", "हाँ", "correct है"}:
            question = me.get("clarification") or missing(prefs)
            if question:
                return {"question": question}
            me["prefs"] = prefs
            me["confirmed"] = True
            me.pop("draft", None)
            me.pop("clarification", None)
            save_member(db, me)
            if info["plan"]:
                group = members(db, code)
                plan = info["plan"]
                updated = evaluate(group, plan["destination"], date.fromisoformat(plan["start"]),
                                   date.fromisoformat(plan["end"]), info["mode"] == "reunion", prior_meeting=plan["common_day"])
                install_plan(db, code, info, group, None if isinstance(updated, str) else updated)
            save(db, code, info)
            return {"message": "Preferences confirmed."}
        else:
            return {"question": missing(prefs) or "Say confirm if these details are right, or tell me which detail to change."}
        save_member(db, me)
        save(db, code, info)
        return {"question": next(iter(questions), None) or missing(me.get("draft", me["prefs"]))}

@app.post("/api/rooms/{code}/plan")
def choose(code: str, body: Proposal, authorization: str = Header(default="")):
    with connection(True) as db:
        require(db, code, authorization)
        info, version = room(db, code)
        if version != body.version:
            raise HTTPException(409, "The room changed. Review the latest proposals.")
        group = members(db, code)
        options, _, _ = rank(group, CATALOGUE, info["mode"] == "reunion")
        plan = next((p for p in options if p["destination"]["id"] == body.destination), None)
        if plan is None:
            raise HTTPException(409, "That plan is no longer feasible.")
        install_plan(db, code, info, group, plan)
        save(db, code, info)
        return {"message": "Itinerary ready for individual approval."}

@app.post("/api/rooms/{code}/decision")
def decision(code: str, body: Decision, authorization: str = Header(default="")):
    with connection(True) as db:
        me = require(db, code, authorization)
        info, _ = room(db, code)
        if not info["plan"] or not me["confirmed"]:
            raise HTTPException(409, "Confirm preferences and choose a proposal first.")
        if body.revision != info["revision"]:
            raise HTTPException(409, "The itinerary changed. Review your updated schedule before deciding.")
        value = normalize(body.text).strip(" .!,।")
        if value in {"approve", "i approve", "i approve this plan", "mujhe plan pasand hai", "मुझे प्लान pasand hai", "approve है", "योजना approve है"}:
            if me.get("draft"):
                raise HTTPException(409, "Confirm your pending preference changes before approving.")
            me["approval"], me["change"] = "Approved", ""
        elif any(term in value for term in ("change", "reject", "not approve", "nahi", "नहीं",
                                             "kam", "less", "earlier", "later", "wapas", "baad")):
            me["approval"], me["change"] = "Changes requested", body.text
            info["notice"] = f"{me['name']} requested a change. They can revise their preferences or the group can choose another proposal."
        else:
            return {"question": "Say I approve, or name the change you want to request."}
        save_member(db, me)
        save(db, code, info)
        return {"message": me["approval"]}

@app.websocket("/api/rooms/{code}/live")
async def live(ws: WebSocket, code: str):
    await ws.accept()
    try:
        token = await asyncio.wait_for(ws.receive_text(), 10)
        with connection() as db:
            require(db, code, token)
        last = None
        while True:
            with connection() as db:
                _, version = room(db, code)
            if last != version:
                await ws.send_json({"version": version})
                last = version
            try:
                message = await asyncio.wait_for(ws.receive(), 1)
                if message["type"] == "websocket.disconnect":
                    return
            except TimeoutError:
                pass
    except (HTTPException, TimeoutError):
        await ws.close(code=1008)
    except WebSocketDisconnect:
        return
