"""HTTP API of the goal planner (FastAPI) and the PWA. Every /api route but /api/health needs
`Authorization: Bearer <TODO_TOKEN>`; /mcp needs MCP_TOKEN (default: the same token).

  GET  /api/status | /api/today?date= | /api/week?start= | /api/roadmap | /api/goals
  POST /api/tasks {text, day?, goal_id?}            an own todo (the AI proposes its goal and difficulty)
  POST /api/tasks/{id}/done {done}                  -> {task, status}
  DELETE /api/tasks/{id}                            an open todo
  POST /api/milestones/{id}/done {done}
  POST /api/goals/{id}/complete {completed}  | /api/goals/{id}/measure {value} | PATCH /api/goals/{id}/span
  GET/POST /api/difficulty {mode, plan}             the modes with their P1 date; choosing one starts the season plan
  GET  /api/note  POST /api/import/preview  POST /api/import/{id}/apply {confirm}  POST /api/import/{id}/cancel
  GET/POST /api/backups  POST /api/backups/{name}/restore {confirm}
  GET  /api/proposals  POST /api/proposals/{id}/{approve|reject|undo}
  GET/POST/DELETE /api/chat   GET /api/jobs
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

from . import ai, assistant, backup, claude, config, db, game, importer, mcp_server, migrate, proposals, push, scheduler, season, tools


@asynccontextmanager
async def lifespan(_app):
    db.conn()
    try:
        migrate.old_todos()
    except Exception as e:  # the old file is optional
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
    return {**game.status(), "pending": len(proposals.listing("pending")), "jobs": _running_jobs(),
            "ai": claude.available() is None, "today": config.today().isoformat(), "difficulty": game.difficulty()}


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


# ---------------------------------------------------------------- tasks

class TaskIn(BaseModel):
    text: str
    day: str | None = None
    goal_id: str | None = None


def _classify_later(task_id: int, text: str) -> None:
    def work():
        try:
            c = ai.classify_todo(text)
        except claude.ClaudeError as e:
            print(f"[todo] {e}", flush=True)
            return
        if not c:
            return
        t = db.get("tasks", task_id)
        if not t or t["done_at"] or t["goal_id"]:
            return
        try:
            proposals.create("update_task", {"task_id": task_id, "goal_id": c["goal_id"],
                                             "difficulty": c["difficulty"], "metric_delta": c["metric_delta"]}, "todo")
        except proposals.ProposalError as e:
            print(f"[todo] {e}", flush=True)
    if claude.available() is None:
        threading.Thread(target=work, daemon=True).start()


@app.post("/api/tasks", dependencies=auth)
def add_task(body: TaskIn):
    try:
        tid = game.add_task(body.text, body.day, body.goal_id, difficulty=2 if body.goal_id else None, source="adhoc")
    except ValueError as e:
        _bad(e)
    if not body.goal_id:
        _classify_later(tid, body.text)
    db.kv_set("last_change", game.now_iso())
    return {"id": tid}


class DoneIn(BaseModel):
    done: bool = True


@app.post("/api/tasks/{task_id}/done", dependencies=auth)
def task_done(task_id: int, body: DoneIn):
    try:
        game.set_task_done(task_id, body.done)
    except KeyError as e:
        _bad(e, 404)
    db.kv_set("last_change", game.now_iso())
    return {"status": game.status()}


@app.delete("/api/tasks/{task_id}", dependencies=auth)
def task_delete(task_id: int):
    t = db.get("tasks", task_id)
    if not t:
        raise HTTPException(404, "attività non trovata")
    if t["done_at"]:
        raise HTTPException(409, "un'attività fatta non si cancella")
    db.delete("tasks", task_id)
    game.log("task", f"deleted · {t['text']}")
    return {"ok": True}


@app.post("/api/milestones/{mid}/done", dependencies=auth)
def milestone_done(mid: int, body: DoneIn):
    if not db.get("milestones", mid):
        raise HTTPException(404, "traguardo non trovato")
    game.set_milestone_done(mid, body.done)
    return {"ok": True}


# ---------------------------------------------------------------- goals

class CompleteIn(BaseModel):
    completed: bool = True


@app.post("/api/goals/{goal_id}/complete", dependencies=auth)
def goal_complete(goal_id: str, body: CompleteIn):
    try:
        game.set_completed(goal_id, body.completed)
    except KeyError as e:
        _bad(e, 404)
    db.kv_set("last_change", game.now_iso())
    return {"status": game.status()}


class MeasureIn(BaseModel):
    value: float
    note: str = ""


@app.post("/api/goals/{goal_id}/measure", dependencies=auth)
def goal_measure(goal_id: str, body: MeasureIn):
    try:
        game.add_measure(goal_id, body.value, body.note)
    except ValueError as e:
        _bad(e)
    db.kv_set("last_change", game.now_iso())
    return {"status": game.status()}


class SpanIn(BaseModel):
    start: str | None = None
    end: str | None = None


@app.patch("/api/goals/{goal_id}/span", dependencies=auth)
def goal_span(goal_id: str, body: SpanIn):
    if not game.goal(goal_id):
        raise HTTPException(404, "obiettivo non trovato")
    try:
        game.set_goal_span(goal_id, body.start, body.end)
    except ValueError as e:
        _bad(e)
    return {"ok": True}


# ---------------------------------------------------------------- import and backups

@app.get("/api/note", dependencies=auth)
def note():
    return {**importer.note_info(), "backups": backup.listing(), "keep": config.BACKUP_KEEP,
            "backup_at": config.BACKUP_AT}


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
    # with a difficulty the season plan follows, as a proposal; without one the app asks to choose it first
    if game.difficulty():
        res["plan_job"] = tools.start_plan_job("season", str(game.season()), "", "system")
    else:
        res["choose_difficulty"] = True
    return res


# ---------------------------------------------------------------- difficulty and season plan

@app.get("/api/difficulty", dependencies=auth)
def get_difficulty():
    """The modes with the date the P1 goals would be done by (the packer run for each)."""
    missing = len(game.unestimated()) if game.season() is not None else 0
    estimating = tools.running("plan_estimate") or tools.running("plan_season")
    if missing and not estimating and claude.available() is None:
        tools.start_plan_job("estimate", "", "", "system")
        estimating = True
    modes = []
    for mid, m in season.MODES.items():
        plan = game.pack_now(mid) if game.season() is not None and not missing else None
        p1_by, late = plan["p1_by"] if plan else None, False
        if plan and not p1_by:
            # not within the season: the date they would be done by if the plan went on
            more = game.pack_now(mid, end=season.season_end(game.season() + 3))
            p1_by, late = (more or {}).get("p1_by"), True
        modes.append({"id": mid, "name": m["name"], "rank": m["rank"], "desc": m["desc"],
                      "tasks": f"{m['tasks'][0]}–{m['tasks'][1]}", "n": m["tasks"][1],
                      "focus": f"~{m['hours']:g} h", "rest": f"{len(m['rest'])} / wk" if m["rest"] else "None",
                      "p1_by": p1_by, "p1_late": late, "week_hours": season.week_hours(mid)})
    return {"current": game.difficulty(), "modes": modes, "missing": missing, "estimating": estimating,
            "season": game.season(), "goals": len(game.goals()), "has_plan": game.season_plan() is not None}


class DifficultyIn(BaseModel):
    mode: str
    plan: bool = True


@app.post("/api/difficulty", dependencies=auth)
def set_difficulty(body: DifficultyIn):
    if body.mode not in season.MODES:
        raise HTTPException(400, "difficoltà sconosciuta")
    old = game.difficulty()
    db.kv_set("difficulty", body.mode)
    if old != body.mode:
        game.log("difficulty", f"{season.MODES[old]['name'] if old in season.MODES else 'none'} → {season.MODES[body.mode]['name']}")
    res = {"ok": True, "difficulty": body.mode}
    if body.plan and game.season() is not None:
        res["plan_job"] = tools.start_plan_job("season", str(game.season()), "", "chat")
    return res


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
        return backup.restore(name)
    except (ValueError, FileNotFoundError) as e:
        _bad(e, 404)


# ---------------------------------------------------------------- proposals, chat, jobs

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


def _running_jobs() -> list[dict]:
    return db.q("SELECT * FROM jobs WHERE status='running' ORDER BY id DESC LIMIT 5")


@app.get("/api/jobs", dependencies=auth)
def jobs():
    return db.q("SELECT * FROM jobs ORDER BY id DESC LIMIT 20")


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


app.mount("/", StaticFiles(directory=config.WEB_DIR), name="web")
