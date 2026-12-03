#!/usr/bin/env python3
"""
pool.py — read many company career feeds at the same time, politely.

Shared by scan_careers.py (daily) and sort_registry.py (nightly sort).

- A thread pool (the work waits on the network, so threads are fine on a small server).
- A limit per hiring-system host, so we never hit one system too hard.
- If a host answers 429 / 503, its limit is halved and it waits before the next call.
- A time budget: when it's used up, no new work starts; finished results are kept.

Usage:
    p = Pool(workers=24, budget_s=1200)
    for key, result, error in p.run(items, func, host_of=lambda it: host):
        ...
    p.stats  -> {"done": n, "failed": n, "not_started": n, "budget_hit": bool}

Readers that make HTTP calls should use p.fetch(url, ...) (or pool.limited_fetch) so the per-host
limit and back-off apply to each request, not only to each company.
"""
import os
import threading
import time
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait

import common as C

# hosts shared by thousands of companies (one API host for everyone) get a higher limit
BIG_HOSTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com",
             "recruitee.com", "personio.de", "personio.com", "teamtailor.com")


STRICT_HOSTS = {"workable.com": 1}  # measured 25 Nov 2026: even 2 at a time → 55% HTTP 429
# minimum seconds between two requests to these hosts (on top of the limit)
HOST_GAP = {"workable.com": 2.0, "myworkdayjobs.com": 1.5, "myworkdaysite.com": 1.5}
# these hosts get more tries on 429/503 before a company counts as failed
PATIENT_RETRIES = {"workable.com": 5, "myworkdayjobs.com": 4, "myworkdaysite.com": 4}


def _match(host, table, default=None):
    h = (host or "").lower()
    for b, v in table.items():
        if h == b or h.endswith("." + b):
            return v
    return default


def default_limit(host):
    h = (host or "").lower()
    for b, n in STRICT_HOSTS.items():
        if h == b or h.endswith("." + b):
            return n
    if any(h == b or h.endswith("." + b) for b in BIG_HOSTS):
        return 8
    if "myworkdayjobs.com" in h or "myworkdaysite.com" in h:
        return 2  # Workday answers 429 above ~2 at a time per cluster
    return 2


def host_key(url):
    """Group key for the per-host limit. Workday tenants share one limit per wdN cluster host."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    for b in BIG_HOSTS:  # all boards of a shared ATS count as one host
        if host == b or host.endswith("." + b):
            return b
    return host


class _HostGate:
    def __init__(self, limit, gap=0.0):
        self.limit = max(1, limit)
        self.gap = gap
        self.active = 0
        self.not_before = 0.0
        self.cond = threading.Condition()

    def __enter__(self):
        with self.cond:
            while self.active >= self.limit or time.monotonic() < self.not_before:
                self.cond.wait(timeout=max(0.05, self.not_before - time.monotonic()))
            self.active += 1
            if self.gap:
                self.not_before = max(self.not_before, time.monotonic() + self.gap)
        return self

    def __exit__(self, *exc):
        with self.cond:
            self.active -= 1
            self.cond.notify_all()

    def slow_down(self, wait_s):
        with self.cond:
            self.limit = max(1, self.limit // 2)
            self.not_before = max(self.not_before, time.monotonic() + wait_s)
            self.cond.notify_all()


class Pool:
    def __init__(self, workers=None, budget_s=None, share=1, fetch=None, sleep=time.sleep):
        """workers: threads (env REGISTRY_WORKERS, default 24). budget_s: seconds, None = no limit.
        share: how many processes run at once (e.g. countries in parallel); each host limit is divided by it."""
        self.workers = int(workers or os.environ.get("REGISTRY_WORKERS") or 24)
        self.budget_s = budget_s
        self.share = max(1, int(share or 1))
        self._fetch = fetch or C.http
        self._sleep = sleep
        self._gates = {}
        self._lock = threading.Lock()
        self.stats = {"done": 0, "failed": 0, "not_started": 0, "budget_hit": False}

    def gate(self, key):
        with self._lock:
            g = self._gates.get(key)
            if g is None:
                g = self._gates[key] = _HostGate(max(1, default_limit(key) // self.share),
                                                 _match(key, HOST_GAP, 0.0) * self.share)
            return g

    def fetch(self, url, data=None, headers=None, timeout=20, retries=None):
        """HTTP through the per-host gate. On 429/503: slow that host down and retry."""
        key = host_key(url)
        g = self.gate(key)
        if retries is None:
            retries = _match(key, PATIENT_RETRIES, 2)
        for attempt in range(retries + 1):
            with g:
                try:
                    return self._fetch(url, data=data, headers=headers, timeout=timeout)
                except urllib.error.HTTPError as e:
                    if e.code not in (429, 503) or attempt == retries:
                        raise
                    ra = e.headers.get("Retry-After") if e.headers else None
                    wait_s = int(ra) if ra and ra.isdigit() else 5 * (attempt + 1) * (2 if g.gap else 1)
            g.slow_down(wait_s)

    def run(self, items, func, key=lambda it: it):
        """Run func(item) for each item in parallel. Yields (key(item), result, error) as each finishes.
        Stops starting new items when the time budget is used up."""
        start = time.monotonic()
        items = list(items)
        pending = {}
        idx = 0
        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            while idx < len(items) or pending:
                over = self.budget_s is not None and time.monotonic() - start >= self.budget_s
                while not over and idx < len(items) and len(pending) < self.workers * 2:
                    it = items[idx]
                    idx += 1
                    pending[ex.submit(func, it)] = it
                if over and idx < len(items):
                    self.stats["budget_hit"] = True
                    self.stats["not_started"] += len(items) - idx
                    idx = len(items)
                if not pending:
                    break
                timeout = None
                if self.budget_s is not None:
                    timeout = max(0.05, self.budget_s - (time.monotonic() - start))
                done, _ = wait(list(pending), timeout=timeout, return_when=FIRST_COMPLETED)
                for f in done:
                    it = pending.pop(f)
                    err = f.exception()
                    if err is None:
                        self.stats["done"] += 1
                        yield key(it), f.result(), None
                    else:
                        self.stats["failed"] += 1
                        yield key(it), None, err
