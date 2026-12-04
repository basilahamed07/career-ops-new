import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPT = os.path.join(ROOT, "scripts", "run_daily.sh")
INSTALL = os.path.join(ROOT, "scripts", "install_timers.sh")

# A stand-in for every Python step: records its call, and the careers scan also records how many
# countries were scanning at the same moment. Country "bad" makes the boards step fail.
STUB = r'''
import os, sys, time
name = os.path.basename(sys.argv[0])[:-3]
args = sys.argv[1:]
country = args[args.index("--country") + 1] if "--country" in args else ""
os.makedirs("data/running", exist_ok=True)
def log(line):
    with open("data/calls.log", "a") as f:
        f.write(line + "\n")
log(name + " " + " ".join(args))
if name == "scan_careers":
    mark = "data/running/" + country
    open(mark, "w").close()
    log("concurrent %d" % len(os.listdir("data/running")))
    time.sleep(0.25)
    os.remove(mark)
if name == "scan_boards" and country == "bad":
    sys.exit(3)
'''


class RunDailyTests(unittest.TestCase):
    def test_run_daily_has_prescore_and_profile_steps(self):
        with open(SCRIPT, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('step "prescore:$c"', text)
        self.assertIn("deploy/profile-prompt.txt", text)
        self.assertIn("data/.resume.sha256", text)
        self.assertLess(text.index("data/.resume.sha256"), text.index('step "careers:$c"'))
        self.assertEqual(subprocess.run(["bash", "-n", SCRIPT]).returncode, 0)

    def make_kit(self):
        kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kit, True)
        os.makedirs(os.path.join(kit, "scripts"))
        shutil.copy(SCRIPT, os.path.join(kit, "scripts", "run_daily.sh"))
        for name in ("scan_careers", "scan_boards", "run_apify", "prescore", "build_site", "tracker"):
            with open(os.path.join(kit, "scripts", name + ".py"), "w") as f:
                f.write(STUB)
        return kit

    def run_kit(self, kit, **env):
        base = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": kit, "SKIP_CLAUDE": "1",
                "SITE_DIR": os.path.join(kit, "site")}
        base.update(env)
        p = subprocess.run(["bash", os.path.join(kit, "scripts", "run_daily.sh")], env=base,
                           capture_output=True, text=True, timeout=60)
        with open(os.path.join(kit, "data", "calls.log")) as f:
            calls = f.read().splitlines()
        with open(os.path.join(kit, "data", "last-run.jsonl")) as f:
            steps = [json.loads(line) for line in f]
        return p, calls, steps

    def test_parallel_collection_then_apify_one_by_one(self):
        kit = self.make_kit()
        p, calls, steps = self.run_kit(kit, JOB_COUNTRIES="aa bb cc dd", MAX_PARALLEL_COUNTRIES="2",
                                       APIFY_TOKEN="x")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # never more than 2 countries at once, and it really ran in parallel
        conc = [int(c.split()[1]) for c in calls if c.startswith("concurrent")]
        self.assertEqual(len(conc), 4)
        self.assertLessEqual(max(conc), 2)
        self.assertEqual(max(conc), 2)
        # careers gets the registry + share flags
        careers = [c for c in calls if c.startswith("scan_careers")]
        self.assertTrue(all("--registry" in c and "--share 2" in c for c in careers), careers)
        # all free collection finishes before the first Apify run; Apify + prescore go country by country
        last_free = max(i for i, c in enumerate(calls) if c.startswith(("scan_careers", "scan_boards")))
        paid = [c.split()[0] + ":" + c.split()[2] for c in calls if c.startswith(("run_apify", "prescore"))]
        self.assertGreater(min(i for i, c in enumerate(calls) if c.startswith("run_apify")), last_free)
        self.assertEqual(paid, ["run_apify:aa", "prescore:aa", "run_apify:bb", "prescore:bb",
                                "run_apify:cc", "prescore:cc", "run_apify:dd", "prescore:dd"])
        # every parallel step was recorded, one valid JSON line each
        names = {s["step"] for s in steps}
        for c in ("aa", "bb", "cc", "dd"):
            self.assertIn("careers:" + c, names)
            self.assertIn("boards:" + c, names)
        # each country's log is one section, not mixed
        with open(os.path.join(kit, "logs", os.listdir(os.path.join(kit, "logs"))[0])) as f:
            log = f.read()
        self.assertIn("──── aa (collection) ────\n── careers:aa\n── boards:aa", log)

    def test_failure_in_parallel_job_is_counted(self):
        kit = self.make_kit()
        p, calls, steps = self.run_kit(kit, JOB_COUNTRIES="aa bad", SKIP_REGISTRY="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("1 failed step", p.stdout)
        self.assertEqual([s["rc"] for s in steps if s["step"] == "boards:bad"], [3])
        careers = [c for c in calls if c.startswith("scan_careers")]
        self.assertTrue(all("--registry" not in c and "--share 2" in c for c in careers), careers)
        self.assertFalse(any(c.startswith("run_apify") for c in calls))  # no APIFY_TOKEN

    def test_single_country_streams_live(self):
        kit = self.make_kit()
        p, calls, steps = self.run_kit(kit, JOB_COUNTRIES="india", SKIP_REGISTRY="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("──── india (collection) ────\n── careers:india\n── boards:india", p.stdout)
        self.assertNotIn("   start india", p.stdout)
        self.assertEqual({s["step"] for s in steps} >= {"careers:india", "boards:india", "prescore:india", "site"}, True)

    def test_timers(self):
        def read(name):
            with open(os.path.join(ROOT, "deploy", name), encoding="utf-8") as f:
                return f.read()
        # the days are a setting (every day, or Mon..Fri after `setup.py set-time --weekdays`); the time is 07:00 India
        self.assertRegex(read("kit-daily.timer"), r"(?m)^OnCalendar=(\*-\*-\*|Mon\.\.Fri|[A-Za-z,]+) 07:00 Asia/Kolkata$")
        self.assertIn("OnCalendar=*-*-* 02:00 Asia/Kolkata", read("kit-sort.timer"))
        self.assertIn("scripts/sort_registry.py", read("kit-sort.service"))
        env = read("env.example")
        for k in ("MAX_PARALLEL_COUNTRIES", "REGISTRY_WORKERS", "REGISTRY_SORT_MINUTES",
                  "CAREERS_SCAN_MINUTES", "SKIP_REGISTRY"):
            self.assertIn(k, env)

    def test_install_timers_dry_run(self):
        self.assertEqual(subprocess.run(["bash", "-n", INSTALL]).returncode, 0)
        p = subprocess.run(["bash", INSTALL, "--dry-run", "--user", "someone"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        for unit in ("kit-daily.service", "kit-daily.timer", "kit-sort.service", "kit-sort.timer",
                     "kit-gmail.service", "kit-gmail.timer"):
            self.assertIn("### /etc/systemd/system/" + unit, p.stdout)
        self.assertIn("User=someone", p.stdout)
        self.assertNotIn("__KIT__", p.stdout)
        self.assertNotIn("__USER__", p.stdout)


if __name__ == "__main__":
    unittest.main()
