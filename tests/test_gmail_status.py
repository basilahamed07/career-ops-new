"""Offline tests for scripts/gmail_status.py (HTTP layer mocked, temp tracker)."""
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import gmail_status as G  # noqa: E402
import tracker as T  # noqa: E402


def row(**k):
    r = {c: "" for c in T.COLS}
    r.update(date="2020-01-01", updated="2020-01-01", status="new", company="Acme", title="AI Engineer",
             url="https://jobs.lever.co/acme/1")
    r.update(k)
    return r


def msg(frm="Acme Recruiting <no-reply@acme.com>", subject="Thank you for applying", date="2026-11-20", body=""):
    return {"from": frm, "subject": subject, "snippet": "", "date_str": date, "body": body}


def b64(s):
    return base64.urlsafe_b64encode(s.encode()).decode()


class AuthTests(unittest.TestCase):
    def test_auth_url_readonly_and_pkce(self):
        v, ch = G.make_pkce()
        u = G.build_auth_url("cid", ch, "st")
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
        self.assertEqual(q["scope"], ["https://www.googleapis.com/auth/gmail.readonly"])
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["code_challenge"], [ch])
        self.assertEqual(q["access_type"], ["offline"])
        self.assertEqual(q["prompt"], ["consent"])
        self.assertEqual(q["redirect_uri"], ["http://127.0.0.1:8765/"])
        self.assertNotIn(v, u)

    def test_extract_code(self):
        self.assertEqual(G.extract_code("http://127.0.0.1:8765/?state=st&code=4%2Fabc&scope=x", "st"), "4/abc")
        with self.assertRaises(ValueError):
            G.extract_code("http://127.0.0.1:8765/?error=access_denied")
        with self.assertRaises(ValueError):
            G.extract_code("http://127.0.0.1:8765/?state=other&code=x", "st")

    def test_token_saved_0600_and_refresh(self):
        d = tempfile.mkdtemp()
        G.GDIR, G.TOKEN_FILE = d, os.path.join(d, "token.json")
        G.save_token({"client_id": "c", "refresh_token": "r", "access_token": "old", "expires_at": 0})
        self.assertEqual(os.stat(G.TOKEN_FILE).st_mode & 0o777, 0o600)
        with mock.patch.object(G, "http_json", return_value={"access_token": "new", "expires_in": 3600}) as h:
            self.assertEqual(G.access_token(), "new")
            self.assertEqual(h.call_args[0][2]["grant_type"], "refresh_token")
        self.assertEqual(G.access_token(), "new")   # cached, no second call


class MatchTests(unittest.TestCase):
    def test_normalise(self):
        self.assertEqual(G.norm_company("BYTEDANCE PTE. LTD."), "bytedance")
        self.assertEqual(G.norm_company("Acme Group Inc"), "acme")

    def test_bytedance(self):
        m = msg(frm="ByteDance Recruiting <no-reply@bytedance.com>")
        self.assertTrue(G.matches_company("BYTEDANCE PTE. LTD.", m))
        self.assertFalse(G.matches_company("Grab Holdings", m))

    def test_ats_sender_needs_name_in_subject(self):
        m = msg(frm="Stripe Recruiting <no-reply@greenhouse.io>", subject="Thanks for applying")
        self.assertTrue(G.matches_company("Stripe Inc", m))
        # company only in the subject is not a strong match
        self.assertFalse(G.matches_company("Stripe Inc", msg(frm="Jobs <no-reply@greenhouse.io>",
                                                              subject="Thanks for applying to Stripe")))
        self.assertFalse(G.matches_company("Greenhouse Ltd", msg(frm="x <a@greenhouse.io>", subject="hi")))

    def test_job_url_domain(self):
        rows = [row(company="Foo Labs", url="https://careers.zeta.com/j/1")]
        self.assertEqual(len(G.match_rows(rows, msg(frm="HR <hr@zeta.com>"))), 1)


class ClassifyTests(unittest.TestCase):
    def test_table(self):
        cases = {"We have received your application": "applied", "Application received": "applied",
                 "Schedule a call with us": "interview", "Coding test invitation": "interview",
                 "Unfortunately we will not proceed": "rejected", "We regret to inform you": "rejected",
                 "Unfortunately your application was unsuccessful": "rejected",
                 "Unfortunately the cafe is closed": None, "Interview questions at Apple": None,
                 "Next steps for you": None, "Offer letter attached": "offer",
                 "We are pleased to offer you the role": "offer", "Weekly newsletter": None}
        for t, want in cases.items():
            self.assertEqual(G.classify(t), want, t)

    def test_forward_only(self):
        self.assertFalse(G.should_move("new", "applied"))               # needs the domain check
        self.assertTrue(G.should_move("new", "applied", domain_ok=True))
        self.assertTrue(G.should_move("ready", "applied", domain_ok=True))
        self.assertFalse(G.should_move("shortlisted", "applied", domain_ok=True))
        self.assertFalse(G.should_move("interview", "applied"))
        self.assertFalse(G.should_move("applied", "applied"))
        self.assertTrue(G.should_move("applied", "interview"))
        self.assertTrue(G.should_move("interview", "rejected"))
        self.assertTrue(G.should_move("followed-up", "offer"))
        self.assertFalse(G.should_move("rejected", "offer"))
        self.assertFalse(G.should_move("offer", "rejected"))
        self.assertFalse(G.should_move("offer", "interview"))
        for st in ("new", "shortlisted", "evaluated", "ready", "skipped"):
            self.assertFalse(G.should_move(st, "rejected"))
            self.assertFalse(G.should_move(st, "interview"))


class ReviewScenarioTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        T.FILE, T.HIST = os.path.join(d, "tracker.md"), os.path.join(d, "hist.jsonl")
        T.save([row(company="Apple", status="applied", url="https://jobs.apple.com/1"),
                row(company="Sea Limited", status="applied", url="https://sea.com/j/1"),
                row(company="Globex", status="offer", url="https://globex.com/j/1"),
                row(company="Initech", status="ready", url="https://initech.com/j/1"),
                row(company="Hooli", status="shortlisted", url="https://hooli.com/j/1")])

    def status(self, c):
        return [r for r in T.load() if r["company"] == c][0]["status"]

    def run_msgs(self, *msgs):
        rows = T.load()
        changes, _un, hand = G.plan(list(msgs), rows)
        G.apply_changes(changes)
        return changes, hand

    def test_glassdoor_apple_not_interview(self):
        m = msg(frm="Glassdoor <noreply@glassdoor.com>", date="2026-11-20",
                subject="Apple is hiring: interview questions at Apple")
        ch, _ = self.run_msgs(m)
        self.assertEqual(ch, [])
        self.assertEqual(self.status("Apple"), "applied")

    def test_newsletter_sea_not_rejected(self):
        m = msg(frm="Daily <newsletter@travelblog.com>", subject="Sea views: unfortunately the ferry is late")
        m["snippet"] = "unfortunately your application of sunscreen"
        ch, _ = self.run_msgs(m)
        self.assertEqual(ch, [])
        self.assertEqual(self.status("Sea Limited"), "applied")
        # a normal-looking sender still needs the DOMAIN for a short/common name
        m2 = msg(frm="Sea Views <hello@seaviews.com>", subject="Unfortunately we regret to inform you")
        ch, _ = self.run_msgs(m2)
        self.assertEqual(ch, [])
        self.assertEqual(self.status("Sea Limited"), "applied")

    def test_stray_unfortunately_does_not_move_offer(self):
        m = msg(frm="Globex HR <hr@globex.com>", subject="Unfortunately your application was not moving forward")
        ch, _ = self.run_msgs(m)
        self.assertEqual(ch, [])
        self.assertEqual(self.status("Globex"), "offer")

    def test_blocked_senders(self):
        for frm in ("LinkedIn <jobs-noreply@linkedin.com>", "Indeed <a@indeed.com>", "x <a@mail.substack.com>",
                    "Initech <digest@initech.com>", "Initech <marketing@initech.com>"):
            self.assertTrue(G.is_blocked_sender(frm), frm)
        self.assertFalse(G.is_blocked_sender("Initech <hr@initech.com>"))

    def test_list_unsubscribe_without_company_reply_to(self):
        m = msg(frm="Initech <hr@initech.com>", subject="Thank you for applying")
        m["list_unsubscribe"] = "<mailto:u@x.com>"
        ch, _ = self.run_msgs(m)
        self.assertEqual(ch, [])
        m["reply_to"] = "hr@initech.com"
        ch, _ = self.run_msgs(m)
        self.assertEqual([c["to"] for c in ch], ["applied"])

    def test_not_applied_rows_untouched(self):
        frm = "Hooli <hr@hooli.com>"
        ch, hand = self.run_msgs(msg(frm=frm, subject="Interview invitation"),
                                 msg(frm=frm, subject="We regret to inform you"))
        self.assertEqual(ch, [])
        self.assertEqual(self.status("Hooli"), "shortlisted")
        self.assertTrue(hand)

    def test_confirmation_needs_sender_domain(self):
        self.run_msgs(msg(frm="Mail <jobs@random-ats.com>", subject="Thank you for applying to Initech"))
        self.assertEqual(self.status("Initech"), "ready")
        self.run_msgs(msg(frm="Initech <jobs@initech.com>", subject="Thank you for applying"))
        self.assertEqual(self.status("Initech"), "applied")

    def test_ambiguous_name_needs_domain(self):
        m = msg(frm="Apple Careers <jobs@gmail.com>", subject="Unfortunately we regret to inform you")
        self.assertFalse(G.matches_company("Apple", m))
        m = msg(frm="Apple <noreply@apple.com>", subject="Unfortunately we regret to inform you")
        self.assertTrue(G.matches_company("Apple", m))

    def test_weak_rule_goes_to_check_by_hand(self):
        m = msg(frm="Apple <noreply@apple.com>", subject="Next steps and interview")
        ch, hand = self.run_msgs(m)
        self.assertEqual(ch, [])
        self.assertEqual(len(hand), 1)
        self.assertEqual(self.status("Apple"), "applied")

    def test_apply_rereads_tracker_and_keeps_clicks(self):
        m = msg(frm="Apple <noreply@apple.com>", subject="Interview invitation")
        changes, _u, _h = G.plan([m], T.load())
        self.assertEqual(len(changes), 1)
        r = T.load()                    # the user clicks meanwhile
        for x in r:
            if x["company"] == "Apple":
                x["status"] = "offer"
            if x["company"] == "Hooli":
                x["status"] = "skipped"
        T.save(r)
        self.assertEqual(G.apply_changes(changes), [])   # never moved off offer
        self.assertEqual(self.status("Apple"), "offer")
        self.assertEqual(self.status("Hooli"), "skipped")
        # a still-valid change keeps other rows' concurrent edits
        r = T.load()
        for x in r:
            if x["company"] == "Apple":
                x["status"] = "followed-up"
            if x["company"] == "Hooli":
                x["notes"] = "clicked"
        T.save(r)
        G.apply_changes(changes)
        self.assertEqual(self.status("Apple"), "interview")
        self.assertEqual([x for x in T.load() if x["company"] == "Hooli"][0]["notes"], "clicked")

    def test_flock_fallback_and_tracker_locked(self):
        with mock.patch.object(T, "locked", None, create=True):
            with G.tracker_lock():
                pass
        self.assertTrue(os.path.exists(T.FILE + ".lock"))
        calls = []

        @contextlib.contextmanager
        def fake():
            calls.append(1)
            yield
        with mock.patch.object(T, "locked", fake, create=True):
            with G.tracker_lock():
                pass
        self.assertEqual(calls, [1])


class SignInTests(unittest.TestCase):
    def test_state_required(self):
        with self.assertRaises(ValueError):
            G.extract_code("http://127.0.0.1:8765/?code=abc", "st")
        with self.assertRaises(ValueError):
            G.extract_code("abc", "st")
        self.assertEqual(G.extract_code("http://127.0.0.1:8765/?state=st&code=abc", "st"), "abc")

    def run_auth(self, resp):
        d = tempfile.mkdtemp()
        G.GDIR, G.TOKEN_FILE = d, os.path.join(d, "token.json")
        cs = os.path.join(d, "c.json")
        with open(cs, "w") as f:
            json.dump({"installed": {"client_id": "cid", "client_secret": "s"}}, f)
        seen = {}
        real = G.build_auth_url

        def spy(cid, ch, st):
            seen["s"] = st
            return real(cid, ch, st)
        with mock.patch.object(G, "build_auth_url", spy), mock.patch.object(G, "http_json", return_value=resp), \
                mock.patch("builtins.input",
                           side_effect=lambda _p: f"http://127.0.0.1:8765/?state={seen['s']}&code=abc"), \
                mock.patch("sys.stdout", new=io.StringIO()):
            return G.cmd_auth(mock.Mock(client=cs))

    def test_wrong_scope_refused_and_not_saved(self):
        ro = "https://www.googleapis.com/auth/gmail.readonly"
        for scope in ("", ro + " https://mail.google.com/", "https://www.googleapis.com/auth/gmail.modify"):
            with self.assertRaises(RuntimeError):
                self.run_auth({"refresh_token": "r", "access_token": "a", "expires_in": 3600, "scope": scope})
            self.assertFalse(os.path.exists(G.TOKEN_FILE))

    def test_exact_scope_saved(self):
        self.assertEqual(self.run_auth({"refresh_token": "r", "access_token": "a", "expires_in": 3600,
                                        "scope": "https://www.googleapis.com/auth/gmail.readonly"}), 0)
        self.assertTrue(os.path.exists(G.TOKEN_FILE))


class ScanTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        T.FILE, T.HIST = os.path.join(d, "tracker.md"), os.path.join(d, "hist.jsonl")
        G.GDIR, G.TOKEN_FILE, G.LOG_FILE = d, os.path.join(d, "token.json"), os.path.join(d, "last-scan.json")
        T.save([row(), row(company="Other Co", title="ML", url="https://other.co/1")])

    def test_dry_run_changes_nothing(self):
        rows = T.load()
        before = open(T.FILE).read()
        ch, un = G.process([msg()], rows, dry_run=True)
        self.assertEqual(len(ch), 1)
        self.assertEqual(open(T.FILE).read(), before)
        self.assertFalse(os.path.exists(T.HIST))
        self.assertEqual(rows[0]["status"], "new")

    def test_real_run_updates_tracker_with_note(self):
        rows = T.load()
        ch, un = G.process([msg(), msg(subject="Interview invitation", date="2026-11-22"),
                            msg(frm="x <x@unknown.org>", subject="Application received")], rows)
        self.assertEqual([c["to"] for c in ch], ["applied", "interview"])
        self.assertEqual(len(un), 1)
        saved = T.load()[0]
        self.assertEqual(saved["status"], "interview")
        self.assertIn('gmail: "Interview invitation" (2026-11-22)', saved["notes"])
        self.assertIn("applied → interview", open(T.HIST).read())

    def test_no_downgrade_in_scan(self):
        r = T.load()
        r[0]["status"] = "interview"
        T.save(r)
        rows = T.load()
        ch, _ = G.process([msg()], rows)
        self.assertEqual(ch, [])

    def test_full_scan_with_mock_http(self):
        payload = {"id": "1", "snippet": "", "payload": {"headers": [
            {"name": "From", "value": "Acme <jobs@acme.com>"}, {"name": "Subject", "value": "Application received"},
            {"name": "Date", "value": "Mon, 20 Nov 2026 10:00:00 +0000"}],
            "mimeType": "text/plain", "body": {"data": b64("We have received your application")}}}
        G.save_token({"client_id": "c", "refresh_token": "r", "access_token": "t", "expires_at": 9e12})

        def fake(method, url, data=None, headers=None, timeout=30):
            self.assertEqual(method, "GET")
            return {"messages": [{"id": "1"}]} if url.split("?")[0].endswith("/messages") else payload
        with mock.patch.object(G, "http_json", side_effect=fake), mock.patch("sys.stdout", new=io.StringIO()):
            self.assertEqual(G.main(["scan", "--days", "7"]), 0)
        self.assertEqual(T.load()[0]["status"], "applied")
        log = json.load(open(G.LOG_FILE))
        self.assertEqual(log["emails_checked"], 1)
        self.assertEqual(len(log["changes"]), 1)


class ImapTests(unittest.TestCase):
    def test_fetch_imap_opens_readonly_and_parses_message(self):
        raw = (b"From: Acme Recruiting <jobs@acme.com>\r\n"
               b"Subject: Interview invitation\r\n"
               b"Date: Mon, 20 Nov 2026 10:00:00 +0000\r\n"
               b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
               b"We would like to invite you to an interview.")
        seen = {}

        class FakeBox:
            def __init__(self, host, port, timeout=30):
                seen["host"] = host

            def login(self, user, pw):
                seen["login"] = (user, pw)

            def select(self, mailbox, readonly=False):
                seen["select"] = (mailbox, readonly)
                return ("OK", [b"1"])

            def search(self, charset, query):
                return ("OK", [b"1"])

            def fetch(self, mid, spec):
                return ("OK", [(b"1 (RFC822)", raw)])

            def logout(self):
                seen["logout"] = True

        msgs = G.fetch_imap_messages(14, creds={"email": "u@gmail.com", "app_password": "abcd"}, imap_cls=FakeBox)
        self.assertEqual(seen["host"], "imap.gmail.com")
        self.assertEqual(seen["login"], ("u@gmail.com", "abcd"))
        self.assertEqual(seen["select"], ("INBOX", True))
        self.assertTrue(seen["logout"])
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0]["subject"], "Interview invitation")
        self.assertEqual(msgs[0]["date_str"], "2026-11-20")
        self.assertIn("invite you to an interview", msgs[0]["body"])

    def test_real_world_confirmation_and_brand_matching(self):
        rows = [
            row(company="Julius Baer", title="Machine Learning Engineer", date="2026-11-30", status="ready",
                url="https://sg.linkedin.com/jobs/view/ml-at-julius-baer-1"),
            row(company="Sea", title="AI Engineer", date="2026-11-30", status="new",
                url="https://sg.linkedin.com/jobs/view/ai-at-sea-1"),
            row(company="WSA – Wonderful Sound for All", title="AI Specialist", date="2026-11-26", status="ready",
                url="https://sg.linkedin.com/jobs/view/ai-at-wsa-1"),
            row(company="Barnes Aerospace", title="GenAI Engineer", date="2026-11-23", status="new",
                url="https://sg.linkedin.com/jobs/view/genai-at-barnes-1"),
        ]
        msgs = [
            msg(frm="HR Connect <noreply.hrconnect@juliusbaer.com>",
                subject="Receipt of Application - Machine Learning Engineer", date="2026-11-29"),
            msg(frm="Sea Careers <no-reply.hr@sea.com>",
                subject="Thank you for your application at Sea - AI Engineer", date="2026-11-30"),
            msg(frm="Wella Isogaya - WSA APAC <wella.isogaya@wsa3.teamtailor-mail.com>",
                subject="We have received your application!", date="2026-11-26"),
            msg(frm="careers@onebarnes.com",
                subject="Application Received: GenAI Engineer Position", date="2026-11-30"),
        ]
        ch, un, hand = G.plan(msgs, rows)
        self.assertEqual(un, [])
        self.assertEqual(hand, [])
        self.assertEqual([(c["company"], c["to"], c["sentiment"]) for c in ch], [
            ("Julius Baer", "applied", "positive"),
            ("Sea", "applied", "positive"),
            ("WSA – Wonderful Sound for All", "applied", "positive"),
            ("Barnes Aerospace", "applied", "positive"),
        ])

    def test_imap_header_prefilter_skips_non_job_bodies(self):
        hdr_spam = b"From: Newsletter <news@example.com>\r\nSubject: Weekly deals\r\nDate: Mon, 20 Nov 2026 10:00:00 +0000\r\n\r\n"
        hdr_job = b"From: Acme <hr@acme.com>\r\nSubject: Interview invitation\r\nDate: Mon, 20 Nov 2026 10:00:00 +0000\r\n\r\n"
        full_job = hdr_job + b"Schedule an interview."
        fetches = []

        class FakeBox:
            def __init__(self, *a, **k): pass
            def login(self, *a): pass
            def select(self, *a, **k): return ("OK", [b"1"])
            def search(self, *a): return ("OK", [b"1 2"])
            def fetch(self, seq, spec):
                fetches.append((seq, spec))
                if "HEADER.FIELDS" in spec:
                    return ("OK", [(b"1 (BODY[HEADER])", hdr_spam), (b"2 (BODY[HEADER])", hdr_job)])
                return ("OK", [(b"2 (RFC822)", full_job)])
            def logout(self): pass

        msgs = G.fetch_imap_messages(14, creds={"email": "u@gmail.com", "app_password": "abcd"},
                                     imap_cls=FakeBox, rows=[row()])
        self.assertEqual(len(fetches), 2)
        self.assertEqual(fetches[1][0], b"2")   # only message 2 body fetched, never message 1
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0]["subject"], "Interview invitation")


if __name__ == "__main__":
    unittest.main()
