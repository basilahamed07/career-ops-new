#!/usr/bin/env python3
"""
ai_runner.py — run AI prompts across installed CLI agents with automatic rate-limit failover.

Agents are defined in config/agents.json (+ config/agents.local.json), see docs/AI-AGENTS.md.
Order is the order in that file, or AI_AGENTS if set.
If an agent is missing, not logged in, hits a rate/quota limit, or fails, the runner
automatically switches to the next available agent and retries the task.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILES = ("config/agents.json", "config/agents.local.json")  # the local file adds to / overrides the first


def load_agents(root=ROOT):
    """{id: definition} in failover order. Read on every call, so edits apply without a restart."""
    out = {}
    for rel in CONFIG_FILES:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for item in json.load(f).get("agents", []):
                    out[item["id"]] = {**out.get(item["id"], {}), **item}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise ValueError("%s is not a valid agents file: %s" % (rel, e))
    return out


RATE_LIMIT_RE = re.compile(
    r"hit your .*limit|rate.?limit|usage limit|quota exceeded|insufficient_quota|"
    r"too many requests|\b429\b|resets \d|credit balance is too low|"
    r"try again later|overloaded_error|capacity.*exhausted",
    re.I,
)

COOLDOWN_SECS = 1800  # 30 minutes


def _path(env):
    home = os.path.expanduser("~")
    extra = f"{home}/.local/bin:/usr/local/bin:/usr/bin:/bin"
    cur = (env or os.environ).get("PATH", "")
    return extra + (":" + cur if cur else "")


def find_bin(agent, env=None):
    return shutil.which(agent, path=_path(env))


def agent_order(env=None):
    known = list(load_agents())
    raw = (env or os.environ).get("AI_AGENTS", "").strip()
    out = []
    for item in raw.split(","):
        name = item.strip().lower()
        if name in known and name not in out:
            out.append(name)
    return out or known


def is_rate_limited(text):
    return bool(RATE_LIMIT_RE.search(text or ""))


def _cooldown_file(kit_dir):
    return os.path.join(kit_dir, "data", ".agent-cooldown.json")


def _load_cooldowns(kit_dir, now=None):
    now = now if now is not None else time.time()
    try:
        with open(_cooldown_file(kit_dir), encoding="utf-8") as f:
            d = json.load(f)
        return {k: float(v) for k, v in d.items() if isinstance(v, (int, float)) and float(v) > now}
    except (OSError, ValueError, TypeError):
        return {}


def _set_cooldown(kit_dir, agent, clear=False):
    p = _cooldown_file(kit_dir)
    d = _load_cooldowns(kit_dir)
    if clear:
        d.pop(agent, None)
    else:
        d[agent] = time.time() + COOLDOWN_SECS
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError:
        pass


def check_agent_ready(agent, env=None, kit_dir=None):
    """Return (ready: bool, detail: str) for one agent CLI, using its "ready" rules from the config."""
    env = env or os.environ
    spec = load_agents().get(agent)
    if spec is None:
        return False, "unknown agent"
    b = find_bin(spec.get("bin") or agent, env)
    if not b:
        return False, "not installed"
    rule = spec.get("ready")
    if not rule:
        return True, b
    home = env.get("HOME") or os.path.expanduser("~")
    if any(env.get(k) for k in rule.get("env_any", [])):
        return True, b
    if any(os.path.exists(f.replace("~", home, 1)) for f in rule.get("files_any", [])):
        return True, b
    if rule.get("command"):
        try:
            p = subprocess.run([b, *rule["command"]], env=env, cwd=kit_dir, capture_output=True, text=True, timeout=20)
            out = (p.stdout or "") + (p.stderr or "")
            if rule.get("expect"):
                if re.search(rule["expect"], out):
                    return True, b
            elif p.returncode == 0 and not (rule.get("reject") and re.search(rule["reject"], out)):
                return True, b
        except (OSError, subprocess.SubprocessError):
            pass
    return False, rule.get("hint") or "not ready"


def list_models(agent, binary, env=None):
    """[(id, label)] this agent offers: asked from the CLI (models_command), else the config's "models"."""
    spec = load_agents().get(agent) or {}
    if spec.get("models_command"):
        try:
            p = subprocess.run([binary, *spec["models_command"]], env=env, capture_output=True, text=True,
                               timeout=30, stdin=subprocess.DEVNULL)
            if p.returncode == 0:
                rows = [line.split("\t") for line in p.stdout.splitlines() if "\t" in line]
                return [(r[0].strip(), r[1].strip() or r[0].strip()) for r in rows if r[0].strip()]
        except (OSError, subprocess.SubprocessError):
            pass
        return []
    return [(m, m) for m in spec.get("models", [])]


def default_model(agent, task, env=None):
    """Model used when nobody picked one: env setting, else config default, else '' (the CLI's own default)."""
    env = env or os.environ
    spec = load_agents().get(agent) or {}
    names = spec.get("model_env", {})
    for key in names.get(task, names.get("*", [])):
        if env.get(key, "").strip():
            return env[key].strip()
    defaults = spec.get("default_model", {})
    return defaults.get(task, defaults.get("*", ""))


def ready_agents(env=None, kit_dir=None, checker=None):
    """Return list of (agent, binary) ready to run in priority order."""
    env = env or os.environ
    fn = checker or (lambda a: check_agent_ready(a, env=env, kit_dir=kit_dir))
    out = []
    for a in agent_order(env):
        ok, detail = fn(a)
        if ok:
            out.append((a, detail))
    return out


def build_command(agent, binary, prompt, task="careful", env=None, max_turns=60,
                  allowed_tools=None, disallowed_tools=None, stream_json=False, timeout_secs=1800, model=None):
    env = env or os.environ
    spec = load_agents().get(agent)
    if spec is None:
        raise ValueError(f"Unsupported agent: {agent}")
    model = model or default_model(agent, task, env)
    values = {"{prompt}": prompt, "{model}": model, "{max_turns}": str(int(max_turns)),
              "{timeout}": str(max(60, int(timeout_secs)))}

    def fill(token):  # one pass only, so text inside the prompt is never replaced
        return re.sub(r"\{(?:prompt|model|max_turns|timeout)\}", lambda m: values[m.group(0)], token)

    cmd = [binary]
    for token in spec.get("args", ["{prompt}"]):
        if token == "{model_args}":
            cmd += [fill(x) for x in spec.get("model_args", [])] if model else []
        else:
            cmd.append(fill(token))
    cmd += spec.get("task_args", {}).get(task, [])
    if stream_json:
        cmd += spec.get("stream_args", [])
    if allowed_tools and spec.get("allow_flag"):
        cmd += [spec["allow_flag"], *allowed_tools]
    if disallowed_tools and spec.get("deny_flag"):
        cmd += [spec["deny_flag"], *disallowed_tools]
    extra = env.get(spec.get("flags_env", ""), "").strip()
    if extra:
        cmd += shlex.split(extra)
    return cmd


def _run_subprocess(cmd, kit_dir, env, timeout_secs, on_line=None):
    p = subprocess.Popen(
        cmd,
        cwd=kit_dir,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    timed_out = []

    def kill():
        timed_out.append(1)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass

    timer = threading.Timer(timeout_secs, kill)
    timer.start()
    lines = []
    try:
        for raw in p.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            if on_line:
                on_line(line)
        p.wait()
    finally:
        timer.cancel()
        try:
            p.stdout.close()
        except OSError:
            pass
    rc = 124 if timed_out else (p.returncode if p.returncode is not None else 1)
    return rc, lines


def run_with_failover(prompt, kit_dir, task="careful", env=None, max_turns=60,
                      allowed_tools=None, disallowed_tools=None, stream_json=False,
                      timeout_secs=1800, on_line=None, agents=None, exec_fn=None, only=None, model=None):
    """Try each ready agent in order; switch automatically on rate limit, quota, or failure.

    Returns (returncode, agent_used, lines).
    """
    env = dict(env or os.environ)
    env["PATH"] = _path(env)
    if agents is not None:
        pool = agents
    elif only:  # the person picked one agent: use it or fail, never switch to another behind their back
        ok, detail = check_agent_ready(only, env=env, kit_dir=kit_dir)
        pool = [(only, detail)] if ok else []
    else:
        pool = ready_agents(env=env, kit_dir=kit_dir)
    if not pool:
        msg = "[ai_runner] No AI agent is ready (checked: " + (only or ", ".join(agent_order(env))) + ")."
        if on_line:
            on_line(msg)
        return 127, None, [msg]

    cooldowns = _load_cooldowns(kit_dir)
    fresh = [(a, b) for a, b in pool if a not in cooldowns]
    cooled = [(a, b) for a, b in pool if a in cooldowns]
    ordered = fresh + cooled   # skip rate-limited agents first, fall back to them only if nothing else works

    runner = exec_fn or _run_subprocess
    last_rc, last_agent, last_lines = 1, None, []

    for idx, (agent, binary) in enumerate(ordered):
        if on_line and idx == 0:
            on_line(f"[ai_runner] Using {agent} ({task})")
        cmd = build_command(
            agent, binary, prompt, task=task, env=env, max_turns=max_turns,
            allowed_tools=allowed_tools, disallowed_tools=disallowed_tools,
            stream_json=stream_json, timeout_secs=timeout_secs, model=model if only else None,
        )
        rc, lines = runner(cmd, kit_dir, env, timeout_secs, on_line)
        joined = "\n".join(lines[-30:])
        limited = is_rate_limited(joined)
        if rc == 0 and not limited:
            _set_cooldown(kit_dir, agent, clear=True)
            return 0, agent, lines

        last_rc, last_agent, last_lines = (rc if rc != 0 else 2), agent, lines
        if limited:
            _set_cooldown(kit_dir, agent, clear=False)
            reason = "rate/usage limit"
        elif rc == 124:
            reason = f"timed out after {timeout_secs}s"
        else:
            reason = f"failed (code {rc})"
        if idx + 1 < len(ordered):
            nxt = ordered[idx + 1][0]
            note = f"[ai_runner] {agent} {reason} — switching automatically to {nxt}"
            if on_line:
                on_line(note)
        else:
            note = f"[ai_runner] {agent} {reason} — no fallback agents left"
            if on_line:
                on_line(note)

    return last_rc, last_agent, last_lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ready = sub.add_parser("ready", help="print ready agents; exit 0 if at least one is ready")
    p_ready.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="run a prompt with automatic agent failover")
    p_run.add_argument("--task", default="careful", choices=["profile", "quick", "careful", "cv"])
    p_run.add_argument("--prompt")
    p_run.add_argument("--prompt-file")
    p_run.add_argument("--max-turns", type=int, default=60)
    p_run.add_argument("--timeout", type=int, default=1800)
    p_run.add_argument("--allowed-tools", nargs="*")
    p_run.add_argument("--disallowed-tools", nargs="*")
    p_run.add_argument("--stream-json", action="store_true")
    p_run.add_argument("--sub", action="append", default=[], help="KEY=VALUE replacement for prompt template")

    a = ap.parse_args(argv)
    kit_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if a.cmd == "ready":
        env = dict(os.environ)
        env["PATH"] = _path(env)
        avail = []
        missing = []
        for name in agent_order(env):
            ok, detail = check_agent_ready(name, env=env, kit_dir=kit_dir)
            if ok:
                avail.append({"agent": name, "bin": detail})
            else:
                missing.append({"agent": name, "reason": detail})
        if a.json:
            print(json.dumps({"ready": avail, "unavailable": missing}))
        elif avail:
            print("Ready AI agents: " + ", ".join(x["agent"] for x in avail))
        else:
            print("No AI agent ready: " + "; ".join(f"{x['agent']} ({x['reason']})" for x in missing))
        return 0 if avail else 3

    prompt = a.prompt or ""
    if a.prompt_file:
        with open(a.prompt_file, encoding="utf-8") as f:
            prompt = f.read()
    for pair in a.sub:
        if "=" in pair:
            k, v = pair.split("=", 1)
            prompt = prompt.replace("{{" + k + "}}", v)
    if not prompt.strip():
        print("ai_runner: empty prompt", file=sys.stderr)
        return 2

    rc, _used, _lines = run_with_failover(
        prompt,
        kit_dir=kit_dir,
        task=a.task,
        max_turns=a.max_turns,
        allowed_tools=a.allowed_tools,
        disallowed_tools=a.disallowed_tools,
        stream_json=a.stream_json,
        timeout_secs=a.timeout,
        on_line=lambda line: print(line, flush=True),
    )
    return rc


if __name__ == "__main__":
    sys.exit(main())
