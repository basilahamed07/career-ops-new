"""Admin "Server" tab: a fixed set of safe buttons. No free-form shell; argv is never built from user input."""
import collections
import os
import signal
import subprocess
import threading
import time
import uuid

from webapp.cvjobs import _SECRET_KEY_RE, read_env

LOG_CAP = 2000
LINE_MAX = 300
BUSY_MSG = "Busy — a CV or task is running. Try again when it finishes."

ACTIONS = collections.OrderedDict([
    ("daily", {"label": "Run daily search now",
               "help": "Uses Apify and Claude (costs a little) and runs until finished.",
               "argv": ["bash", "scripts/run_all.sh"], "cwd": "kit", "timeout": None, "background": True,
               "confirm": True}),
    ("besttime", {"label": "Find the best time to search",
                  "help": "Reads the jobs already collected (free, no AI, no internet) and shows which days and hours "
                          "jobs are posted. Does not change anything.",
                  "argv": ["python3", "scripts/best_time.py"], "cwd": "kit", "timeout": 120, "background": False,
                  "confirm": True}),
    ("besttime_apply", {"label": "Save the best time as the schedule",
                        "help": "Writes the recommended days and time into the timer files. It starts to apply after "
                                "you run 'sudo bash scripts/install_timers.sh' once on the server.",
                        "argv": ["python3", "scripts/best_time.py", "--apply"], "cwd": "kit", "timeout": 120,
                        "background": False, "confirm": True}),
    ("log", {"label": "Today's log", "help": "Last 200 lines of today's daily-run log.",
             "argv": None, "cwd": "kit", "timeout": 15, "background": False}),
    ("timer", {"label": "Timer status", "help": "When the daily timer last ran and runs next.",
               "argv": ["systemctl", "list-timers", "kit-daily.timer", "--no-pager"],
               "cwd": "kit", "timeout": 15, "background": False}),
    ("disk", {"label": "Disk space", "help": "How full the server disk is.",
              "argv": ["df", "-h", "/"], "cwd": "kit", "timeout": 15, "background": False}),
    ("site", {"label": "Rebuild website", "help": "Rebuilds the job pages from the saved data (no search).",
              "argv": ["python3", "scripts/build_site.py", "--out", "{site_dir}"],
              "cwd": "kit", "timeout": 120, "background": False}),
    ("restart", {"label": "Restart website", "help": "Restarts this web app; the page is back in a few seconds.",
                 "argv": None, "cwd": "kit", "timeout": 15, "background": False, "confirm": True}),
])

PERSON_ACTIONS = collections.OrderedDict([
    ("daily", {"label": "Run daily search now",
               "help": "Collects jobs, scores them, and updates this person's website (runs until finished).",
               "argv": ["bash", "scripts/run_daily.sh"], "cwd": "kit", "timeout": None, "background": True,
               "confirm": True}),
    ("site", {"label": "Rebuild their website",
              "help": "Rebuilds this person's job pages from saved data (no new search).",
              "argv": ["python3", "scripts/build_site.py", "--out", "{site_dir}"], "cwd": "kit",
              "timeout": 120, "background": False}),
    ("log", {"label": "Today's run log",
             "help": "Last 200 lines of today's search log for this person.",
             "argv": None, "cwd": "kit", "timeout": 15, "background": False}),
])


class Busy(Exception):
    pass


def tail_today_log(kit_dir, n=200):
    path = os.path.join(kit_dir, "logs", time.strftime("%Y-%m-%d", time.gmtime()) + ".log")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-n:]
    except OSError:
        return ["No log for today yet."]
    return lines or ["No log for today yet."]


class ServerTasks:
    def __init__(self, actions=None):
        self.actions = actions if actions is not None else ACTIONS
        self._tasks = {}
        self._lock = threading.Lock()

    def any_running(self):
        with self._lock:
            return any(t["state"] == "running" for t in self._tasks.values())

    def start(self, action_id, kit_dir, site_dir, actions=None, extra_env=None, person=None):
        pool = self.actions if actions is None else actions
        act = pool.get(action_id)
        if act is None or act.get("argv") is None and action_id != "log":
            raise KeyError(action_id)
        tid = uuid.uuid4().hex
        task = {"state": "running", "action": action_id, "label": act["label"], "person": person,
                "log": [], "base": 0, "exit_code": None}
        if action_id == "log":  # pure python, instant, never blocks other tasks
            task.update(state="done", exit_code=0, log=[l[:LINE_MAX] for l in tail_today_log(kit_dir)])
            with self._lock:
                self._tasks[tid] = task
            return tid
        argv = [a.replace("{site_dir}", site_dir or "") for a in act["argv"]]
        if "{site_dir}" in " ".join(act["argv"]) and not site_dir:
            raise ValueError("no site folder")
        with self._lock:
            if any(t["state"] == "running" for t in self._tasks.values()):
                raise Busy()
            self._tasks[tid] = task
        timeout = act["timeout"] if "timeout" in act else 60
        threading.Thread(target=self._run, args=(tid, argv, kit_dir, timeout, extra_env),
                         daemon=True).start()
        return tid

    def status(self, tid, since=0):
        with self._lock:
            t = self._tasks.get(tid)
            if not t:
                return None
            total = t["base"] + len(t["log"])
            return {"state": t["state"], "action": t["action"], "label": t["label"], "person": t.get("person"),
                    "log": t["log"][max(0, since - t["base"]):], "log_total": total,
                    "exit_code": t["exit_code"]}

    def _add(self, tid, text, secrets):
        text = text.rstrip("\r\n")[:LINE_MAX]
        for s in secrets:
            text = text.replace(s, "***")
        with self._lock:
            t = self._tasks[tid]
            t["log"].append(text)
            if len(t["log"]) > LOG_CAP:
                del t["log"][0]
                t["base"] += 1

    def _finish(self, tid, code):
        with self._lock:
            self._tasks[tid].update(state="done" if code == 0 else "failed", exit_code=code)

    def _run(self, tid, argv, kit_dir, timeout, extra_env=None):
        env = dict(os.environ)
        env.update(read_env(kit_dir))
        env.setdefault("PYTHONUNBUFFERED", "1")
        if extra_env:
            env.update({k: v for k, v in extra_env.items() if v is not None})
        secrets = sorted({v for k, v in env.items() if len(v) >= 6 and _SECRET_KEY_RE.search(k)},
                         key=len, reverse=True)
        try:
            p = subprocess.Popen(argv, cwd=kit_dir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace",
                                 start_new_session=True)
        except OSError as e:
            self._add(tid, "Could not start: %s" % type(e).__name__, secrets)
            return self._finish(tid, 127)
        timed_out = []

        def kill():
            timed_out.append(1)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass

        timer = threading.Timer(timeout, kill) if timeout and timeout > 0 else None
        if timer:
            timer.start()
        try:
            for raw in p.stdout:
                self._add(tid, raw, secrets)
            p.wait()
        except Exception:
            self._add(tid, "Output reading failed.", secrets)
        finally:
            if timer:
                timer.cancel()
            try:
                p.stdout.close()
            except OSError:
                pass
        if timed_out:
            self._add(tid, "Stopped: took longer than %d seconds." % timeout, secrets)
            return self._finish(tid, 124)
        self._finish(tid, p.returncode if p.returncode is not None else 1)
