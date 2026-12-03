"""User store for the Job Finder login app. CLI: python3 webapp/users.py add|passwd|remove|list <name> ..."""
import argparse
import getpass
import json
import os
import re
import sys
import tempfile

from werkzeug.security import check_password_hash, generate_password_hash

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.expanduser("~/.config/job-finder-web")
USERS_PATH = os.path.join(CONFIG_DIR, "users.json")
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,20}$")


def _path(path):
    return path or os.environ.get("JOBFINDER_USERS") or USERS_PATH


def load_users(path=None):
    p = _path(path)
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"users": {}}
    if not isinstance(data, dict) or not isinstance(data.get("users"), dict):
        return {"users": {}}
    return data


def save_users(data, path=None):
    p = _path(path)
    d = os.path.dirname(os.path.abspath(p))
    os.makedirs(d, mode=0o700, exist_ok=True)
    if os.path.abspath(d) == CONFIG_DIR:
        os.chmod(d, 0o700)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".users-")
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, p)
        os.chmod(p, 0o600)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def add_user(name, password, kit_dir, site_dir, role="user", path=None):
    if not NAME_RE.match(name or ""):
        raise ValueError("Name must be lowercase letters, digits, - or _ (2-21 chars, start with a letter).")
    if role not in ("admin", "user"):
        raise ValueError("Role must be admin or user.")
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    data = load_users(path)
    if name in data["users"]:
        raise ValueError(f"{name} already exists. Use passwd to change the password.")
    data["users"][name] = {
        "password_hash": generate_password_hash(password),
        "role": role,
        "kit_dir": os.path.abspath(kit_dir),
        "site_dir": os.path.abspath(site_dir),
    }
    save_users(data, path)


def add_user_hashed(name, password_hash, kit_dir, site_dir, role="user", path=None):
    """Like add_user but takes an existing password hash (the plain password is never kept)."""
    if not NAME_RE.match(name or ""):
        raise ValueError("Name must be lowercase letters, digits, - or _ (2-21 chars, start with a letter).")
    if role not in ("admin", "user"):
        raise ValueError("Role must be admin or user.")
    if not isinstance(password_hash, str) or not password_hash:
        raise ValueError("A password hash is required.")
    data = load_users(path)
    if name in data["users"]:
        raise ValueError(f"{name} already exists. Use passwd to change the password.")
    data["users"][name] = {
        "password_hash": password_hash,
        "role": role,
        "kit_dir": os.path.abspath(kit_dir),
        "site_dir": os.path.abspath(site_dir),
    }
    save_users(data, path)


def set_password(name, password, path=None):
    data = load_users(path)
    if name not in data["users"]:
        raise KeyError(name)
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    data["users"][name]["password_hash"] = generate_password_hash(password)
    save_users(data, path)


def remove_user(name, path=None):
    data = load_users(path)
    if name not in data["users"]:
        raise KeyError(name)
    del data["users"][name]
    save_users(data, path)


def check_login(name, password, path=None):
    """Return the user record (with 'name') on success, else None."""
    u = load_users(path)["users"].get(name or "")
    # Always do a hash check so timing does not reveal whether the name exists.
    h = u["password_hash"] if u else generate_password_hash("x")
    ok = check_password_hash(h, password or "")
    if u and ok:
        return {"name": name, "role": u.get("role", "user"),
                "kit_dir": u.get("kit_dir"), "site_dir": u.get("site_dir")}
    return None


def _ask_password():
    p1 = getpass.getpass("Password: ")
    p2 = getpass.getpass("Again: ")
    if p1 != p2:
        sys.exit("Passwords do not match.")
    return p1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Manage Job Finder logins")
    ap.add_argument("cmd", choices=["add", "passwd", "remove", "list"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--kit")
    ap.add_argument("--site")
    ap.add_argument("--role", default="user", choices=["admin", "user"])
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            for n, u in sorted(load_users()["users"].items()):
                print(f"{n}\t{u.get('role')}\t{u.get('kit_dir')}\t{u.get('site_dir')}")
            return 0
        if not a.name:
            sys.exit("Give a name.")
        if a.cmd == "add":
            if not a.kit or not a.site:
                sys.exit("add needs --kit DIR and --site DIR.")
            add_user(a.name, _ask_password(), a.kit, a.site, a.role)
            print(f"Added {a.name}.")
        elif a.cmd == "passwd":
            set_password(a.name, _ask_password())
            print(f"Password changed for {a.name}.")
        elif a.cmd == "remove":
            remove_user(a.name)
            print(f"Removed {a.name}.")
    except (ValueError, KeyError) as e:
        sys.exit(f"Error: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
