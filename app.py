"""ClassRescue: explainable timetable disruption planner for AIgnite 2026."""
from datetime import datetime
from pathlib import Path
import re
import sqlite3

from flask import Flask, jsonify, render_template, request

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "classrescue.db"
app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False

# Exact sample timetable and resource availability from page 3 of the brief.
SAMPLE_TIMETABLE = [
    {"id": 1, "start": 10, "end": 11, "class_name": "SY-A", "subject": "DSA", "faculty": "Patil", "room": "301", "kind": "lecture"},
    {"id": 2, "start": 11, "end": 12, "class_name": "SY-A", "subject": "DBMS Lab", "faculty": "Kulkarni", "room": "Lab 2", "kind": "lab"},
    {"id": 3, "start": 11, "end": 12, "class_name": "SY-B", "subject": "DSA", "faculty": "Patil", "room": "302", "kind": "lecture"},
    {"id": 4, "start": 12, "end": 13, "class_name": "SY-B", "subject": "Maths", "faculty": "Joshi", "room": "302", "kind": "lecture"},
]
FREE_PERIODS = {
    "teachers": {"Deshmukh": [(11, 13)], "Joshi": [(10, 12)], "Kulkarni": [(12, 13)]},
    "rooms": {"303": [(10, 13)], "Lab 1": [(12, 13)]},
}
UNAVAILABLE_WORDS = ("leave", "absent", "unavailable", "not available", "not coming", "won't be", "won’t be", "will not be", "cannot come", "cant come", "not working", "out of order", "faulty", "issue", "closed", "broken", "maintenance", "down")


def connect():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init_db(reset=False):
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY, start INTEGER NOT NULL, end INTEGER NOT NULL,
            class_name TEXT NOT NULL, subject TEXT NOT NULL, faculty TEXT NOT NULL,
            room TEXT NOT NULL, kind TEXT NOT NULL, changed INTEGER NOT NULL DEFAULT 0,
            change_reason TEXT NOT NULL DEFAULT '')""")
        con.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL,
            summary TEXT NOT NULL, created_at TEXT NOT NULL)""")
        count = con.execute("SELECT COUNT(*) FROM timetable").fetchone()[0]
        if reset or count == 0:
            con.execute("DELETE FROM timetable")
            con.execute("DELETE FROM events")
            con.executemany("""INSERT INTO timetable
                (id,start,end,class_name,subject,faculty,room,kind) VALUES
                (:id,:start,:end,:class_name,:subject,:faculty,:room,:kind)""", SAMPLE_TIMETABLE)


def label(start, end):
    def hour(h):
        return f"{h % 12 or 12}:00"
    return f"{hour(start)}–{hour(end)}"


def get_schedule(con=None):
    own = con is None
    con = con or connect()
    result = [dict(r) for r in con.execute("SELECT * FROM timetable ORDER BY start,class_name")]
    if own:
        con.close()
    for item in result:
        item["time"] = label(item["start"], item["end"])
    return result


def overlaps(a, b):
    return a["start"] < b["end"] and b["start"] < a["end"]


def validate_no_clashes(schedule):
    """Independent deterministic validation: teacher, class and room exclusivity."""
    errors = []
    for i, a in enumerate(schedule):
        for b in schedule[i + 1:]:
            if not overlaps(a, b):
                continue
            if a["faculty"].casefold() == b["faculty"].casefold():
                errors.append(f'{a["faculty"]} has overlapping classes ({a["class_name"]} and {b["class_name"]}).')
            if a["class_name"].casefold() == b["class_name"].casefold():
                errors.append(f'{a["class_name"]} has two classes at the same time.')
            if a["room"].casefold() == b["room"].casefold():
                errors.append(f'Room {a["room"]} is assigned to two classes at the same time.')
    return list(dict.fromkeys(errors))


def parse_disruption(message):
    """Rule-based everyday-English parser. Unclear input is never guessed."""
    msg = (message or "").strip()
    low = msg.casefold().replace("’", "'")
    if not msg:
        return {"ok": False, "clarification": "Please describe what is unavailable and when."}

    teacher_names = sorted(set([x["faculty"] for x in SAMPLE_TIMETABLE] + list(FREE_PERIODS["teachers"])), key=len, reverse=True)
    teacher = next((n for n in teacher_names if re.search(r"\b" + re.escape(n.casefold()) + r"\b", low)), None)
    room = next((n for n in ("Lab 2", "Lab 1", "Room 303", "303", "301", "302") if re.search(r"\b" + re.escape(n.casefold()) + r"\b", low)), None)
    if room == "Room 303":
        room = "303"

    after = re.search(r"\b(?:after|post|from|starting|since)\s+(\d{1,2})(?::\d{2})?\s*(?:am|pm)?\b", low)
    between = re.search(r"\b(\d{1,2})\s*(?:-|to|until|till)\s*(\d{1,2})\b", low)
    all_day = any(term in low for term in ("today", "all day", "whole day", "for the day"))
    has_outage = any(term in low for term in UNAVAILABLE_WORDS)
    if teacher and has_outage:
        start = int(after.group(1)) if after else (int(between.group(1)) if between else 10)
        end = 13 if all_day or after else (int(between.group(2)) if between else 13)
        if start == 1: start = 13
        if end == 1: end = 13
        if not 10 <= start < end <= 13:
            return {"ok": False, "clarification": "Please specify a time between 10 and 1, such as 'after 11'."}
        return {"ok": True, "type": "teacher", "resource": teacher, "start": start, "end": end, "message": msg}
    if room and has_outage:
        start = int(after.group(1)) if after else (int(between.group(1)) if between else 10)
        end = 13 if all_day or after else (int(between.group(2)) if between else 13)
        if start == 1: start = 13
        if end == 1: end = 13
        if not 10 <= start < end <= 13:
            return {"ok": False, "clarification": "Please specify a valid time between 10 and 1."}
        return {"ok": True, "type": "room", "resource": room, "start": start, "end": end, "message": msg}
    if teacher:
        return {"ok": False, "clarification": f"I found {teacher}, but couldn't confirm the disruption. Is {teacher} unavailable, and from what time?"}
    if room:
        return {"ok": False, "clarification": f"I found {room}. Please say whether it is unavailable and when, for example 'Lab 2 PCs are down today'."}
    return {"ok": False, "clarification": "I couldn't identify an unavailable teacher or room. Try 'Patil sir is on leave after 11' or 'Lab 2 PCs are down today'."}


def is_free(resource_type, name, start, end):
    return any(a <= start and b >= end for a, b in FREE_PERIODS[resource_type].get(name, []))


def affected_classes(schedule, issue):
    if issue["type"] == "teacher":
        matches = [x for x in schedule if x["faculty"].casefold() == issue["resource"].casefold()]
    else:
        matches = [x for x in schedule if x["room"].casefold() == issue["resource"].casefold()]
    return [x for x in matches if overlaps(x, {"start": issue["start"], "end": issue["end"]})]


def options_for(item, issue, schedule):
    options = []
    duration = item["end"] - item["start"]
    if issue["type"] == "teacher":
        for teacher in FREE_PERIODS["teachers"]:
            if teacher.casefold() == issue["resource"].casefold() or not is_free("teachers", teacher, item["start"], item["end"]):
                continue
            proposal = dict(item, faculty=teacher)
            trial = [x for x in schedule if x["id"] != item["id"]] + [proposal]
            if not validate_no_clashes(trial):
                options.append({"faculty": teacher, "room": item["room"], "start": item["start"], "end": item["end"], "reason": f"{teacher} is listed as free during {label(item['start'], item['end'])}; the class and room remain unchanged."})
    else:
        # First try the same period, then later periods. Labs can only move to labs.
        starts = [item["start"]] + list(range(item["end"], 13))
        for start in starts:
            end = start + duration
            if end > 13:
                continue
            for room, _periods in FREE_PERIODS["rooms"].items():
                if room.casefold() == issue["resource"].casefold():
                    continue
                if item["kind"] == "lab" and not room.casefold().startswith("lab"):
                    continue
                if not is_free("rooms", room, start, end):
                    continue
                if start != item["start"] and not is_free("teachers", item["faculty"], start, end):
                    continue
                proposal = dict(item, start=start, end=end, room=room)
                trial = [x for x in schedule if x["id"] != item["id"]] + [proposal]
                if not validate_no_clashes(trial):
                    reason = f"{room} is free during {label(start, end)}; the existing teacher remains available."
                    if item["kind"] == "lab":
                        reason += " A laboratory has been selected for this lab session."
                    options.append({"faculty": item["faculty"], "room": room, "start": start, "end": end, "reason": reason})
            if options:
                break
    return options


def build_plan(message):
    issue = parse_disruption(message)
    if not issue["ok"]:
        return {"ok": False, "clarification": issue["clarification"]}
    schedule = get_schedule()
    affected = affected_classes(schedule, issue)
    if not affected:
        return {"ok": True, "message": f'No scheduled classes for {issue["resource"]} overlap the reported period.', "affected": [], "proposals": [], "failures": [], "notice": "", "schedule": schedule}

    proposals, failures = [], []
    working = [dict(x) for x in schedule]
    for item in affected:
        options = options_for(item, issue, working)
        if not options:
            failures.append({"id": item["id"], "class_name": item["class_name"], "subject": item["subject"], "time": item["time"], "reason": "No free compatible replacement was found without creating a teacher, class or room clash."})
            continue
        chosen = options[0]
        after = dict(item, start=chosen["start"], end=chosen["end"], time=label(chosen["start"], chosen["end"]), faculty=chosen["faculty"], room=chosen["room"], changed=1, change_reason=chosen["reason"])
        working = [after if x["id"] == item["id"] else x for x in working]
        proposals.append({"before": item, "after": after, "reason": chosen["reason"], "alternatives": options})
    clashes = validate_no_clashes(working)
    if clashes:
        return {"ok": False, "clarification": "The proposed plan was rejected by the independent clash validator: " + " ".join(clashes)}
    notices = [f'Notice: {p["after"]["class_name"]} – {p["after"]["subject"]}: {p["after"]["time"]}. New faculty: {p["after"]["faculty"]}; venue: {p["after"]["room"]}. Please follow the updated timetable.' for p in proposals]
    return {"ok": True, "message": f'{issue["resource"]} unavailable; {len(affected)} class(es) affected; {len(proposals)} replacement(s) available; {len(failures)} unresolved.', "affected": affected, "proposals": proposals, "failures": failures, "notice": "\n".join(notices), "schedule": working, "clashes": []}


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/state")
def state():
    with connect() as con:
        events = [dict(r) for r in con.execute("SELECT * FROM events ORDER BY id DESC LIMIT 12")]
        schedule = get_schedule(con)
    return jsonify({"schedule": schedule, "events": events, "clashes": validate_no_clashes(schedule), "free_periods": FREE_PERIODS})


@app.post("/api/disruptions")
def analyze_disruption():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    if len(message) > 500:
        return jsonify({"ok": False, "clarification": "Please keep the disruption description under 500 characters."}), 400
    plan = build_plan(message)
    return jsonify(plan), (200 if plan["ok"] else 400)


@app.post("/api/confirm")
def confirm_disruption():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    # Rebuild against the latest persisted timetable to avoid stale previews.
    plan = build_plan(message)
    if not plan["ok"]:
        return jsonify(plan), 409
    if not plan["proposals"]:
        return jsonify(plan)
    with connect() as con:
        current = get_schedule(con)
        current_issue = parse_disruption(message)
        current_affected = affected_classes(current, current_issue)
        if {x["id"] for x in current_affected} != {p["before"]["id"] for p in plan["proposals"]} | {f["id"] for f in plan["failures"]}:
            return jsonify({"ok": False, "clarification": "The timetable changed after this plan was prepared. Please analyze the disruption again."}), 409
        for proposal in plan["proposals"]:
            a = proposal["after"]
            con.execute("UPDATE timetable SET start=?,end=?,faculty=?,room=?,changed=1,change_reason=? WHERE id=?", (a["start"], a["end"], a["faculty"], a["room"], proposal["reason"], a["id"]))
        updated = get_schedule(con)
        clashes = validate_no_clashes(updated)
        if clashes:
            con.rollback()
            return jsonify({"ok": False, "clarification": "Update cancelled: " + " ".join(clashes)}), 409
        summary = f'{current_issue["resource"]} unavailable; {len(plan["proposals"])} class(es) updated; {len(plan["failures"])} unresolved.'
        con.execute("INSERT INTO events(message,summary,created_at) VALUES (?,?,?)", (message, summary, datetime.now().strftime("%d %b %Y, %I:%M %p")))
    plan["message"] = summary
    plan["schedule"] = updated
    plan["clashes"] = []
    return jsonify(plan)


@app.post("/api/reset")
def reset():
    init_db(reset=True)
    return jsonify({"ok": True, "schedule": get_schedule()})


@app.get("/health")
def health():
    return jsonify({"status": "ok", "app": "ClassRescue"})


init_db()
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
