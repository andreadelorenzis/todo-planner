"""The floating assistant: a chat with the AI that reads the planner through tools and changes it only through
proposals. The AI is used as a plain model: the tools are described in the system prompt and the answer is
forced by a JSON schema into {"text", "tool_calls"}; the loop runs the tools and asks again."""
import json

from . import llm, config, db, game, tools

MAX_STEPS = 6
HISTORY = 30

SYSTEM = """You are the assistant of a personal goal planner in the style of an RPG "System" (levels, stats, XP).
The user is Italian: answer in the user's language, briefly. You can read goals, days, weeks, the roadmap and
the status, and you can propose changes. Every change is a proposal: it is applied only when the user approves
it in the Proposals tab. After creating proposals, say what you proposed in one or two lines; never say a change
is done. Read before you propose: use the ids the tools return; tasks already done never change.
The plan is made by an algorithm, not by you: the daily tasks are generic ("work on this goal, 2 h") and follow from
each goal's hours, weekly maximum, deadline, priority and dependencies, and from the difficulty the user chose. To
change the plan propose set_goal (hours, week_max, deadline); to add something to a day propose add_todo.

# Tools
List them in "tool_calls" (several at once if independent); their results arrive in the next message. When you
have what you need, answer in "text" with "tool_calls" empty.

"""


def _tools_text() -> str:
    return "\n\n".join(f"## {t['name']}{' (creates a proposal)' if t['write'] else ''}\n{t['description']}\n"
                       f"Parameters (JSON Schema): {json.dumps(tools.schema(t), ensure_ascii=False)}"
                       for t in tools.TOOLS)


ENVELOPE = {"type": "object", "required": ["text", "tool_calls"], "additionalProperties": False, "properties": {
    "text": {"type": "string"},
    "tool_calls": {"type": "array", "items": {
        "type": "object", "required": ["name", "arguments"], "additionalProperties": False, "properties": {
            "name": {"type": "string", "enum": [t["name"] for t in tools.TOOLS]},
            "arguments": {"type": "string", "description": "the arguments: a JSON object, as text"}}}}}}


def history(limit: int = 60) -> list[dict]:
    rows = db.q("SELECT * FROM chat ORDER BY id DESC LIMIT ?", (limit,))
    return [{"id": r["id"], "at": r["at"], "role": r["role"], **(r["content"] or {})} for r in reversed(rows)]


def clear() -> None:
    db.q("DELETE FROM chat")


def _add(role: str, content: dict) -> int:
    return db.insert("chat", {"at": game.now_iso(), "role": role, "content": content})


def _transcript(msgs: list[dict]) -> str:
    parts = []
    for m in msgs:
        if m["role"] == "user":
            parts.append(f"<user>\n{m.get('text', '')}\n</user>")
        elif m["role"] == "assistant":
            if m.get("text"):
                parts.append(f"<assistant>\n{m['text']}\n</assistant>")
            for c in m.get("calls") or []:
                parts.append(f'<tool_call name="{c["name"]}">{json.dumps(c.get("arguments") or {}, ensure_ascii=False)}</tool_call>')
        elif m["role"] == "tool":
            res = json.dumps(m.get("result"), ensure_ascii=False, default=str)
            if len(res) > 12000:
                res = res[:12000] + "…(truncated)"
            parts.append(f'<tool_result name="{m.get("name")}">{res}</tool_result>')
    return ("Conversation so far (your turns are <assistant> and <tool_call>):\n\n" + "\n".join(parts)
            + "\n\nContinue with your next turn.")


def _args(x) -> dict:
    """The arguments of a tool call: a JSON object, or its text."""
    if isinstance(x, str):
        try:
            x = json.loads(x or "{}")
        except ValueError:
            x = None
    return x if isinstance(x, dict) else {}


def send(text: str) -> dict:
    """One user message: runs the tool loop; returns the new messages and the proposals created."""
    text = (text or "").strip()
    if not text:
        raise ValueError("messaggio vuoto")
    why = llm.available()
    first = _add("user", {"text": text[:4000]})
    if why:
        _add("assistant", {"text": f"The assistant is not available: {why}.", "error": True})
        return {"messages": [m for m in history() if m["id"] >= first], "proposals": []}
    system = SYSTEM + _tools_text() + "\n\n# Context\n" + f"Today is {config.today().isoformat()} ({config.today():%A})."
    created = []
    for _ in range(MAX_STEPS):
        msgs = [m for m in history(HISTORY)]
        try:
            out = llm.ask(system, _transcript(msgs), ENVELOPE)
        except llm.AIError as e:
            _add("assistant", {"text": f"I could not answer: {e}", "error": True})
            break
        calls = [c for c in out.get("tool_calls") or [] if isinstance(c, dict) and c.get("name")]
        calls = [dict(c, arguments=_args(c.get("arguments"))) for c in calls]
        _add("assistant", {"text": (out.get("text") or "").strip(), "calls": calls})
        if not calls:
            break
        for c in calls:
            res = tools.call(c["name"], c.get("arguments") or {}, "chat")
            if isinstance(res, dict) and res.get("proposal"):
                created.append(res["proposal"])
            _add("tool", {"name": c["name"], "result": res})
    else:
        _add("assistant", {"text": "I stopped after too many steps.", "error": True})
    return {"messages": [m for m in history() if m["id"] >= first], "proposals": created}

