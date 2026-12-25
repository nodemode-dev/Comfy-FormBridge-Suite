import datetime
import os
import shutil
import time

from .common import BridgeError
from .jobs import TERMINAL, all_jobs, forget_job, inputs_in_use
from .safety import INPUT_ID_RE, JOB_ID_RE, bridge_input_root, bridge_output_root


def _tree_size(path):
    count, total = 0, 0
    for dirpath, _, names in os.walk(path, followlinks=False):
        for n in names:
            p = os.path.join(dirpath, n)
            if not os.path.islink(p):
                count += 1
                total += os.path.getsize(p)
    return count, total


def _dirs(root, pattern):
    if not os.path.isdir(root):
        return []
    return [os.path.join(root, n) for n in os.listdir(root) if pattern.match(n) and os.path.isdir(os.path.join(root, n)) and not os.path.islink(os.path.join(root, n))]


def report():
    in_count, in_bytes = 0, 0
    for d in _dirs(bridge_input_root(), INPUT_ID_RE):
        c, b = _tree_size(d)
        in_count += 1
        in_bytes += b
    out_count, out_bytes = 0, 0
    for d in _dirs(os.path.join(bridge_output_root(), "jobs"), JOB_ID_RE):
        c, b = _tree_size(d)
        out_count += c
        out_bytes += b
    return {"inputs": {"count": in_count, "bytes": in_bytes}, "outputs": {"count": out_count, "bytes": out_bytes}, "jobs": len(all_jobs())}


def _remove(path, stats):
    c, b = _tree_size(path)
    shutil.rmtree(path, ignore_errors=True)
    stats["removed_files"] += c
    stats["freed_bytes"] += b


def _finished_at(job):
    try:
        return datetime.datetime.fromisoformat(job["finished"].replace("Z", "+00:00")).timestamp()
    except (KeyError, AttributeError, ValueError):
        return 0.0


def cleanup(body):
    body = body or {}
    hours = body.get("older_than_hours")
    jobs = body.get("jobs")
    if hours is not None and (isinstance(hours, bool) or not isinstance(hours, (int, float)) or hours < 0):
        raise BridgeError("bad_request", "older_than_hours must be a number of hours.")
    if jobs is not None and (not isinstance(jobs, list) or not all(isinstance(j, str) for j in jobs)):
        raise BridgeError("bad_request", "jobs must be a list of job ids.")
    if hours is None and jobs is None:
        hours = 24
    stats = {"removed_files": 0, "freed_bytes": 0}
    known = all_jobs()
    busy = {jid for jid, j in known.items() if j.get("state") not in TERMINAL}
    out_root = os.path.join(bridge_output_root(), "jobs")
    targets = set()
    if jobs:
        targets |= {j for j in jobs if JOB_ID_RE.match(j)}
    cutoff = time.time() - hours * 3600 if hours is not None else None
    if cutoff is not None:
        for d in _dirs(out_root, JOB_ID_RE):
            if os.path.getmtime(d) < cutoff:
                targets.add(os.path.basename(d))
        for jid, j in list(known.items()):
            if j.get("state") in TERMINAL and not os.path.isdir(os.path.join(out_root, jid)) and _finished_at(j) < cutoff:
                targets.add(jid)
        in_use = inputs_in_use()
        for d in _dirs(bridge_input_root(), INPUT_ID_RE):
            if os.path.getmtime(d) < cutoff and os.path.basename(d) not in in_use:
                _remove(d, stats)
        root = bridge_input_root()
        if os.path.isdir(root):
            for n in os.listdir(root):
                p = os.path.join(root, n)
                if n.startswith(".tmp_") and os.path.isdir(p) and not os.path.islink(p) and os.path.getmtime(p) < cutoff:
                    _remove(p, stats)
    for jid in targets:
        if jid in busy:
            continue
        d = os.path.join(out_root, jid)
        if os.path.isdir(d) and not os.path.islink(d):
            _remove(d, stats)
        forget_job(jid)
    return stats
