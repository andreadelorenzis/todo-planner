"""HTTP API of the goal planner (FastAPI) and the PWA. Every /api route but /api/health needs
`Authorization: Bearer <TODO_TOKEN>`; /mcp needs MCP_TOKEN (default: the same token).

  GET  /api/status | /api/today?date= | /api/week?start= | /api/roadmap | /api/goals | /api/goals/{id} | /api/notices
  POST /api/notices/{read|asked}                    the alerts are read; a decision was shown
  POST /api/tasks {text, day?, goal_id?, hours?}    an own todo
  PATCH /api/tasks/{id} {text?, day?, time?}        an own todo or event
  POST /api/tasks/{id}/done {done, hours?}          hours = the ones really worked
  POST /api/tasks/{id}/{suggest|link}               "Elabora": the AI proposes goal and hours; the user confirms
  DELETE /api/tasks/{id}                            an open todo
  POST /api/auto/goals                              the AI says where the work of each goal shows up
  POST /api/auto/day {day?}                         the AI reads what was done in a day
  GET  /api/auto/questions  POST /api/auto/questions/{id} {goal_id?, text?, skip?}   DELETE /api/auto/activity/{id}
  POST /api/goals {text, category, priority, type, deadline?}     a goal that is not in the note
  POST /api/goals/{id}/{complete|fail|reopen|restart|undo|measure|tick|check|deps|hours|preview}
  PATCH/DELETE /api/goals/{id}
  POST /api/fix/{id}/{suggest|draft|undo}  POST /api/fix/check {items}      the page "To fix"
  GET/POST /api/difficulty {mode}                   the modes with their P1 date; choosing one makes the plan again
  GET  /api/note  POST /api/import/preview  POST /api/import/{id}/apply {confirm}  POST /api/import/{id}/cancel
  POST /api/ai {provider}                           gemini, claude or claude2
  GET/POST /api/backups  POST /api/backups/{name}/restore {confirm}
  GET  /api/proposals  POST /api/proposals/{id}/{approve|reject|undo}
  GET/POST/DELETE /api/chat
  GET /api/push/key  POST /api/push/subscribe|unsubscribe|test
"""
import secrets
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.routing import Route

from . import actions, ai, assistant, auto, backup, llm, config, db, fix, game, importer, mcp_server, migrate, proposals, push, \
    scheduler, season


@asynccontextmanager
async def lifespan(_app):
    db.conn()
    try:
        migrate.run()
    except Exception as e:
        print(f"[migrate] {e!r}", flush=True)
    stop = scheduler.start() if config.SCHEDULER else None
    async with mcp_server.endpoint.lifespan():
        yield
    if stop:
        stop.set()


app = FastAPI(title="goal-planner", docs_url=None, redoc_url=None, lifespan=lifespan)


def require_token(request: Request) -> None:
    if config.NO_AUTH:
        return
    if not config.ACCESS_TOKEN:
        raise HTTPException(503, "TODO_TOKEN non configurato sul server")
    auth = request.headers.get("authorization", "")
    if not secrets.compare_digest(auth.encode(), f"Bearer {config.ACCESS_TOKEN}".encode()):
        raise HTTPException(401, "Token non valido", headers={"WWW-Authenticate": "Bearer"})


auth = [Depends(require_token)]


def _bad(e: Exception, code: int = 400):
    raise HTTPException(code, str(e))


@app.get("/api/health")
def health():
    return {"ok": True, "auth": not config.NO_AUTH}


# ---------------------------------------------------------------- views

@app.get("/api/status", dependencies=auth)
def get_status():
    game.ensure_day()
    return {**game.status(), "pending": len(proposals.listing("pending")),
            "ai": llm.available() is None, "today": config.today().isoformat(), "difficulty": game.difficulty(), "notices": game.notices(), "auto": auto.state()}


@app.get("/api/today", dependencies=auth)
def get_today(date: str | None = None):
    return game.today_view(game.parse_day(date))


@app.get("/api/week", dependencies=auth)
def get_week(start: str | None = None):
    return game.week_view(game.parse_day(start) or config.today())


@app.get("/api/roadmap", dependencies=auth)
def get_roadmap():
    return game.roadmap_view()


@app.get("/api/goals", dependencies=auth)
def get_goals():
    return game.goals_view()


@app.get("/api/goals/{goal_id}", dependencies=auth)
def get_goal(goal_id: str):
    return _do(lambda: game.goal_view(goal_id), changed=False)


@app.get("/api/notices", dependencies=auth)
def get_notices():
    return game.notices()


@app.get("/api/calendar", dependencies=auth)
def get_calendar():
    return game.calendar_view()


class KeyIn(BaseModel):
    key: str = ""


@app.post("/api/notices/{action}", dependencies=auth)
def notices_seen(action: str, body: KeyIn | None = None):
    if action == "read":
        game.alerts_read()
    elif action == "asked" and body and body.key:
        game.asked(body.key)
    else:
        raise HTTPException(404, "azione sconosciuta")
    return game.notices()


def _do(fn, changed: bool = True):
    """Runs a change: the errors of the rules become HTTP errors."""
    try:
        res = fn()
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "non trovato")
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    except llm.AIError as e:
        raise HTTPException(503, str(e))
    if changed:
        db.kv_set("last_change", game.now_iso())
    return res


def _changed(fn) -> dict:
    """A change that can move XP: the answer carries the new status."""
    res = _do(fn)
    return {"status": game.status(), "result": res}


# ---------------------------------------------------------------- tasks

class TaskIn(BaseModel):
    text: str
    day: str | None = None
    goal_id: str | None = None
    hours: float | None = None
    time: str | None = None         # HH:MM: an event


@app.post("/api/tasks", dependencies=auth)
def add_task(body: TaskIn):
    return {"id": _do(lambda: actions.add_task(body.text, body.day, body.goal_id, body.hours, time=body.time))}


class TaskEdit(BaseModel):
    text: str | None = None
    day: str | None = None
    time: str | None = None


@app.patch("/api/tasks/{task_id}", dependencies=auth)
def task_edit(task_id: int, body: TaskEdit):
    _do(lambda: actions.edit_task(task_id, body.model_dump(exclude_unset=True)))
    return {"ok": True}


class DoneIn(BaseModel):
    done: bool = True
    hours: float | None = None


@app.post("/api/tasks/{task_id}/done", dependencies=auth)
def task_done(task_id: int, body: DoneIn):
    t = db.get("tasks", task_id)
    if t and not body.done and auto.untick(task_id):
        return {"status": game.status(), "result": None}
    g = game.goal(t.get("goal_id")) if t else None
    before = game.GO.left_hours(g) if g else None
    res = _changed(lambda: actions.set_task_done(task_id, body.done, body.hours))
    res["result"] = {"goal": g["name"], "before": before, "left": game.GO.left_hours(g)} if g and g["gtype"] == "planned" and not game.GO.counted(g["id"]) else None
    return res


@app.post("/api/tasks/{task_id}/suggest", dependencies=auth)
def task_suggest(task_id: int):
    t = db.get("tasks", task_id)
    if not t:
        raise HTTPException(404, "attività non trovata")
    gs = [g for g in game.goals() if g["gtype"] == "planned" and not game.closed(g)]
    return _do(lambda: ai.link_todo(t["text"], gs), changed=False) if gs else {"goal_id": None, "hours": 1}


class LinkIn(BaseModel):
    goal_id: str
    hours: float | None = None


@app.post("/api/tasks/{task_id}/link", dependencies=auth)
def task_link(task_id: int, body: LinkIn):
    _do(lambda: actions.link_task(task_id, body.goal_id, body.hours))
    return {"ok": True}


@app.delete("/api/tasks/{task_id}", dependencies=auth)
def task_delete(task_id: int):
    t = db.get("tasks", task_id)
    if not t:
        raise HTTPException(404, "attività non trovata")
    if t["done_at"]:
        raise HTTPException(409, "un'attività fatta non si cancella")
    if t["source"] == "plan":
        raise HTTPException(409, "le attività del piano non si cancellano")
    db.delete("tasks", task_id)
    game.log("task", f"deleted · {t['text']}")
    return {"ok": True}


# ---------------------------------------------------------------- automatic progress (auto.py)

class DayIn(BaseModel):
    day: str | None = None


class AnswerIn(BaseModel):
    goal_id: str | None = None
    text: str = ""
    skip: bool = False


@app.post("/api/auto/goals", dependencies=auth)
def auto_goals():
    return _do(auto.profiles)


@app.post("/api/auto/day", dependencies=auth)
def auto_day(body: DayIn):
    return _changed(lambda: auto.analyze(game.parse_day(body.day) or config.today()))


@app.get("/api/auto/questions", dependencies=auth)
def auto_questions():
    return auto.open_questions()


@app.post("/api/auto/questions/{question_id}", dependencies=auth)
def auto_answer(question_id: int, body: AnswerIn):
    _changed(lambda: auto.answer(question_id, body.goal_id, body.text, body.skip))
    return auto.open_questions()


@app.delete("/api/auto/activity/{activity_id}", dependencies=auth)
def auto_remove(activity_id: int):
    return _changed(lambda: auto.remove(activity_id))


@app.delete("/api/auto/rules", dependencies=auth)
def auto_forget(pattern: str):
    auto.forget(pattern)
    return {"ok": True}


# ---------------------------------------------------------------- goals

class GoalIn(BaseModel):
    """The fields a change of a goal can carry; only the ones sent count."""
    name: str | None = None
    priority: str | None = None
    complexity: int | None = None
    deadline: str | None = None
    not_before: str | None = None
    end_by: str | None = None       # planned: the end chosen by the user; null = the plan decides
    hours: float | None = None
    add_hours: float | None = None
    week_max: float | None = None
    start: float | None = None
    target: float | None = None
    cadence: str | None = None
    count: int | None = None
    total: bool | None = None       # a challenge: N periods in total, not in a row
    source: dict | None = None      # the app the progress comes from; null = by hand
    steps: list[dict] | None = None


class MeasureIn(BaseModel):
    value: float
    note: str = ""


class TickIn(BaseModel):
    period: str
    done: bool = True


class CheckIn(BaseModel):
    index: int
    done: bool = True
    value: float | None = None      # where a step with a target is


class DepIn(BaseModel):
    dep: str
    on: bool = True


class NewGoalIn(BaseModel):
    text: str
    category: str
    priority: str
    type: str
    deadline: str | None = None


@app.post("/api/goals", dependencies=auth)
def goal_add(body: NewGoalIn):
    return _changed(lambda: importer.add_goal(body.text, body.category, body.priority, body.type, body.deadline))


@app.patch("/api/goals/{goal_id}", dependencies=auth)
def goal_edit(goal_id: str, body: GoalIn):
    return _changed(lambda: actions.edit(goal_id, body.model_dump(exclude_unset=True)))


@app.delete("/api/goals/{goal_id}", dependencies=auth)
def goal_delete(goal_id: str):
    return _changed(lambda: actions.delete(goal_id))


@app.post("/api/goals/{goal_id}/preview", dependencies=auth)
def goal_preview(goal_id: str, body: GoalIn):
    return _do(lambda: actions.preview(goal_id, body.model_dump(exclude_unset=True)), changed=False)


@app.post("/api/goals/{goal_id}/measure", dependencies=auth)
def goal_measure(goal_id: str, body: MeasureIn):
    return _changed(lambda: actions.add_measure(goal_id, body.value, body.note))


@app.delete("/api/goals/{goal_id}/measure", dependencies=auth)
def goal_unmeasure(goal_id: str):
    return _changed(lambda: actions.drop_measures(goal_id))


@app.post("/api/goals/{goal_id}/tick", dependencies=auth)
def goal_tick(goal_id: str, body: TickIn):
    return _changed(lambda: actions.set_tick(goal_id, body.period, body.done))


@app.post("/api/goals/{goal_id}/check", dependencies=auth)
def goal_check(goal_id: str, body: CheckIn):
    return _changed(lambda: actions.set_check(goal_id, body.index, body.done, body.value))


@app.post("/api/goals/{goal_id}/deps", dependencies=auth)
def goal_deps(goal_id: str, body: DepIn):
    _do(lambda: actions.set_dep(goal_id, body.dep, body.on))
    return game.roadmap_view()


@app.post("/api/goals/{goal_id}/hours", dependencies=auth)
def goal_hours(goal_id: str):
    return {"hours": _do(lambda: ai.estimate_hours(game.need(goal_id)), changed=False)}


@app.post("/api/goals/{goal_id}/reopen", dependencies=auth)
def goal_reopen(goal_id: str, body: GoalIn):
    return _changed(lambda: actions.reopen(goal_id, body.hours, body.deadline))


@app.post("/api/goals/{goal_id}/{action}", dependencies=auth)
def goal_action(goal_id: str, action: str):
    fn = {"complete": actions.set_completed, "fail": actions.fail, "restart": actions.restart, "start": actions.start, "undo": actions.undo_goal}.get(action)
    if not fn:
        raise HTTPException(404, "azione sconosciuta")
    return _changed(lambda: fn(goal_id))


# ---------------------------------------------------------------- goals to fix

class FixIn(BaseModel):
    id: str = ""
    text: str | None = None
    type: str | None = None
    start: float | None = None
    target: float | None = None


class FixesIn(BaseModel):
    items: list[FixIn]


@app.post("/api/fix/check", dependencies=auth)
def fix_check(body: FixesIn):
    return _do(lambda: fix.check([i.model_dump() for i in body.items]))


@app.post("/api/fix/{goal_id}/draft", dependencies=auth)
def fix_draft(goal_id: str, body: FixIn):
    _do(lambda: fix.draft(goal_id, body.text, body.type, body.start, body.target))
    return {"ok": True}


@app.post("/api/fix/{goal_id}/suggest", dependencies=auth)
def fix_suggest(goal_id: str):
    return {"text": _do(lambda: fix.suggest(goal_id), changed=False)}


@app.post("/api/fix/{goal_id}/undo", dependencies=auth)
def fix_undo(goal_id: str):
    _do(lambda: fix.back(goal_id))
    return {"ok": True}


# ---------------------------------------------------------------- import and backups

@app.get("/api/note", dependencies=auth)
def note():
    return {**importer.note_info(), "backups": backup.listing(), "keep": config.BACKUP_KEEP,
            "backup_at": config.BACKUP_AT, "ai": llm.options()}


class AiIn(BaseModel):
    provider: str


@app.post("/api/ai", dependencies=auth)
def ai_choose(body: AiIn):
    _do(lambda: llm.choose(body.provider), changed=False)
    return {"ai": llm.options()}


@app.post("/api/import/preview", dependencies=auth)
def import_preview():
    try:
        return importer.preview()
    except importer.ImportError_ as e:
        _bad(e)


class ConfirmIn(BaseModel):
    confirm: bool = False


@app.post("/api/import/{import_id}/apply", dependencies=auth)
def import_apply(import_id: int, body: ConfirmIn):
    if not body.confirm:
        raise HTTPException(400, "serve la conferma")
    try:
        res = importer.apply(import_id)
    except importer.ImportError_ as e:
        _bad(e, 409)
    # without a difficulty the app asks to choose it first
    res["choose_difficulty"] = not game.difficulty()
    return res


# ---------------------------------------------------------------- difficulty

@app.get("/api/difficulty", dependencies=auth)
def get_difficulty():
    """The modes with the date the P1 goals would be done by (the plan made for each)."""
    modes = []
    last = season.season_end(game.season()).isoformat() if game.season() else ""
    for mid, m in season.MODES.items():
        p1 = game.p1_by(mid) if game.season() is not None else None
        modes.append({"id": mid, "name": m["name"], "rank": m["rank"], "desc": m["desc"],
                      "tasks": f"{m['tasks'][0]}–{m['tasks'][1]}", "n": m["tasks"][1],
                      "focus": f"~{m['hours']:g} h", "rest": f"{len(m['rest'])} / wk" if m["rest"] else "None",
                      "p1_by": p1, "p1_late": bool(p1 and p1 > last), "week_hours": season.week_hours(mid)})
    return {"current": game.difficulty(), "modes": modes, "season": game.season(), "goals": len(game.goals())}


class DifficultyIn(BaseModel):
    mode: str


@app.post("/api/difficulty", dependencies=auth)
def set_difficulty(body: DifficultyIn):
    if body.mode not in season.MODES:
        raise HTTPException(400, "difficoltà sconosciuta")
    old = game.difficulty()
    db.kv_set("difficulty", body.mode)
    if old != body.mode:
        game.log("difficulty", f"{season.MODES[old]['name'] if old in season.MODES else 'none'} → {season.MODES[body.mode]['name']}")
    game.replan(anew=old != body.mode)
    return {"ok": True, "difficulty": body.mode}


@app.post("/api/import/{import_id}/cancel", dependencies=auth)
def import_cancel(import_id: int):
    importer.cancel(import_id)
    return {"ok": True}


@app.get("/api/backups", dependencies=auth)
def backups():
    return backup.listing()


@app.post("/api/backups", dependencies=auth)
def backup_now():
    return backup.create("manual")


@app.post("/api/backups/{name}/restore", dependencies=auth)
def backup_restore(name: str, body: ConfirmIn):
    if not body.confirm:
        raise HTTPException(400, "serve la conferma")
    try:
        res = backup.restore(name)
        migrate.run()
        return res
    except (ValueError, FileNotFoundError) as e:
        _bad(e, 404)


# ---------------------------------------------------------------- proposals, chat

@app.get("/api/proposals", dependencies=auth)
def proposals_list(status: str | None = None):
    return proposals.listing(status)


@app.post("/api/proposals/{pid}/{action}", dependencies=auth)
def proposal_action(pid: int, action: str):
    try:
        if action == "approve":
            p = proposals.decide(pid, True)
        elif action == "reject":
            p = proposals.decide(pid, False)
        elif action == "undo":
            p = proposals.undo(pid)
        else:
            raise HTTPException(404, "azione sconosciuta")
    except proposals.ProposalError as e:
        _bad(e, 409)
    return {"proposal": p, "status": game.status()}


class ChatIn(BaseModel):
    text: str


@app.get("/api/chat", dependencies=auth)
def chat_history():
    return assistant.history()


@app.post("/api/chat", dependencies=auth)
def chat_send(body: ChatIn):
    try:
        return assistant.send(body.text)
    except ValueError as e:
        _bad(e)


@app.delete("/api/chat", dependencies=auth)
def chat_clear():
    assistant.clear()
    return {"ok": True}


# ---------------------------------------------------------------- push

@app.get("/api/push/key", dependencies=auth)
def push_key():
    return {"key": push.keys()["public"], "devices": len(push.subscriptions())}


@app.post("/api/push/subscribe", dependencies=auth)
async def push_subscribe(request: Request):
    try:
        return {"devices": push.subscribe(await request.json())}
    except ValueError as e:
        _bad(e)


class EndpointIn(BaseModel):
    endpoint: str


@app.post("/api/push/unsubscribe", dependencies=auth)
def push_unsubscribe(body: EndpointIn):
    push.unsubscribe(body.endpoint)
    return {"ok": True}


@app.post("/api/push/test", dependencies=auth)
def push_test():
    return {"sent": push.notify("System", "Notifications are on.", tag="test")}


# ---------------------------------------------------------------- MCP and the PWA

app.router.routes.append(Route("/mcp", endpoint=mcp_server.endpoint))
app.router.routes.append(Route("/mcp/", endpoint=mcp_server.endpoint))


@app.get("/")
def index():
    return FileResponse(config.WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


class Web(StaticFiles):
    """The browser asks each time whether a file changed: an old script would not match the API."""
    def file_response(self, *args, **kwargs):
        r = super().file_response(*args, **kwargs)
        r.headers["Cache-Control"] = "no-cache"
        return r


app.mount("/", Web(directory=config.WEB_DIR), name="web")
