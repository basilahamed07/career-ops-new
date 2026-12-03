"""The AI choices shown on the CV page: what config/agents.json defines and this server really has."""
import os
import threading
import time

import ai_runner as AR  # scripts/ is put on sys.path by webapp/cvjobs.py

TTL = 60
_cache = {}
_lock = threading.Lock()


def choices(env):
    """[{id, name, ready, reason, note, default_model, models:[{id,name}]}], cached for a minute."""
    key = tuple(sorted(env.items()))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        env = dict(env, PATH=AR._path(env), HOME=env.get("HOME") or os.path.expanduser("~"))
        specs = AR.load_agents()
        out = []
        for agent in specs:
            ok, detail = AR.check_agent_ready(agent, env=env)
            models = AR.list_models(agent, detail, env) if ok else []
            out.append({"id": agent, "name": specs[agent].get("name") or agent, "ready": ok,
                        "reason": "" if ok else detail, "note": specs[agent].get("note", ""),
                        "default_model": AR.default_model(agent, "cv", env),
                        "models": [{"id": i, "name": n} for i, n in models]})
        _cache.clear()
        _cache[key] = (time.time(), out)
        return out


def valid(items, agent, model):
    """True only for ('', '') = automatic, or a ready agent with no model / one of its listed models."""
    if not isinstance(agent, str) or not isinstance(model, str):
        return False
    if not agent:
        return not model
    for a in items:
        if a["id"] == agent and a["ready"]:
            return not model or any(m["id"] == model for m in a["models"])
    return False
