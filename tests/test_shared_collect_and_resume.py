import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import collect_shared as CS
import prescore as P

DAILY_SCRIPT = os.path.join(ROOT, "scripts", "run_daily.sh")
RUN_ALL_SCRIPT = os.path.join(ROOT, "scripts", "run_all.sh")


class ResumeAndSharedCollectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_prescore_quick_partial_resume_and_merge(self):
        old_root = P.C.ROOT
        try:
            P.C.ROOT = self.tmp
            sl_dir = os.path.join(self.tmp, "data", "shortlist")
            os.makedirs(sl_dir, exist_ok=True)
            sl_path = os.path.join(sl_dir, "2026-12-04-singapore.json")
            quick_path = os.path.join(sl_dir, "2026-12-04-singapore-quick.json")
            jobs = [
                {"url": "https://example.com/1", "title": "Engineer 1", "company": "A"},
                {"url": "https://example.com/2", "title": "Engineer 2", "company": "B"},
                {"url": "https://example.com/3", "title": "Engineer 3", "company": "C"},
            ]
            with open(sl_path, "w") as f:
                json.dump({"meta": {"country": "singapore"}, "jobs": jobs}, f)

            # Only job 1 scored before interruption
            with open(quick_path, "w") as f:
                json.dump({"model_pass": "quick", "jobs": [{"url": "https://example.com/1", "score": 4.0}]}, f)

            status, have, total = P.prepare_quick_resume("singapore", "2026-12-04")
            self.assertEqual((status, have, total), ("partial", 1, 3))
            with open(sl_path) as f:
                rem = json.load(f)["jobs"]
            self.assertEqual([j["url"] for j in rem], ["https://example.com/2", "https://example.com/3"])

            # Resumed AI scores remaining 2 jobs
            with open(quick_path, "w") as f:
                json.dump({"model_pass": "quick", "jobs": [
                    {"url": "https://example.com/2", "score": 3.5},
                    {"url": "https://example.com/3", "score": 2.0},
                ]}, f)
            merged_count = P.merge_quick_scores("singapore", "2026-12-04")
            self.assertEqual(merged_count, 3)
            with open(quick_path) as f:
                merged = json.load(f)["jobs"]
            self.assertEqual([j["url"] for j in merged], [j["url"] for j in jobs])
            with open(sl_path) as f:
                restored = json.load(f)["jobs"]
            self.assertEqual(len(restored), 3)
            status2, have2, total2 = P.prepare_quick_resume("singapore", "2026-12-04")
            self.assertEqual((status2, have2, total2), ("complete", 3, 3))
        finally:
            P.C.ROOT = old_root

    def test_run_daily_skips_completed_steps_on_resume_and_supports_skip_collect(self):
        kit = os.path.join(self.tmp, "kit")
        os.makedirs(os.path.join(kit, "scripts"))
        os.makedirs(os.path.join(kit, "data", "runs"))
        os.makedirs(os.path.join(kit, "data", "shortlist"))
        os.makedirs(os.path.join(kit, "reports", "daily"))
        shutil.copy(DAILY_SCRIPT, os.path.join(kit, "scripts", "run_daily.sh"))
        stub = '''
import os, sys
name = os.path.basename(sys.argv[0])[:-3]
with open("data/calls.log", "a") as f:
    f.write(name + " " + " ".join(sys.argv[1:]) + "\\n")
'''
        for name in ("scan_careers", "scan_boards", "run_apify", "prescore", "build_site", "tracker"):
            with open(os.path.join(kit, "scripts", name + ".py"), "w") as f:
                f.write(stub)

        day = "2026-12-04"
        # Simulate careers + boards already finished before interruption
        with open(os.path.join(kit, "data", "runs", f"{day}-careers-singapore.json"), "w") as f:
            json.dump({"jobs": []}, f)
        with open(os.path.join(kit, "data", "runs", f"{day}-boards-singapore.json"), "w") as f:
            json.dump({"jobs": []}, f)

        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": kit, "SKIP_CLAUDE": "1",
               "JOB_COUNTRIES": "singapore", "RUN_DATE": day, "SITE_DIR": os.path.join(kit, "site")}
        p = subprocess.run(["bash", os.path.join(kit, "scripts", "run_daily.sh")], env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(kit, "data", "calls.log")) as f:
            calls = f.read().splitlines()
        self.assertFalse(any(c.startswith("scan_careers") for c in calls))
        self.assertFalse(any(c.startswith("scan_boards") for c in calls))
        self.assertTrue(any(c.startswith("prescore") for c in calls))

        # SKIP_COLLECT=1 skips all collection and runs prescore
        os.remove(os.path.join(kit, "data", "calls.log"))
        env["SKIP_COLLECT"] = "1"
        env["APIFY_TOKEN"] = "tok"
        p2 = subprocess.run(["bash", os.path.join(kit, "scripts", "run_daily.sh")], env=env,
                            capture_output=True, text=True, timeout=30)
        self.assertEqual(p2.returncode, 0, p2.stdout + p2.stderr)
        with open(os.path.join(kit, "data", "calls.log")) as f:
            calls2 = f.read().splitlines()
        self.assertFalse(any(c.startswith(("scan_careers", "scan_boards", "run_apify")) for c in calls2))
        self.assertTrue(any(c.startswith("prescore") for c in calls2))

    def test_collect_shared_groups_by_country_merges_roles_and_segregates(self):
        kit1 = os.path.join(self.tmp, "kit-u1")
        kit2 = os.path.join(self.tmp, "kit-u2")
        kit3 = os.path.join(self.tmp, "kit-u3")
        for kit, country, roles, kws, src in (
            (kit1, "singapore", ["Backend Engineer"], ["Python", "Go"], "full"),
            (kit2, "singapore", ["Product Designer"], ["Figma", "UX"], "free"),
            (kit3, "uk", ["Data Analyst"], ["SQL"], "free"),
        ):
            os.makedirs(os.path.join(kit, "config"), exist_ok=True)
            with open(os.path.join(kit, "config", "profile.yml"), "w") as f:
                f.write(
                    f"default_country: {country}\nsources: {src}\n"
                    "target_roles:\n" + "".join(f'  - "{r}"\n' for r in roles) +
                    "title_keywords:\n" + "".join(f'  - "{k}"\n' for k in kws)
                )
        users_file = os.path.join(self.tmp, "users.json")
        with open(users_file, "w") as f:
            json.dump({"users": {
                "u1": {"kit_dir": kit1},
                "u2": {"kit_dir": kit2},
                "u3": {"kit_dir": kit3},
            }}, f)

        shared_dir = os.path.join(self.tmp, "shared")
        calls = []

        def fake_cmd(cmd, env):
            calls.append((os.path.basename(cmd[1]), cmd, dict(env)))
            out_dir = cmd[cmd.index("--out-dir") + 1]
            country = cmd[cmd.index("--country") + 1]
            day = env["RUN_DATE"]
            script = os.path.basename(cmd[1])
            if script == "scan_careers.py":
                with open(cmd[cmd.index("--roles-file") + 1]) as rf:
                    roles_data = json.load(rf)
                with open(os.path.join(out_dir, f"{day}-careers-{country}.json"), "w") as out:
                    json.dump({"roles_used": roles_data, "jobs": [{"url": f"https://ex.com/{country}"}]}, out)
            elif script == "scan_boards.py":
                with open(os.path.join(out_dir, f"{day}-boards-{country}.json"), "w") as out:
                    json.dump({"jobs": []}, out)
            return 0

        rc = CS.collect_all(day="2026-12-04", shared_root=shared_dir, users_file=users_file,
                            resume=True, run_cmd=fake_cmd, skip_apify=True)
        self.assertEqual(rc, 0)
        # Singapore collected ONCE for both u1 (engineer) and u2 (designer), UK once for u3
        careers_calls = [c for c in calls if c[0] == "scan_careers.py"]
        self.assertEqual(len(careers_calls), 2)
        with open(os.path.join(kit1, "data", "runs", "2026-12-04-careers-singapore.json")) as f:
            sg1 = json.load(f)
        with open(os.path.join(kit2, "data", "runs", "2026-12-04-careers-singapore.json")) as f:
            sg2 = json.load(f)
        self.assertEqual(sg1["roles_used"]["roles"], ["Backend Engineer", "Product Designer"])
        self.assertEqual(sg1["roles_used"]["keywords"], ["Python", "Go", "Figma", "UX"])
        self.assertEqual(sg1, sg2)
        self.assertTrue(os.path.exists(os.path.join(kit3, "data", "runs", "2026-12-04-careers-uk.json")))
        self.assertFalse(os.path.exists(os.path.join(kit3, "data", "runs", "2026-12-04-careers-singapore.json")))

        # Second run on same day resumes cleanly (0 new collection commands)
        calls.clear()
        rc2 = CS.collect_all(day="2026-12-04", shared_root=shared_dir, users_file=users_file,
                             resume=True, run_cmd=fake_cmd, skip_apify=True)
        self.assertEqual(rc2, 0)
        self.assertEqual(calls, [])

        # New user added later same day in Singapore with a new role triggers Singapore re-collect (not UK)
        kit4 = os.path.join(self.tmp, "kit-u4")
        os.makedirs(os.path.join(kit4, "config"), exist_ok=True)
        with open(os.path.join(kit4, "config", "profile.yml"), "w") as f:
            f.write('default_country: singapore\nsources: free\ntarget_roles:\n  - "ML Engineer"\ntitle_keywords:\n  - "PyTorch"\n')
        with open(users_file, "w") as f:
            json.dump({"users": {"u1": {"kit_dir": kit1}, "u2": {"kit_dir": kit2},
                                 "u3": {"kit_dir": kit3}, "u4": {"kit_dir": kit4}}}, f)
        calls.clear()
        rc3 = CS.collect_all(day="2026-12-04", shared_root=shared_dir, users_file=users_file,
                             resume=True, run_cmd=fake_cmd, skip_apify=True)
        self.assertEqual(rc3, 0)
        self.assertEqual([c[1][c[1].index("--country") + 1] for c in calls], ["singapore", "singapore"])
        self.assertTrue(os.path.exists(os.path.join(kit4, "data", "runs", "2026-12-04-careers-singapore.json")))

    def test_run_all_syntax(self):
        self.assertEqual(subprocess.run(["bash", "-n", RUN_ALL_SCRIPT]).returncode, 0)
        self.assertEqual(subprocess.run(["bash", "-n", DAILY_SCRIPT]).returncode, 0)

    def test_seven_day_cleanup_prunes_shared_runs_and_per_kit_artifacts(self):
        now = dt.datetime(2026, 12, 12, 7, 0, tzinfo=dt.timezone.utc).timestamp()
        old_ts = now - 8 * 86400
        just_over_7d = now - (7 * 86400 + 60)
        fresh_ts = now - 6 * 86400

        shared_dir = os.path.join(self.tmp, "shared-runs")
        old_day_dir = os.path.join(shared_dir, "2026-12-04")
        fresh_day_dir = os.path.join(shared_dir, "2026-12-06")
        today_dir = os.path.join(shared_dir, "2026-12-12")
        for d, ts in ((old_day_dir, old_ts), (fresh_day_dir, fresh_ts), (today_dir, now)):
            os.makedirs(d, exist_ok=True)
            f = os.path.join(d, "2026-12-04-careers-singapore.json")
            with open(f, "w") as fp:
                fp.write("{}")
            os.utime(f, (ts, ts))
            os.utime(d, (ts, ts))

        kit1 = os.path.join(self.tmp, "kit-u1")
        for sub in ("data/runs", "data/shortlist", "logs/.parallel-2026-12-04", "reports/daily"):
            os.makedirs(os.path.join(kit1, sub), exist_ok=True)
        os.utime(os.path.join(kit1, "logs/.parallel-2026-12-04"), (old_ts, old_ts))

        def touch(rel, ts):
            p = os.path.join(kit1, rel)
            with open(p, "w") as fp:
                fp.write("x")
            os.utime(p, (ts, ts))
            return p

        old_careers = touch("data/runs/2026-12-04-careers-singapore.json", just_over_7d)
        old_boards = touch("data/runs/2026-12-04-boards-singapore.json", old_ts)
        old_raw = touch("data/runs/2026-12-04-unknown-raw.json", old_ts)
        old_lock = touch("data/runs/2026-12-04-unknown-raw.json.lock", old_ts)
        keep_runs_gitkeep = touch("data/runs/.gitkeep", old_ts)
        fresh_careers = touch("data/runs/2026-12-06-careers-singapore.json", fresh_ts)
        old_shortlist = touch("data/shortlist/2026-12-04-singapore.json", old_ts)
        fresh_shortlist = touch("data/shortlist/2026-12-06-singapore.json", fresh_ts)
        old_prompt = touch("data/.resume-prompt-2026-12-04-singapore.txt", old_ts)
        old_log = touch("logs/2026-11-01.log", now - 35 * 86400)
        recent_log = touch("logs/2026-12-04.log", old_ts)  # 8 days old < 30 log_days
        keep_report = touch("reports/daily/2026-11-01-singapore.md", now - 40 * 86400)
        keep_tracker = touch("data/tracker.md", now - 40 * 86400)
        keep_eval = touch("data/evaluated.jsonl", now - 40 * 86400)

        users_file = os.path.join(self.tmp, "users.json")
        with open(users_file, "w") as f:
            json.dump({"users": {"u1": {"kit_dir": kit1}}}, f)

        removed = CS.prune_all(shared_root=shared_dir, users_file=users_file, days=7, log_days=30,
                               now=now, fallback_root=kit1)
        self.assertGreaterEqual(removed, 8)
        self.assertFalse(os.path.exists(old_day_dir))
        self.assertTrue(os.path.exists(fresh_day_dir))
        self.assertTrue(os.path.exists(today_dir))
        for gone in (old_careers, old_boards, old_raw, old_lock, old_shortlist, old_prompt,
                     old_log, os.path.join(kit1, "logs/.parallel-2026-12-04")):
            self.assertFalse(os.path.exists(gone), f"expected deleted: {gone}")
        for kept in (keep_runs_gitkeep, fresh_careers, fresh_shortlist, recent_log,
                     keep_report, keep_tracker, keep_eval):
            self.assertTrue(os.path.exists(kept), f"expected kept: {kept}")

    def test_run_daily_fallback_cleanup_deletes_7d_runs_and_shortlist(self):
        kit = os.path.join(self.tmp, "kit-fallback")
        os.makedirs(os.path.join(kit, "scripts"))
        os.makedirs(os.path.join(kit, "data", "runs"))
        os.makedirs(os.path.join(kit, "data", "shortlist"))
        os.makedirs(os.path.join(kit, "reports", "daily"))
        shutil.copy(DAILY_SCRIPT, os.path.join(kit, "scripts", "run_daily.sh"))
        stub = "import sys\n"
        for name in ("scan_careers", "scan_boards", "run_apify", "prescore", "build_site", "tracker"):
            with open(os.path.join(kit, "scripts", name + ".py"), "w") as f:
                f.write(stub)

        old_ts = time.time() - 8 * 86400
        old_run = os.path.join(kit, "data", "runs", "2026-11-20-careers-singapore.json")
        old_sl = os.path.join(kit, "data", "shortlist", "2026-11-20-singapore.json")
        keep_run = os.path.join(kit, "data", "runs", "2026-12-04-careers-singapore.json")
        for p in (old_run, old_sl, keep_run):
            with open(p, "w") as f:
                f.write("{}")
        os.utime(old_run, (old_ts, old_ts))
        os.utime(old_sl, (old_ts, old_ts))

        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": kit, "SKIP_CLAUDE": "1",
               "SKIP_COLLECT": "1", "JOB_COUNTRIES": "singapore", "RUN_DATE": "2026-12-04",
               "SITE_DIR": os.path.join(kit, "site")}
        p = subprocess.run(["bash", os.path.join(kit, "scripts", "run_daily.sh")], env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.path.exists(old_run))
        self.assertFalse(os.path.exists(old_sl))
        self.assertTrue(os.path.exists(keep_run))


if __name__ == "__main__":
    unittest.main()
