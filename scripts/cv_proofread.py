#!/usr/bin/env python3
"""Offline CV proofreader (stdlib only). Precision over recall: a flag blocks the CV.

proofread(text, spelling="British English", allow=frozenset()) -> list of
{"kind": "spelling"|"repeated_word"|"double_space"|"punctuation"|"variant", "text", "message"}.

Spelling is only flagged for a word that is unknown AND one edit away from a known word
(a likely typo). Unknown jargon, names and Titlecase mid-sentence words are left alone.
"""
import functools
import re
import string

DICT_PATH = "/usr/share/dict/american-english"

# Tech / CV jargon that the system dictionary lacks (lowercase).
TECH = set("""
langgraph langchain llamaindex rag mcp llm llms openai anthropic claude gpt gemini fastapi pydantic milvus opensearch
elasticsearch pinecone chromadb weaviate qdrant faiss postgresql postgres mysql sqlite mongodb redis kafka rabbitmq
celery jwt oauth oidc saml rbac ubac abac jira confluence bitbucket github gitlab git nlp sql nosql jql sas sas7bdat
pytorch tensorflow keras sklearn scikit numpy pandas scipy matplotlib jupyter fastspeech2 docker dockerfile kubernetes
k8s helm terraform ansible jenkins azure aws gcp bedrock sagemaker lambda ec2 s3 vertex databricks snowflake bigquery
redshift airflow dbt spark pyspark hadoop hive flink api apis sdk sdks cli ci cd cicd devops mlops llmops dataops
microservice microservices serverless backend backends frontend frontends fullstack middleware async asyncio await
websocket websockets webhook webhooks http https rest restful graphql grpc protobuf json yaml toml xml csv html css
javascript typescript nodejs react nextjs vue angular svelte django flask uvicorn gunicorn nginx linux ubuntu bash
shell python java kotlin golang rust scala ruby php swift jvm sdlc agile scrum kanban jwt sso mfa iam vpc ssl tls
ssh vpn cdn dns tcp udp ip uuid regex regexes config configs repo repos dataset datasets dataframe dataframes
chatbot chatbots copilot prompting embeddings embedding tokenizer tokenization tokenizers tokenize finetune finetuned
finetuning fine-tune reranker reranking rerank retriever retrievers vectorstore pretrained transformer transformers
huggingface ollama vllm onnx cuda gpu gpus cpu cpus tpu llama mistral deepseek langsmith langfuse mlflow wandb
observability telemetry opentelemetry prometheus grafana datadog sentry splunk kibana logstash elk newrelic
auditable orchestrator orchestrators orchestrate orchestrated orchestrating workflow workflows runbook runbooks
dockerized containerize containerized containerise containerised containerization containerisation
refactor refactored refactoring refactors parallelize parallelise parallelized parallelised
deduplicate deduplication dedupe upsert upserts idempotent idempotency stateless stateful namespace namespaces
autoscaling autoscale autoscaler failover rollout rollouts rollback rollbacks hotfix hotfixes
onboarding offboarding stakeholder stakeholders roadmap roadmaps backlog backlogs sprint sprints standup standups
fintech healthtech insurtech saas paas iaas b2b b2c erp crm etl elt ocr asr tts stt cv ui ux qa sre
ml ai genai agentic agentically toolchain toolchains tooling lakehouse datalake pipeline pipelines
monorepo monorepos bugfix bugfixes codebase codebases hyperparameter hyperparameters
benchmarking benchmarked cron crontab sudo systemd localhost incl etc onsite offsite fallback fallbacks infra apify linkedin gmail unmet dist uptime downtime runtime runtimes timeout timeouts
ssr spa pwa jsx tsx npm yarn pnpm webpack vite eslint pytest unittest mypy pylint flake8 black ruff pip pipenv
conda virtualenv venv pypi poetry makefile
nlu nlg ner pos bert roberta gpt3 gpt4 t5 lora qlora rlhf
whisper wav2vec fastapi streamlit gradio flask jinja
healthcare lifecycle roi kpi kpis okr okrs sla slas slo slos
sharepoint outlook slack teams zoom notion figma tableau powerbi looker metabase superset
odoo salesforce servicenow workday sap oracle mulesoft zapier twilio stripe razorpay
iot mqtt opcua plc scada
postgis pgvector pgbouncer
oauth2 openapi swagger postman
llmops guardrails guardrail hallucination hallucinations
anonymization anonymisation pseudonymization pseudonymisation
hipaa gdpr soc2 iso27001 pci
""".split())

# Prefixes that may attach to a known word ("reindex", "multiagent") or stand alone in a hyphenated compound.
PREFIXES = ("re", "pre", "un", "non", "multi", "co", "de", "inter", "intra", "sub", "auto", "cross", "anti",
            "semi", "meta", "micro", "mid", "post", "pro", "self", "over", "under", "out", "ex", "vice", "uni", "bi")
HYPHEN_OK = set(PREFIXES) | {"e", "a", "x", "t", "k", "n", "m", "s", "d", "r", "v", "i"}

SUFFIXES = ("s", "es", "ed", "d", "ing", "er", "ers", "ly", "ize", "ized", "izes", "izing", "ization", "izations",
            "ise", "ised", "ises", "ising", "isation", "isations", "able")

# Words valid in both varieties; never reported as variants.
BOTH_VALID = {"cancelled", "cancelling", "canceled", "canceling", "fulfil", "fulfils", "enrol", "enrols",
              "grey", "learnt", "judgement", "ageing", "artefact", "artefacts", "whilst", "amongst",
              "programme", "catalogue", "dialogue", "theatre", "theatres", "licences", "licence", "practise"}

_OUR = r"(?:colo|favo|hono|labo|neighbo|behavio|humo|rumo|flavo|harbo|endeavo|vapo|savo|odo|armo|rigo|vigo|valo|tumo|clamo|splendo|cando|demeano)"
_OUR_SUF = r"(?:s|ed|ing|al|ally|ful|less|able|ite|ites|ist|ists|ize|izes|ized|izing|ization|ise|ises|ised|ising|isation)?"
_LL = ("label", "model", "travel", "cancel", "signal", "level", "fuel", "channel", "counsel", "tunnel", "marvel",
       "quarrel", "total", "dial", "duel", "panel", "shovel", "swivel", "jewel", "initial", "pencil", "libel")
_LL_SUF = ("ed", "ing", "er", "ers", "ist", "ists")
_ER_RE = {"center": "centre", "centers": "centres", "centered": "centred", "centering": "centring",
          "theater": "theatre", "theaters": "theatres", "fiber": "fibre", "fibers": "fibres",
          "caliber": "calibre", "somber": "sombre", "liter": "litre", "liters": "litres"}
_TABLE = {"aluminum": "aluminium", "skeptic": "sceptic", "skeptics": "sceptics", "skeptical": "sceptical",
          "skepticism": "scepticism", "jewelry": "jewellery", "fulfill": "fulfil", "fulfills": "fulfils",
          "enroll": "enrol", "enrolls": "enrols", "skillful": "skilful", "pretense": "pretence",
          "defense": "defence", "defenses": "defences", "offense": "offence", "offenses": "offences"}
_TABLE_REV = {v: k for k, v in _TABLE.items()}
_ZE_BAD = re.compile(r"(?:re|down|up|over|under|out|cap|right)?(?:s|pr|se|ma|ba|as|bel)$")
_ZE_RE = re.compile(r"^(\w{1,}?)iz(e|es|ed|ing|ation|ations|er|ers|able)$")
_SE_RE = re.compile(r"^(\w{3,}?)is(e|es|ed|ing|ation|ations|er|ers|able)$")
_YZE_RE = re.compile(r"^(\w+?)yz(e|es|ed|ing|er|ers)$")
_YSE_RE = re.compile(r"^(\w+?)ys(e|ed|ing|er|ers)$")


@functools.lru_cache(maxsize=1)
def _dictionary():
    try:
        with open(DICT_PATH, encoding="utf-8", errors="ignore") as f:
            return frozenset(w.strip().lower() for w in f if w.strip())
    except OSError:
        return frozenset()


def _us_to_uk(w):
    """US spelling -> British spelling, or None."""
    if w in _TABLE:
        return _TABLE[w]
    if w in _ER_RE:
        return _ER_RE[w]
    m = re.fullmatch(r"(%s)r(%s)" % (_OUR, _OUR_SUF), w)
    if m:
        return m.group(1) + "ur" + m.group(2)
    for stem in _LL:
        for suf in _LL_SUF:
            if w == stem + suf:
                return stem + "l" + suf
    m = _YZE_RE.match(w)
    if m:
        return m.group(1) + "ys" + m.group(2)
    m = _ZE_RE.match(w)
    if m and not _ZE_BAD.fullmatch(m.group(1)) and w not in ("belize",):
        return m.group(1) + "is" + m.group(2)
    return None


def _uk_to_us(w):
    """British spelling -> US spelling candidate (caller checks the dictionary), or None."""
    if w in _TABLE_REV:
        return _TABLE_REV[w]
    for us, uk in _ER_RE.items():
        if w == uk:
            return us
    m = re.fullmatch(r"(%s)ur(%s)" % (_OUR, _OUR_SUF), w)
    if m:
        return m.group(1) + "r" + m.group(2)
    for stem in _LL:
        for suf in _LL_SUF:
            if w == stem + "l" + suf:
                return stem + suf
    m = _YSE_RE.match(w)
    if m:
        return m.group(1) + "yz" + m.group(2)
    m = _SE_RE.match(w)
    if m:
        return m.group(1) + "iz" + m.group(2)
    return None


def _derived_tech(lw):
    """Inflection of an allowlisted term (refactored, dockerised, Kubernetes-s ...)."""
    for suf in SUFFIXES:
        if lw.endswith(suf) and len(lw) > len(suf) + 2:
            stem = lw[: -len(suf)]
            if stem in TECH or stem + "e" in TECH or (len(stem) > 3 and stem[-1] == stem[-2] and stem[:-1] in TECH):
                return True
    return False


def _inflected(lw, dic):
    """Regular inflection of a dictionary word (the system list lacks many plurals / -ed / -ing forms)."""
    for suf, add in (("ies", "y"), ("es", ""), ("s", ""), ("ed", ""), ("ed", "e"), ("d", ""), ("ing", ""),
                     ("ing", "e"), ("er", ""), ("er", "e"), ("ers", ""), ("ers", "e"), ("ly", ""), ("ily", "y"),
                     ("ation", "ate"), ("ation", "e"), ("ations", "ate"), ("ion", ""), ("ions", ""), ("ment", ""),
                     ("ments", ""), ("ness", ""), ("able", ""), ("able", "e"), ("ity", ""), ("ive", "e")):
        if lw.endswith(suf) and len(lw) - len(suf) >= 3:
            stem = lw[: -len(suf)] + add
            if stem in dic:
                return True
            if len(stem) > 3 and stem[-1] == stem[-2] and stem[:-1] in dic:
                return True
    return False


def _in_dict_or_tech(lw, dic, extra):
    if lw in dic or lw in TECH or lw in extra:
        return True
    if _inflected(lw, dic):
        return True
    if _derived_tech(lw):
        return True
    for p in PREFIXES:
        if lw.startswith(p) and len(lw) - len(p) >= 4:
            rest = lw[len(p):]
            if rest in dic or rest in TECH or _inflected(rest, dic):
                return True
    return False


def _known(lw, dic, extra, british):
    if _in_dict_or_tech(lw, dic, extra):
        return True
    if british:
        c = _uk_to_us(lw)
        return bool(c) and c in dic
    return False


def _edits1(w):
    letters = string.ascii_lowercase
    splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
    out = set()
    for a, b in splits:
        if b:
            out.add(a + b[1:])
        if len(b) > 1:
            out.add(a + b[1] + b[0] + b[2:])
        for c in letters:
            if b:
                out.add(a + c + b[1:])
            out.add(a + c + b)
    out.discard(w)
    return out


def _suggest(lw, dic, extra, british, strict=False):
    """Known words one edit away. strict: only a missing letter or swapped letters (typo, not a different name)."""
    cands = sorted(c for c in _edits1(lw) if len(c) > 1 and _known(c, dic, extra, british)
                   and (not strict or len(c) == len(lw) + 1 or (len(c) == len(lw) and sorted(c) == sorted(lw))))
    return cands[:3]


_URL_RE = re.compile(r"://|@|^www\.|\.(?:com|org|net|io|ai|dev|app|co|in|uk|de|sg|ae|edu|gov|me|xyz|tech)(?:\b|/|$)", re.I)
_STRIP_RE = re.compile(r"^[\W_]+|[\W_]+$")
_SPLIT_RE = re.compile(r"[-‐-―/_&+=|\\]+")
_CAMEL_RE = re.compile(r"[a-z][A-Z]")
_START_STRIP = " \t*_•–—-([\"'“‘"


def _at_sentence_start(text, pos):
    prefix = text[:pos].rstrip(_START_STRIP)
    return prefix == "" or prefix[-1] in ".!?\n"


def _check_part(part, at_start, british, dic, extra):
    """Return (kind, message) or None for one alphabetic word part."""
    p = part.replace("’", "'")
    if len(p) < 2 or any(ch.isdigit() for ch in p) or not p.isascii():
        return None
    low = p.lower()
    if low in extra or low in TECH or low in HYPHEN_OK:
        return None
    if p.isupper() and len(p) <= 6:
        return None
    if re.fullmatch(r"[A-Z]{2,6}s", p) or _CAMEL_RE.search(p) or (p[0].islower() and any(c.isupper() for c in p)):
        return None
    if "'" in low:
        if low in dic:
            return None
        base = re.sub(r"'s?$", "", low)
        if base != low and (base in dic or _in_dict_or_tech(base, dic, extra)):
            return None
        return None  # unknown contraction: do not flag
    if not dic:
        return None
    in_dict = _in_dict_or_tech(low, dic, extra)
    if british:
        if in_dict:
            uk = _us_to_uk(low) if low not in BOTH_VALID else None
            if uk and uk != low:
                return ("variant", "US spelling '%s' in a British English CV: use '%s'" % (p, uk))
            return None
        c = _uk_to_us(low)
        if c and c in dic:
            return None
    else:
        c = _uk_to_us(low)
        if c and c != low and c in dic and low not in BOTH_VALID:
            return ("variant", "British spelling '%s' in an American English CV: use '%s'" % (p, c))
        if in_dict:
            return None
    # unknown word: flag only a likely typo (one edit from a known word)
    titlecase = p[0].isupper() and p[1:].islower()
    if titlecase and not at_start:
        return None
    if not (p.islower() or titlecase or p.isupper()):
        return None
    if len(low) < (7 if titlecase else 4):
        return None
    sug = _suggest(low, dic, extra, british, strict=titlecase)
    if not sug:
        return None
    return ("spelling", "Possible misspelling '%s'. Did you mean: %s?" % (p, ", ".join(sug)))


def _spelling_issues(text, british, extra):
    dic = _dictionary()
    out = []
    for m in re.finditer(r"\S+", text):
        tok = _STRIP_RE.sub("", m.group())
        if not tok or _URL_RE.search(tok):
            continue
        # internal dots (Node.js, e.g., v1.2): keep only long alphabetic pieces
        if "." in tok:
            if tok.lower() in TECH or tok.lower() in extra:
                continue
            pieces = [x for x in tok.split(".") if len(x) > 2]
        else:
            pieces = [tok]
        first = True
        for piece in pieces:
            for sub in _SPLIT_RE.split(piece):
                sub = _STRIP_RE.sub("", sub)
                if not sub:
                    continue
                res = _check_part(sub, first and _at_sentence_start(text, m.start()), british, dic, extra)
                first = False
                if res:
                    out.append((m.start(), res[0], sub, res[1]))
    return out


def proofread(text, spelling="British English", allow=frozenset()):
    """Return a list of {"kind", "text", "message"} issues found in text."""
    if not text or not text.strip():
        return []
    british = "american" not in (spelling or "").lower()
    extra = {a.lower() for a in (allow or ())}
    found = list(_spelling_issues(text, british, extra))

    for m in re.finditer(r"\b([A-Za-z][A-Za-z']+)\*{0,2}\s+\*{0,2}(\1)\b", text, re.I):
        if m.group(1).lower() in ("had", "that"):
            continue
        found.append((m.start(), "repeated_word", m.group(0), "Repeated word '%s'" % m.group(1)))
    for m in re.finditer(r"(?<=\S)  +(?=\S)", text):
        found.append((m.start(), "double_space", m.group(), "Multiple spaces in a row"))
    for m in re.finditer(r"(?<=\w) +[,;.!?:](?=\s|$)", text):
        found.append((m.start(), "punctuation", m.group(), "Space before punctuation"))
    for m in re.finditer(r"(?<=[A-Za-z]),(?=[A-Za-z])", text):
        s = text[max(0, m.start() - 12): m.end() + 12]
        if "://" in s or "@" in s:
            continue
        found.append((m.start(), "punctuation", text[m.start(): m.end() + 1], "Missing space after comma"))
    for m in re.finditer(r"(,,+|;;+)", text):
        found.append((m.start(), "punctuation", m.group(), "Doubled punctuation"))

    found.sort(key=lambda x: x[0])
    seen, result = set(), []
    for _, kind, tx, msg in found:
        key = (kind, tx.lower() if kind in ("spelling", "variant") else tx)
        if key in seen:
            continue
        seen.add(key)
        result.append({"kind": kind, "text": tx, "message": msg})
    return result


if __name__ == "__main__":
    import sys
    spell = "British English"
    args = [a for a in sys.argv[1:] if a != "--american"]
    if "--american" in sys.argv:
        spell = "American English"
    data = " ".join(args) if args else sys.stdin.read()
    for i in proofread(data, spell):
        print("%-14s %-24s %s" % (i["kind"], i["text"], i["message"]))
