"""Tests for scripts/cv_proofread.py (offline CV proofreader). Run: python3 -m unittest tests.test_cv_proofread -v"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from cv_proofread import proofread  # noqa: E402

BR, US = "British English", "American English"


def kinds(text, spelling=BR, allow=frozenset()):
    return [(i["kind"], i["text"]) for i in proofread(text, spelling, allow)]


class TestSpelling(unittest.TestCase):
    def test_shape(self):
        out = proofread("We recieve data", BR)
        self.assertEqual(len(out), 1)
        self.assertEqual(set(out[0]), {"kind", "text", "message"})
        self.assertIn("receive", out[0]["message"])

    def test_typo(self):
        self.assertEqual(kinds("Please recieve the file"), [("spelling", "recieve")])
        self.assertEqual(kinds("Implmented the service"), [("spelling", "Implmented")])
        self.assertEqual(kinds("Improved the managment layer"), [("spelling", "managment")])

    def test_empty(self):
        self.assertEqual(proofread(""), [])
        self.assertEqual(proofread("   \n "), [])

    def test_tech_terms_accepted(self):
        text = ("Built LangGraph and LangChain RAG agents with MCP on FastAPI, Pydantic, Milvus, "
                "OpenSearch, Pinecone, ChromaDB, PostgreSQL, Redis, JWT, OAuth, RBAC, Jira, Confluence, "
                "Docker, Kubernetes, Azure, AWS, Bedrock, CI/CD, PyTorch, FastSpeech2, SAS7BDAT, "
                "NLP-to-SQL, JQL, APIs, LLMs, Node.js, e.g. gRPC, iOS, 60+ users, 99.9% uptime.")
        self.assertEqual(proofread(text, BR), [])

    def test_inflected_tech_terms(self):
        self.assertEqual(proofread("Refactored and containerised microservices, dockerized the backend", BR), [])

    def test_urls_emails(self):
        self.assertEqual(proofread("See https://github.com/xyzq/abcdefgh or me@qwertyuiop.com", BR), [])

    def test_hyphenated(self):
        self.assertEqual(proofread("end-to-end multi-agent pre-trained agent-to-agent", BR), [])
        self.assertEqual(kinds("a well-known recieve-able thing"), [("spelling", "recieve")])

    def test_proper_nouns_not_flagged(self):
        self.assertEqual(proofread("Worked with Zomato and Infosys in Hyderabad", BR), [])

    def test_possessive_and_contractions(self):
        self.assertEqual(proofread("The team's work doesn't stop; users' data", BR), [])

    def test_allow(self):
        self.assertEqual(len(proofread("Used the Frobnicator tool recieve", BR)), 1)
        self.assertEqual(kinds("recieve", BR, {"recieve"}), [])
        self.assertEqual(kinds("recieve", BR, {"Recieve"}), [])

    def test_markdown_bold(self):
        self.assertEqual(proofread("Cut latency by **60%** using **LangGraph**", BR), [])


class TestVariants(unittest.TestCase):
    def test_british(self):
        self.assertEqual(proofread("token optimisation and organisation", BR), [])
        self.assertEqual(kinds("token optimization"), [("variant", "optimization")])
        out = proofread("token optimization", BR)
        self.assertIn("optimisation", out[0]["message"])
        for us, uk in [("organize", "organise"), ("color", "colour"), ("analyze", "analyse"),
                       ("center", "centre"), ("behavior", "behaviour"), ("labeled", "labelled"),
                       ("defense", "defence"), ("optimizing", "optimising"), ("authorization", "authorisation")]:
            out = proofread("the %s" % us, BR)
            self.assertEqual([i["kind"] for i in out], ["variant"], us)
            self.assertIn(uk, out[0]["message"])

    def test_british_no_false_variants(self):
        ok = "The size of a prize, resize, seize, maize; program, license, catalog, analysis, analyses, exercise"
        self.assertEqual(proofread(ok, BR), [])

    def test_american(self):
        self.assertEqual(proofread("token optimization and organization", US), [])
        self.assertEqual(kinds("token optimisation", US), [("variant", "optimisation")])
        out = proofread("token optimisation", US)
        self.assertIn("optimization", out[0]["message"])
        for uk, us in [("organise", "organize"), ("colour", "color"), ("analyse", "analyze"),
                       ("centre", "center"), ("behaviour", "behavior"), ("labelled", "labeled"),
                       ("defence", "defense")]:
            out = proofread("the %s" % uk, US)
            self.assertEqual([i["kind"] for i in out], ["variant"], uk)
            self.assertIn(us, out[0]["message"])

    def test_american_no_false_variants(self):
        self.assertEqual(proofread("our four hours of exercise, analyses, promise, rise, advertise, cancelled", US), [])

    def test_default_is_british(self):
        self.assertEqual(kinds("optimization"), [("variant", "optimization")])


class TestStructure(unittest.TestCase):
    def test_repeated(self):
        self.assertEqual(kinds("Built the the pipeline"), [("repeated_word", "the the")])
        self.assertEqual(kinds("Built The the pipeline"), [("repeated_word", "The the")])
        self.assertEqual(proofread("It was what it had had to be, and that that works", BR), [])

    def test_not_repeated_across_punct(self):
        self.assertEqual(proofread("Led 5, 5 engineers; very, very fast", BR), [])

    def test_double_space(self):
        self.assertEqual(kinds("Built  pipelines"), [("double_space", "  ")])
        self.assertEqual(proofread("  leading indent ok", BR), [])

    def test_punctuation(self):
        self.assertEqual(kinds("Built APIs , tests"), [("punctuation", " ,")])
        self.assertEqual(kinds("Built APIs ."), [("punctuation", " .")])
        self.assertEqual(kinds("Built APIs,tests"), [("punctuation", ",t")])
        self.assertEqual(kinds("Built APIs,, tests"), [("punctuation", ",,")])
        self.assertEqual(proofread("Used .NET, Node.js, 1,000 users, e.g., Redis... and 3.5x", BR), [])

    def test_order_by_position(self):
        out = proofread("Recieve the the data", BR)
        self.assertEqual([i["kind"] for i in out], ["spelling", "repeated_word"])


class TestRealCV(unittest.TestCase):
    def test_resume_summary(self):
        path = os.path.join(ROOT, "data", "resume.md")
        if not os.path.exists(path):
            self.skipTest("no data/resume.md")
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        try:
            i = next(n for n, l in enumerate(lines) if l.strip().upper().startswith("PROFESSIONAL SUMMARY"))
        except StopIteration:
            self.skipTest("no summary heading")
        summary = " ".join(l for l in lines[i + 1:i + 2])
        self.assertGreater(len(summary), 100)
        self.assertEqual(proofread(summary, BR), [])


if __name__ == "__main__":
    unittest.main()
