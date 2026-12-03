"""Offline tests for scripts/boards_more.py (country job boards + extra remote feeds). Fixtures only."""
import datetime as dt
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import boards_more as B  # noqa: E402

TODAY = dt.date.today()
D1 = (TODAY - dt.timedelta(days=1)).isoformat()
OLD = (TODAY - dt.timedelta(days=40)).isoformat()
EPOCH1 = int(dt.datetime.combine(TODAY - dt.timedelta(days=1), dt.time(12)).timestamp())
RFC1 = (TODAY - dt.timedelta(days=1)).strftime("%a, %d %b %Y 10:00:00 +0000")

SEEK_DATA = {"results": {"jobs": [
    {"id": 81000001, "title": "AI Engineer", "advertiser": {"description": "Acme AU"}, "locations": [{"label": "Darwin NT"}],
     "listingDate": D1 + "T01:00:00Z", "salaryLabel": "$150k", "teaser": "LLM apps", "workTypes": ["Full time"]},
    {"id": 81000002, "title": "Chef", "advertiser": {"description": "Cafe"}, "location": "Sydney NSW", "listingDate": D1}]}}

FIX = {
    "au.seek.com": "<script>window.SEEK_REDUX_DATA = " + json.dumps(SEEK_DATA).replace("null", "undefined") + ";</script>",
    "rest.arbeitsagentur.de": json.dumps({"ergebnisliste": [
        {"stellenangebotsTitel": "AI Engineer (m/w/d)", "referenznummer": "12345-ABC/1-S", "firma": "Acme GmbH",
         "stellenlokationen": [{"adresse": {"ort": "Berlin", "land": "DEUTSCHLAND"}}], "datumErsteVeroeffentlichung": D1},
        {"stellenangebotsTitel": "LLM Engineer", "referenznummer": "999-OLD", "firma": "Old AG",
         "stellenlokationen": [{"adresse": {"ort": "Bonn"}}], "datumErsteVeroeffentlichung": OLD}]}),
    "jobsearch.api.jobtechdev.se": json.dumps({"hits": [
        {"id": "3170", "headline": "AI Engineer", "employer": {"name": "Norr AB"},
         "workplace_address": {"city": "Linköping", "region": "Östergötlands län", "country": "Sverige"},
         "publication_date": D1 + "T08:00:00", "description": {"text": "RAG"}}]}),
    "www.jobbank.gc.ca": """<feed><entry><title>AI engineer</title>
        <link rel="alternate" href="https://www.jobbank.gc.ca/jobsearch/jobposting/5001"/><updated>%sT00:00:00Z</updated>
        <summary><![CDATA[<strong>Employer:</strong> Maple Inc<br/><strong>Location:</strong> Toronto (ON)<br/>
        <strong>Salary:</strong> $90,000 annually<br/>]]></summary></entry></feed>""" % D1,
    "justjoin.it": json.dumps({"data": [{"slug": "acme-ai-engineer-warszawa", "title": "AI Engineer", "companyName": "Acme PL",
                                         "workplaceType": "hybrid", "city": "Warszawa", "publishedAt": D1 + "T00:00:00Z"}],
                               "meta": {"next": {"cursor": None}}}),
    "nofluffjobs.com": json.dumps({"postings": [
        {"id": "x1", "url": "llm-engineer-acme-krakow", "title": "LLM Engineer", "name": "Acme", "posted": EPOCH1 * 1000,
         "location": {"places": [{"city": "Kraków"}]}, "salary": {"from": 20000, "to": 30000, "currency": "PLN", "type": "b2b"}},
        {"id": "x2", "url": "llm-engineer-acme-remote", "title": "LLM Engineer", "name": "Acme", "posted": EPOCH1 * 1000,
         "location": {"places": [{"city": "Remote"}]}}]}),
    "feeds.itjobs.pt": """<rss><channel><item><title>Agentic AI Engineer</title>
        <link>https://www.itjobs.pt/oferta/1/agentic-ai-engineer?utm=x</link><pubDate>%s</pubDate>
        <description><![CDATA[Empresa: GRiT<br/>Localidade: Lisboa<br/>Modelo de trabalho: Remoto<br/>Tipo: Full-time]]></description>
        </item></channel></rss>""" % RFC1,
    "landing.jobs": json.dumps([{"title": "AI Engineer", "url": "https://landing.jobs/at/acme-labs/ai-engineer-in-porto",
                                 "locations": [{"city": "Porto", "country_code": "PT"}], "published_at": D1 + "T00:00:00Z",
                                 "gross_salary_low": 40000, "gross_salary_high": 60000, "currency_code": "EUR"}]),
    "www.welcometothejungle.com": 'window.env = {"PUBLIC_ALGOLIA_APPLICATION_ID":"CSEKHVMS53",'
                                  '"PUBLIC_ALGOLIA_API_KEY_CLIENT":"abcdefabcdefabcdefabcdef"}',
    "csekhvms53-dsn.algolia.net": json.dumps({"hits": [
        {"name": "AI Engineer", "slug": "ai-engineer_paris", "organization": {"slug": "acme", "name": "Acme FR"},
         "offices": [{"city": "Paris", "country": "France"}], "published_at_timestamp": EPOCH1}]}),
    "builtin.com": '<a href="/company/acme">Acme US</a><h2><a data-id="job-card-title" data-builtin-track-job-id="777">AI Engineer</a></h2>'
                   '<i class="fa-house-building"></i><span>Remote</span><i class="fa-clock"></i><span>1 day ago</span>'
                   '<script type="application/ld+json">{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":1,'
                   '"name":"AI Engineer","url":"https://builtin.com/job/ai-engineer/777","description":"Build LLM apps"}]}</script>',
    "www.themuse.com": '<h1 class="sr-count">1 job</h1><article class="sr-tile"><h2 class="sr-tile__title">'
                       '<a href="/jobs/acme/ai-engineer">AI Engineer</a></h2><a href="/profiles/acme">Acme</a>'
                       '<div class="sr-tile__details"><p>Full-time - New York, NY</p><p>Posted on %s %d</p></div></article>'
                       % ((TODAY - dt.timedelta(days=1)).strftime("%b"), (TODAY - dt.timedelta(days=1)).day),
    "glints.com": json.dumps({"data": {"searchJobsV3": {"jobsInPage": [
        {"id": "g-1", "title": "AI Engineer", "company": {"name": "Lion Pte"}, "city": {"name": "Singapore"},
         "country": {"name": "Singapore"}, "createdAt": D1 + "T00:00:00Z"}], "hasMore": False}}}),
    "www.techinasia.com": '<script src="//static.techinasia.com/assets/v5/app.0123abcd.js"></script>',
    "static.techinasia.com": 'x={apiKey: "abcdefabcdefabcdef12", appId: "ABCDEF1234"}',
    "abcdef1234-dsn.algolia.net": json.dumps({"results": [{"hits": [
        {"id": "t-1", "title": "LLM Engineer", "company": json.dumps({"name": "Merlion"}),
         "city": {"name": "Singapore", "country_name": "Singapore"}, "published_at": D1 + " 03:00:00"}], "nbPages": 1}]}),
    "api.mycareersfuture.gov.sg": json.dumps({"results": [
        {"title": "AI Engineer", "metadata": {"jobPostId": "m1", "newPostingDate": D1,
                                              "jobDetailsUrl": "https://www.mycareersfuture.gov.sg/job/it/ai-engineer-m1"},
         "hiringCompany": {"name": "Gov Tech"}, "address": {"districts": [{"location": "Central"}]},
         "salary": {"minimum": 6000, "maximum": 9000, "type": {"salaryType": "Monthly"}}}]}),
    "4dayweek.io": json.dumps({"jobs": [{"title": "AI Engineer", "slug": "ai-engineer-acme", "company_name": "Acme",
                                         "work_arrangement": "remote", "locations": [{"country": "UK"}], "posted": EPOCH1},
                                        {"title": "Expired AI", "slug": "x", "is_expired": True}], "has_more": False}),
    "www.workingnomads.com": json.dumps([{"title": "GenAI Developer", "url": "https://www.workingnomads.com/job/go/1/",
                                          "company_name": "Nomad Co", "location": "Europe", "pub_date": D1 + "T00:00:00"}]),
    "nodesk.co": "<rss><channel><item><title>AI Engineer at Remote Co</title><link>https://nodesk.co/remote-jobs/remote-co-ai/</link>"
                 "<pubDate>%s</pubDate></item></channel></rss>" % RFC1,
}
CALLS = []


def fake(url, data=None, headers=None, timeout=30):
    CALLS.append((url, data, headers))
    host = url.split("/")[2]
    if FIX.get(host) is None:
        raise ValueError("no fixture: " + url)
    return FIX[host]


EXPECT = {  # board: (title, url, location part, company)
    "seek": ("AI Engineer", "https://www.seek.com.au/job/81000001", "Darwin NT", "Acme AU"),
    "arbeitsagentur": ("AI Engineer (m/w/d)", "https://www.arbeitsagentur.de/jobsuche/jobdetail/12345-ABC%252F1-S", "Berlin", "Acme GmbH"),
    "platsbanken": ("AI Engineer", "https://arbetsformedlingen.se/platsbanken/annonser/3170", "Linköping", "Norr AB"),
    "jobbankca": ("AI engineer", "https://www.jobbank.gc.ca/jobsearch/jobposting/5001", "Toronto (ON)", "Maple Inc"),
    "justjoin": ("AI Engineer", "https://justjoin.it/job-offer/acme-ai-engineer-warszawa", "Warszawa", "Acme PL"),
    "nofluffjobs": ("LLM Engineer", "https://nofluffjobs.com/job/llm-engineer-acme-krakow", "Kraków", "Acme"),
    "itjobs": ("Agentic AI Engineer", "https://www.itjobs.pt/oferta/1/agentic-ai-engineer", "Lisboa, Remote", "GRiT"),
    "landingjobs": ("AI Engineer", "https://landing.jobs/at/acme-labs/ai-engineer-in-porto", "Porto", "Acme Labs"),
    "wttj": ("AI Engineer", "https://www.welcometothejungle.com/en/companies/acme/jobs/ai-engineer_paris", "Paris, France", "Acme FR"),
    "builtin": ("AI Engineer", "https://builtin.com/job/ai-engineer/777", "Remote", "Acme US"),
    "themuse": ("AI Engineer", "https://www.themuse.com/jobs/acme/ai-engineer", "New York, NY", "Acme"),
    "glints": ("AI Engineer", "https://glints.com/sg/opportunities/jobs/g-1", "Singapore", "Lion Pte"),
    "techinasia": ("LLM Engineer", "https://www.techinasia.com/jobs/t-1", "Singapore", "Merlion"),
    "mycareersfuture": ("AI Engineer", "https://www.mycareersfuture.gov.sg/job/it/ai-engineer-m1", "Central", "Gov Tech"),
    "4dayweek": ("AI Engineer", "https://4dayweek.io/job/ai-engineer-acme", "Remote", "Acme"),
    "workingnomads": ("GenAI Developer", "https://www.workingnomads.com/job/go/1/", "Remote", "Nomad Co"),
    "nodesk": ("AI Engineer", "https://nodesk.co/remote-jobs/remote-co-ai/", "Remote", "Remote Co"),
}


class BoardsMoreTests(unittest.TestCase):
    def setUp(self):
        B.FETCH = fake
        B.DELAY = 0
        B.C.tracker_urls = lambda: set()
        CALLS.clear()

    def test_each_board_reads_its_fixture(self):
        self.assertEqual(set(EXPECT), set(B.BOARDS))
        for name, (title, url, loc, comp) in EXPECT.items():
            with self.subTest(board=name):
                jobs = list(B.BOARDS[name](["AI Engineer"], 7))
                self.assertTrue(jobs, name)
                j = jobs[0]
                self.assertEqual((j["title"], j["url"], j["company"]), (title, url, comp))
                self.assertIn(loc, j["location"])
                self.assertEqual(j["source"], "board:" + name)
                self.assertIn("salary_text", j)
                if name not in ("landingjobs",):
                    self.assertEqual(j["posted_at"], D1, name)

    def test_map_only_has_real_countries(self):
        have = {f[:-3] for f in os.listdir(os.path.join(ROOT, "countries")) if f.endswith(".md") and not f.startswith("_")}
        for c, names in B.BOARDS_BY_COUNTRY.items():
            self.assertIn(c, have)
            for n in names:
                self.assertIn(n, B.BOARDS)
                self.assertIn(B.CONFIDENCE[n], ("api", "html", "guess"))
        self.assertNotIn("belgium", B.BOARDS_BY_COUNTRY)
        for n in B.REMOTE_FEEDS:
            self.assertIn(n, B.BOARDS)

    def test_run_filters_role_location_age(self):
        jobs, status, counts = B.run("germany", ["AI Engineer"], ["LLM"], ["Germany", "Berlin"], 7,
                                     sources=["arbeitsagentur"], verbose=False)
        self.assertEqual([j["title"] for j in jobs], ["AI Engineer (m/w/d)"])
        self.assertEqual(counts["too_old"], 1)
        self.assertTrue(status["arbeitsagentur"].startswith("ok"))

    def test_single_country_board_gets_country_name(self):
        jobs, _, counts = B.run("australia", ["AI Engineer"], [], ["Australia", "Sydney"], 7,
                                sources=["seek"], verbose=False)
        self.assertEqual(len(jobs), 1)  # Darwin NT matched via the added country name; Chef dropped on title
        self.assertIn("Australia", jobs[0]["location"])
        self.assertEqual(counts["wrong_role"], 1)

    def test_failure_is_isolated(self):
        FIX["glints.com"], old = None, FIX["glints.com"]
        try:
            jobs, status, _ = B.run("singapore", ["AI Engineer"], ["LLM"], ["Singapore"], 7, verbose=False)
        finally:
            FIX["glints.com"] = old
        self.assertIn("failed", status["glints"])
        self.assertTrue(status["techinasia"].startswith("ok"))
        self.assertIn("4dayweek", status)  # remote feeds run for every country
        self.assertTrue(any(j["source"] == "board:mycareersfuture" for j in jobs))

    def test_unreadable_date_keeps_the_rest_of_the_board(self):
        def board(roles, days):
            for i, posted in enumerate(("someday", D1)):
                yield {"title": "AI Engineer", "company": "A", "location": "Remote", "posted_at": posted,
                       "url": f"https://example.org/j{i}", "description": "", "source": "board:t"}
        old = dict(B.BOARDS)
        B.BOARDS["t_bad_date"] = board
        try:
            jobs, status, _ = B.run("uk", ["AI Engineer"], [], ["United Kingdom"], 7, sources=["t_bad_date"],
                                    verbose=False)
        finally:
            B.BOARDS.clear()
            B.BOARDS.update(old)
        self.assertTrue(status["t_bad_date"].startswith("ok"), status)
        self.assertEqual(len(jobs), 2)

    def test_tracker_urls_are_skipped(self):
        B.C.tracker_urls = lambda: {"https://4dayweek.io/job/ai-engineer-acme"}
        jobs, _, counts = B.run("uk", ["AI Engineer"], [], ["United Kingdom"], 7, sources=["4dayweek"], verbose=False)
        self.assertEqual(jobs, [])
        self.assertEqual(counts["seen"], 1)

    def test_requests(self):
        list(B.read_arbeitsagentur(["AI Engineer"], 3))
        url, _, headers = CALLS[-1]
        self.assertIn("veroeffentlichtseit=3", url)
        self.assertEqual(headers["X-API-Key"], "jobboerse-jobsuche")
        list(B.read_glints(["AI Engineer"]))
        self.assertEqual(CALLS[-1][1]["variables"]["data"]["CountryCode"], "SG")
        list(B.read_nofluffjobs(["LLM"]))
        self.assertEqual(CALLS[-1][1]["criteriaSearch"]["keyword"], ["LLM"])
        self.assertEqual(CALLS[-1][2]["Content-Type"], "application/infiniteSearch+json")

    def test_nofluff_dedupes_same_posting_per_region(self):
        jobs = list(B.read_nofluffjobs(["LLM"]))
        self.assertEqual(len(jobs), 1)


if __name__ == "__main__":
    unittest.main()
