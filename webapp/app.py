"""Job Finder login web app. Binds 127.0.0.1:8090 behind nginx (HTTPS)."""
import html
import json
import os
import secrets
import sys
import threading
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, Request, abort, current_app, jsonify, make_response, redirect, request, send_file, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import safe_join

from webapp import google_auth as GA
from webapp import templates_html as T
from webapp import templates_people as TP
from webapp import track as TR
from webapp import users as U
from webapp.cvjobs import CVBusy, CVJobs, cv_download_name, inside_output, saved_cv
from webapp import agents as AG
from webapp.server_actions import BUSY_MSG, PERSON_ACTIONS, Busy, ServerTasks
from webapp.cvjobs import FN  # noqa: E402  (scripts/filenames.py)
from webapp import people_admin as PA  # noqa: E402
from webapp import resume_extract as RX  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_FAILS = 5
WINDOW = 600


def _secret_key():
    env = os.environ.get("JOBFINDER_SECRET")
    if env:
        return env
    os.makedirs(U.CONFIG_DIR, mode=0o700, exist_ok=True)
    os.chmod(U.CONFIG_DIR, 0o700)
    p = os.path.join(U.CONFIG_DIR, "secret.key")
    if not os.path.exists(p) or os.path.getsize(p) < 32:
        tmp = p + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(secrets.token_bytes(32))
        os.replace(tmp, p)
    os.chmod(p, 0o600)
    with open(p, "rb") as f:
        return f.read()


def _html(body, status=200):
    r = make_response(body, status)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"
    return r


UPLOAD_ENDPOINTS = ("people_create", "people_resume")
UPLOAD_SLACK = 64 * 1024  # room for the other form fields around the resume file


class AppRequest(Request):
    """64 KB everywhere, except the two resume-upload routes (limit comes from config/admin.json)."""

    @property
    def max_content_length(self):
        if self.endpoint in UPLOAD_ENDPOINTS:
            try:
                return int(PA.load_settings()["upload_max_bytes"]) + UPLOAD_SLACK
            except Exception:
                return 5 * 1024 * 1024 + UPLOAD_SLACK
        return current_app.config["MAX_CONTENT_LENGTH"]


def create_app(users_path=None, cvjobs=None, server_tasks=None, exit_fn=None, rebuilder=None,
               google_http=None, google_imap_verify=None, people_jobs=None):
    app = Flask(__name__)
    app.request_class = AppRequest
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    app.config.update(
        SECRET_KEY=_secret_key(),
        SESSION_COOKIE_NAME="jf_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=14 * 24 * 3600,
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    app.config["USERS_PATH"] = users_path
    jobs = cvjobs or CVJobs()
    people_jobs = people_jobs or PA.PeopleJobs(users_path=users_path)
    app.config["PEOPLE_JOBS"] = people_jobs
    tasks = server_tasks or ServerTasks()
    app.config["SERVER_TASKS"] = tasks
    app.config["REBUILDER"] = rebuilder = rebuilder or TR.SiteRebuilder()
    fails = {}  # (ip, name) -> [timestamps]

    def current():
        name = session.get("user")
        if not name:
            return None
        u = U.load_users(app.config["USERS_PATH"])["users"].get(name)
        if not u:
            session.clear()
            return None
        return {"name": name, "role": u.get("role", "user"), "kit_dir": u.get("kit_dir"),
                "site_dir": u.get("site_dir")}

    @app.before_request
    def guard():
        app.config["SESSION_COOKIE_SECURE"] = not app.testing
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            src = request.headers.get("Origin") or request.headers.get("Referer")
            host = urlparse(src).netloc if src else None
            # Form POSTs send "Origin: null" under Referrer-Policy no-referrer; then trust the
            # browser-set Sec-Fetch-Site header, which other sites cannot forge.
            same_site = request.headers.get("Sec-Fetch-Site") == "same-origin"
            if (not host or host != request.host) and not same_site:
                abort(403)

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "no-referrer")
        return r

    def need_user():
        u = current()
        if not u:
            abort(redirect("/login"))
        return u

    def login_page(error="", status=200):
        err = f'<p class="err">{html.escape(error)}</p>' if error else ""
        return _html(T.LOGIN_PAGE.replace("{error}", err), status)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return redirect("/") if current() else login_page()
        name = (request.form.get("name") or "").strip().lower()
        pw = request.form.get("password") or ""
        key = (request.remote_addr or "?", name)
        now = time.time()
        recent = [t for t in fails.get(key, []) if now - t < WINDOW]
        if recent:
            fails[key] = recent
        else:
            fails.pop(key, None)
        if len(recent) >= MAX_FAILS:
            return login_page("Too many tries. Wait 10 minutes.", 429)
        user = U.check_login(name, pw, app.config["USERS_PATH"])
        if not user:
            fails[key] = recent + [now]
            return login_page("Wrong name or password.", 401)
        fails.pop(key, None)
        session.clear()
        session["user"] = name
        session.permanent = True
        return redirect("/")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect("/login")

    def serve_site(site_dir, path, admin_link=False, google_link=False):
        if not site_dir or not os.path.isdir(site_dir):
            abort(404)
        if any(part.startswith(".") for part in path.split("/") if part):
            abort(404)
        if path == "" or path.endswith("/"):
            path += "index.html"
        full = safe_join(site_dir, path)
        if full is None:
            abort(404)
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        real = os.path.realpath(full)
        root = os.path.realpath(site_dir)
        if os.path.commonpath([root, real]) != root or not os.path.isfile(real):
            abort(404)
        if (admin_link or google_link) and real.lower().endswith((".html", ".htm")):
            try:
                with open(real, encoding="utf-8") as f:
                    body = f.read()
            except (OSError, UnicodeDecodeError):
                body = None
            if body is not None:
                links = ('<a href="/google">Gmail</a> ' if google_link else "") + (
                    '<a href="/people">People</a> <a href="/server">Server</a> ' if admin_link else "")
                r = make_response(body.replace('<a href="/logout">', links + '<a href="/logout">', 1))
                r.headers["Content-Type"] = "text/html; charset=utf-8"
                r.headers["Cache-Control"] = "private, no-cache"
                return r
        r = send_file(real)
        r.headers["Cache-Control"] = "private, no-cache"
        return r

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def site(path):
        u = need_user()
        return serve_site(u["site_dir"], path, u["role"] == "admin", bool(u.get("kit_dir")))

    @app.route("/as/<name>/", defaults={"path": ""})
    @app.route("/as/<name>/<path:path>")
    def as_user(name, path):
        u = need_user()
        if u["role"] != "admin":
            abort(403)
        other = U.load_users(app.config["USERS_PATH"])["users"].get(name)
        if not other:
            abort(404)
        return serve_site(other.get("site_dir"), path, True, False)

    def need_admin():
        u = need_user()
        if u["role"] != "admin":
            abort(403)
        return u

    # ---- People (admin only): add a user, update a resume by upload or by chat ----
    def api_admin():
        """(user, None) for an admin, else (None, JSON error response): 401 logged out, 403 not admin."""
        u = current()
        if not u:
            return None, (jsonify(error="Please log in again."), 401)
        if u["role"] != "admin":
            return None, (jsonify(error="Only an admin can do this."), 403)
        return u, None

    def people_error(e):
        if isinstance(e, (PA.PeopleBusy, PA.NameTaken)):
            return jsonify(error=str(e)), 409
        body = {"error": str(e)}
        if getattr(e, "field", None):
            body["field"] = e.field
        return jsonify(body), 400

    def people_settings():
        try:
            return PA.load_settings()
        except Exception:
            return {"upload_max_bytes": 5 * 1024 * 1024, "allowed_types": ["pdf", "docx", "txt", "md"],
                    "password_min_length": 8}

    def known_person(name):
        """The users.json row for a person, or None."""
        return U.load_users(app.config["USERS_PATH"])["users"].get(name)

    def agent_choice(u, data):
        """(agent, model, error_response) after checking the pick against this server's real choices."""
        agent, model = data.get("agent") or "", data.get("model") or ""
        if (agent or model):
            try:
                ok = u.get("kit_dir") and AG.valid(people_jobs.choices(u["kit_dir"]), agent, model)
            except ValueError:
                ok = False
            if not ok:
                return None, None, (jsonify(error="That AI choice is not available on this server.", field="agent"), 400)
        return agent, model, None

    def read_resume(st):
        """Take the uploaded resume file out of the request and read its text. Raises PeopleError/ResumeFileError."""
        f = request.files.get("resume")
        if not f or not f.filename:
            raise _field_error("Please choose a resume file.", "resume")
        raw = f.read(int(st["upload_max_bytes"]) + 1)
        if len(raw) > int(st["upload_max_bytes"]):
            raise _field_error("That file is too big. The limit is %d MB." % max(1, int(st["upload_max_bytes"]) // 1048576),
                               "resume")
        res = dict(RX.extract(raw, f.filename, st))
        res["original"] = raw
        res["ext"] = res.get("kind") or os.path.splitext(f.filename)[1].lstrip(".").lower()
        return res

    def _field_error(msg, field):
        e = PA.PeopleError(msg)
        e.field = field
        return e

    @app.route("/people")
    def people():
        u = need_admin()
        st = people_settings()
        try:
            rows = PA.list_people(users_path=app.config["USERS_PATH"])
        except Exception:
            rows = [{"name": n, "role": r.get("role", "user")}
                    for n, r in sorted(U.load_users(app.config["USERS_PATH"])["users"].items())]
        items = "".join(TP.person_card(p) for p in rows)
        return _html(TP.hub_html(u["name"], items, st["upload_max_bytes"], st["allowed_types"],
                                 st.get("password_min_length", 8), PA.list_countries()))

    @app.route("/people/<name>")
    def person_page(name):
        u = need_admin()
        if not known_person(name):
            abort(404)
        st = people_settings()
        href = "/" if name == u["name"] else "/as/%s/" % name
        return _html(TP.person_html(name, href, st["upload_max_bytes"], st["allowed_types"]))

    @app.route("/api/people")
    def people_list():
        u, err = api_admin()
        if err:
            return err
        st = people_settings()
        try:
            rows = PA.list_people(users_path=app.config["USERS_PATH"])
        except Exception:
            return jsonify(error="Could not read the people list."), 500
        return jsonify(people=rows, busy=people_jobs.any_running(), countries=PA.list_countries(),
                       settings={"max_bytes": st["upload_max_bytes"], "types": st["allowed_types"],
                                 "pw_min": st.get("password_min_length", 8)})

    @app.route("/api/people", methods=["POST"])
    def people_create():
        u, err = api_admin()
        if err:
            return err
        if tasks.any_running():
            return jsonify(error=BUSY_MSG), 409
        form = request.form
        try:
            name = PA.validate_name((form.get("name") or "").strip().lower())
            role = form.get("role") or "user"
            if role not in ("user", "admin"):
                raise _field_error("The account type must be user or admin.", "role")
            password = form.get("password") or ""
            st = people_settings()
            if len(password) < int(st.get("password_min_length", 8)):
                raise _field_error("The password must be at least %d characters." % st.get("password_min_length", 8),
                                   "password")
            agent, model, bad = agent_choice(u, form)
            if bad:
                return bad
            resume = read_resume(st)
            jid = people_jobs.start_create(u["name"], name, password, role, resume, agent=agent, model=model,
                                           copy_env=(form.get("copy_env", "1") != "0"),
                                           country=(form.get("country") or "").strip().lower(),
                                           needs_sponsorship=(form.get("needs_sponsorship", "1") != "0"))
        except RX.ResumeFileError as e:
            return jsonify(error=str(e), field="resume"), 400
        except PA.PeopleError as e:
            return people_error(e)
        return jsonify(id=jid), 202

    @app.route("/api/people/<name>/resume", methods=["POST"])
    def people_resume(name):
        u, err = api_admin()
        if err:
            return err
        if not known_person(name):
            return jsonify(error="No such person."), 404
        if tasks.any_running():
            return jsonify(error=BUSY_MSG), 409
        try:
            agent, model, bad = agent_choice(u, request.form)
            if bad:
                return bad
            resume = read_resume(people_settings())
            jid = people_jobs.start_refresh(u["name"], name, resume, agent=agent, model=model)
        except RX.ResumeFileError as e:
            return jsonify(error=str(e), field="resume"), 400
        except PA.PeopleError as e:
            return people_error(e)
        return jsonify(id=jid), 202

    @app.route("/api/people/<name>/chat", methods=["POST"])
    def people_chat(name):
        u, err = api_admin()
        if err:
            return err
        if not known_person(name):
            return jsonify(error="No such person."), 404
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        msg = data.get("message")
        if not isinstance(msg, str) or not msg.strip():
            return jsonify(error="Please type what you want changed.", field="message"), 400
        if tasks.any_running():
            return jsonify(error=BUSY_MSG), 409
        try:
            agent, model, bad = agent_choice(u, data)
            if bad:
                return bad
            jid = people_jobs.start_chat(u["name"], name, msg.strip(), agent=agent, model=model)
        except PA.PeopleError as e:
            return people_error(e)
        return jsonify(id=jid), 202

    def own_people_job(u, job_id, since=0):
        s = people_jobs.status(job_id, since)
        if not s or s.get("admin") != u["name"]:
            return None
        return s

    @app.route("/api/people/job/<job_id>")
    def people_job(job_id):
        u, err = api_admin()
        if err:
            return err
        try:
            since = max(0, int(request.args.get("since", "0")))
        except ValueError:
            since = 0
        s = own_people_job(u, job_id, since)
        if s is None:
            return jsonify(error="No such job."), 404
        return jsonify(s)

    @app.route("/api/people/job/<job_id>/accept", methods=["POST"])
    def people_accept(job_id):
        u, err = api_admin()
        if err:
            return err
        if own_people_job(u, job_id) is None:
            return jsonify(error="No such job."), 404
        try:
            r = people_jobs.accept(u["name"], job_id)
        except PA.PeopleError as e:
            return jsonify(error=str(e)), 409
        return jsonify(ok=True, backup=(r or {}).get("backup"))

    @app.route("/api/people/job/<job_id>/discard", methods=["POST"])
    def people_discard(job_id):
        u, err = api_admin()
        if err:
            return err
        if own_people_job(u, job_id) is None:
            return jsonify(error="No such job."), 404
        try:
            people_jobs.discard(u["name"], job_id)
        except PA.PeopleError as e:
            return jsonify(error=str(e)), 409
        return jsonify(ok=True)

    def person_kit(name):
        row = known_person(name)
        if not row:
            return None
        return PA.safe_kit(row.get("kit_dir") or "")

    @app.route("/api/people/<name>/history")
    def people_history(name):
        u, err = api_admin()
        if err:
            return err
        if not known_person(name):
            return jsonify(error="No such person."), 404
        try:
            kit = person_kit(name)
            st = people_settings()
            PA.prune_resume_history(kit, days=int(st.get("resume_retention_days", 7)),
                                    keep=int(st.get("backups_keep", 10)))
            backups = PA.list_backups(kit)
            run_info = PA.person_run_info(kit)
        except PA.PeopleError:
            backups = []
            run_info = {"country": "", "last_at": "", "last_ok": None, "steps": 0}
        return jsonify(chat=people_jobs.history(name), backups=backups, run=run_info)

    @app.route("/api/people/<name>/run/<action_id>", methods=["POST"])
    def people_run(name, action_id):
        _, err = api_admin()
        if err:
            return err
        row = known_person(name)
        if not row:
            return jsonify(error="No such person."), 404
        if action_id not in PERSON_ACTIONS:
            return jsonify(error="Unknown action."), 404
        try:
            kit = person_kit(name)
        except PA.PeopleError as e:
            return people_error(e)
        if not kit or not os.path.isdir(kit):
            return jsonify(error="That person has no kit folder."), 400
        if action_id != "log" and people_jobs.any_running():
            return jsonify(error=BUSY_MSG), 409
        site_dir = row.get("site_dir") or os.path.join(kit, "site")
        extra_env = {"SITE_DIR": site_dir} if site_dir else None
        try:
            tid = tasks.start(action_id, kit, site_dir, actions=PERSON_ACTIONS, extra_env=extra_env, person=name)
        except Busy:
            return jsonify(error=BUSY_MSG), 409
        except (KeyError, ValueError):
            return jsonify(error="That action is not available."), 400
        return jsonify(id=tid)

    @app.route("/api/people/task/<tid>")
    def people_task(tid):
        _, err = api_admin()
        if err:
            return err
        try:
            since = max(0, int(request.args.get("since", "0")))
        except ValueError:
            since = 0
        s = tasks.status(tid, since)
        if not s:
            return jsonify(error="No such task."), 404
        return jsonify(s)

    @app.route("/api/people/<name>/restore", methods=["POST"])
    def people_restore(name):
        u, err = api_admin()
        if err:
            return err
        if not known_person(name):
            return jsonify(error="No such person."), 404
        data = request.get_json(silent=True)
        bid = data.get("backup") if isinstance(data, dict) else None
        if not isinstance(bid, str) or not bid:
            return jsonify(error="Choose a version to restore."), 400
        if people_jobs.any_running() or tasks.any_running():
            return jsonify(error="Another people job is running. Please wait for it to finish."), 409
        try:
            made = PA.restore_backup(person_kit(name), bid)
        except PA.PeopleError as e:
            return people_error(e)
        except ValueError:
            return jsonify(error="That version is not valid."), 400
        return jsonify(ok=True, backup_made=made)

    @app.errorhandler(413)
    def too_big(_e):
        if request.endpoint in UPLOAD_ENDPOINTS:
            mb = max(1, int(people_settings()["upload_max_bytes"]) // 1048576)
            return jsonify(error="That file is too big. The limit is %d MB." % mb, field="resume"), 413
        return jsonify(error="That request is too big."), 413

    @app.route("/server")
    def server_page():
        need_admin()
        btns = "".join(
            '<button class="act" data-id="%s" data-confirm="%s"><strong>%s</strong><span>%s</span></button>'
            % (html.escape(i), "1" if a.get("confirm") else "", html.escape(a["label"]),
               html.escape(a["help"])) for i, a in tasks.actions.items())
        return _html(T.SERVER_PAGE.replace("{buttons}", btns))

    @app.route("/api/server/<action_id>", methods=["POST"])
    def server_start(action_id):
        u = need_admin()
        if action_id not in tasks.actions:
            return jsonify(error="Unknown action."), 404
        if action_id == "restart":
            if jobs.any_running() or tasks.any_running() or people_jobs.any_running():
                return jsonify(error=BUSY_MSG), 409
            fn = exit_fn or (lambda: os._exit(3))
            t = threading.Timer(1.5, fn)
            t.daemon = True
            t.start()
            return jsonify(restart=True, message="Restarting the website. It will be back in a few seconds.")
        try:
            return jsonify(id=tasks.start(action_id, u["kit_dir"], u["site_dir"]))
        except Busy:
            return jsonify(error=BUSY_MSG), 409
        except (KeyError, ValueError):
            return jsonify(error="That action is not available."), 400

    @app.route("/api/server/task/<tid>")
    def server_task(tid):
        need_admin()
        try:
            since = max(0, int(request.args.get("since", "0")))
        except ValueError:
            since = 0
        s = tasks.status(tid, since)
        if not s:
            abort(404)
        return jsonify(s)

    @app.route("/cv")
    def cv_page():
        need_user()
        url = request.args.get("url", "")
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc or len(url) > 2000:
            abort(400)
        fresh = "1" if request.args.get("fresh") == "1" else "0"
        return _html(T.CV_PAGE.replace("{url}", html.escape(url, quote=True)).replace("{fresh}", fresh))

    @app.route("/api/agents")
    def agent_list():
        u = need_user()
        if not u.get("kit_dir"):
            return jsonify(error="Your account has no kit folder."), 400
        url = request.args.get("url", "")
        try:
            items = jobs.choices(u["kit_dir"])
        except ValueError as e:  # a broken agents file: say which, it holds no secrets
            return jsonify(error=str(e)), 500
        return jsonify(agents=items, saved=bool(url and saved_cv(u["kit_dir"], url)))

    @app.route("/api/cv", methods=["POST"])
    def cv_start():
        u = need_user()
        data = request.get_json(silent=True) or {}
        url = data.get("url") if isinstance(data, dict) else None
        p = urlparse(url) if isinstance(url, str) else None
        if not p or p.scheme not in ("http", "https") or not p.netloc or len(url) > 2000:
            return jsonify(error="That job link is not valid."), 400
        if not u.get("kit_dir"):
            return jsonify(error="Your account has no kit folder."), 400
        agent, model = data.get("agent", ""), data.get("model", "")
        if (agent or model) and not AG.valid(jobs.choices(u["kit_dir"]), agent, model):
            return jsonify(error="That AI choice is not available on this server."), 400
        try:
            return jsonify(id=jobs.start(u["name"], u["kit_dir"], url, fresh=bool(data.get("fresh")),
                                         agent=agent or "", model=model or ""))
        except CVBusy:
            return jsonify(error="Another CV is still being made. Please wait for it to finish, then try again."), 409

    @app.route("/api/track", methods=["POST"])
    def track_job():
        u = current()   # same login + Origin checks as the other APIs; JSON 401 instead of a redirect
        if not u:
            return jsonify(error="Please log in again."), 401
        body = request.get_json(silent=True)
        if TR.from_admin_view(body, request.headers.get("Referer", "")):
            return jsonify(error="You are viewing another user's site; buttons are read-only here."), 403
        try:
            url, status, job = TR.validate(body)
            row = TR.apply_track(u["kit_dir"], u["site_dir"], url, status, job)
        except TR.BadInput as e:
            return jsonify(error=str(e)), 400
        except OSError:
            return jsonify(error="Could not save to your tracker."), 500
        if u.get("site_dir") and u.get("kit_dir"):
            rebuilder.request(u["kit_dir"], u["site_dir"])
        return jsonify(ok=True, status=row["status"], previous=row.get("previous"), created=bool(row.get("created")))

    def own_job(job_id):
        u = need_user()
        s = jobs.status(job_id)
        if not s or s["user"] != u["name"]:
            abort(404)
        return u, s

    @app.route("/api/cv/<job_id>")
    def cv_status(job_id):
        _, s = own_job(job_id)
        try:
            since = max(0, int(request.args.get("since", "0")))
        except ValueError:
            since = 0
        total = s["log_base"] + len(s["log"])
        lines = s["log"][max(0, since - s["log_base"]):]
        return jsonify(state=s["state"], message=s["message"], kind=s["kind"], log=lines, log_total=total,
                       saved=s.get("saved", False))

    def cv_file(job_id, attach):
        u, s = own_job(job_id)
        if s["state"] != "done":
            abort(404)
        is_html = s["kind"] == "html"
        pdf = inside_output(u["kit_dir"], s["pdf"], ".html" if is_html else ".pdf")
        if not pdf:
            abort(404)
        name = cv_download_name(u["kit_dir"], s.get("url"), "html" if is_html else "pdf")
        r = send_file(pdf, mimetype="text/html" if is_html else "application/pdf")
        r.headers["Content-Disposition"] = FN.content_disposition(name, attach)
        if is_html:
            r.headers["Content-Security-Policy"] = "sandbox"   # generated page: no scripts, no same-origin access
        return r

    @app.route("/cv/<job_id>/view")
    def cv_view(job_id):
        return cv_file(job_id, False)

    @app.route("/cv/<job_id>/download")
    def cv_download(job_id):
        return cv_file(job_id, True)

    def _google_user():
        u = current()
        if not u:
            return None, (jsonify(error="Please log in again."), 401)
        if not u.get("kit_dir"):
            return None, (jsonify(error="Your account has no kit folder."), 400)
        return u, None

    @app.route("/google")
    def google_page():
        u = need_user()
        if not u.get("kit_dir"):
            abort(400)
        st = GA.status(u["kit_dir"])
        return _html(T.GOOGLE_PAGE.replace("{status_json}", html.escape(json.dumps(st), quote=True)))

    @app.route("/api/google/status")
    def google_status():
        u, err = _google_user()
        if err:
            return err
        return jsonify(GA.status(u["kit_dir"]))

    @app.route("/api/google/app-password", methods=["POST"])
    def google_app_password():
        u, err = _google_user()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify(error="Bad request."), 400
        try:
            return jsonify(GA.save_app_password(
                u["kit_dir"],
                data.get("email"),
                data.get("app_password"),
                verify_fn=google_imap_verify,
            ))
        except GA.BadGoogleInput as e:
            return jsonify(error=str(e)), 400
        except OSError:
            return jsonify(error="Could not save the Gmail App Password."), 500

    @app.route("/api/google/client", methods=["POST"])
    def google_save_client():
        u, err = _google_user()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            return jsonify(GA.save_client_json(u["kit_dir"], data.get("json") if isinstance(data, dict) else ""))
        except GA.BadGoogleInput as e:
            return jsonify(error=str(e)), 400
        except OSError:
            return jsonify(error="Could not save the OAuth client file."), 500

    @app.route("/api/google/start", methods=["POST"])
    def google_start():
        u, err = _google_user()
        if err:
            return err
        try:
            auth_url, state = GA.start_auth(u["kit_dir"])
        except GA.BadGoogleInput as e:
            return jsonify(error=str(e)), 400
        session["google_oauth"] = state
        return jsonify(auth_url=auth_url)

    @app.route("/api/google/finish", methods=["POST"])
    def google_finish():
        u, err = _google_user()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        oauth_state = session.get("google_oauth")
        try:
            st = GA.finish_auth(
                u["kit_dir"],
                data.get("url") if isinstance(data, dict) else "",
                oauth_state,
                http_fn=google_http,
            )
        except GA.BadGoogleInput as e:
            return jsonify(error=str(e)), 400
        except OSError:
            return jsonify(error="Could not save the Google token."), 500
        session.pop("google_oauth", None)
        return jsonify(st)

    @app.route("/api/google/scan", methods=["POST"])
    def google_scan():
        u, err = _google_user()
        if err:
            return err
        try:
            ok, output, st = GA.scan_now(u["kit_dir"])
        except GA.BadGoogleInput as e:
            return jsonify(error=str(e)), 400
        except Exception:
            return jsonify(error="Gmail scan failed or timed out."), 500
        if ok and u.get("site_dir"):
            rebuilder.request(u["kit_dir"], u["site_dir"])
        if not ok:
            return jsonify(error=output or "Gmail scan failed."), 500
        return jsonify(ok=True, output=output, status=st)

    @app.route("/api/google/disconnect", methods=["POST"])
    def google_disconnect():
        u, err = _google_user()
        if err:
            return err
        session.pop("google_oauth", None)
        return jsonify(GA.disconnect(u["kit_dir"]))

    return app


WEBAPP_DIR = os.path.dirname(os.path.abspath(__file__))


def code_snapshot(folder=WEBAPP_DIR):
    """mtime of every .py file in the web app folder."""
    out = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            try:
                out[name] = os.path.getmtime(os.path.join(folder, name))
            except OSError:
                pass
    return out


def should_restart(old, new, cvjobs, tasks=None, people=None):
    """Restart only when the code changed AND no CV, server task or people job is running right now."""
    return (old != new and not cvjobs.any_running() and not (tasks is not None and tasks.any_running())
            and not (people is not None and people.any_running()))


def watch_code(cvjobs, interval=5, exit_fn=None, tasks=None, people=None):
    """Self-update: exit with code 3 when the code changes; systemd (Restart=on-failure) starts the new code."""
    exit_fn = exit_fn or (lambda: os._exit(3))
    old = code_snapshot()
    while True:
        time.sleep(interval)
        if should_restart(old, code_snapshot(), cvjobs, tasks, people):
            print("Code changed — restarting to load it.", flush=True)
            exit_fn()
            return


if __name__ == "__main__":
    _cv = CVJobs()
    _st = ServerTasks()
    _pj = PA.PeopleJobs()
    threading.Thread(target=watch_code, args=(_cv,), kwargs={"tasks": _st, "people": _pj}, daemon=True).start()
    create_app(cvjobs=_cv, server_tasks=_st, people_jobs=_pj).run("127.0.0.1", 8090)
