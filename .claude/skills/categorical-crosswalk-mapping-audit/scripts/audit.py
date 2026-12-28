#!/usr/bin/env python3
"""Strict read-only explicit categorical crosswalk audit (Python 3.10+, POSIX)."""
import argparse
from collections import Counter, defaultdict
import json
import os
import stat
import sys

MAX_BYTES = 1_048_576
MAX_LABELS = 10_000
MAX_CLAIMS = 50_000
MAX_LABEL_CHARS = 256

class Invalid(ValueError):
    """Invalid input or unstable source."""

def fingerprint(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

def read_stable(path):
    # This guards ordinary replacement/modification, not malicious ancestor races.
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_NONBLOCK"):
        raise Invalid("POSIX O_NOFOLLOW and O_NONBLOCK required")
    pre = os.lstat(path)
    if not stat.S_ISREG(pre.st_mode) or pre.st_size > MAX_BYTES:
        raise Invalid("input must be a bounded regular file (no symlink)")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if fingerprint(pre) != fingerprint(opened) or not stat.S_ISREG(opened.st_mode):
            raise Invalid("input changed before opening")
        parts = []
        total = 0
        while total <= MAX_BYTES:
            block = os.read(fd, min(65536, MAX_BYTES + 1 - total))
            if not block:
                break
            parts.append(block)
            total += len(block)
        post = os.fstat(fd)
        final = os.lstat(path)
        if total > MAX_BYTES or total != opened.st_size or not (
            fingerprint(pre) == fingerprint(post) == fingerprint(final)
        ):
            raise Invalid("input changed during reading or exceeded limit")
        return b"".join(parts)
    finally:
        os.close(fd)

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("duplicate JSON key")
        result[key] = value
    return result

def reject_number(_):
    raise Invalid("JSON numeric values are not permitted")

def parse(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_int=reject_number, parse_float=reject_number,
                          parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Invalid("invalid UTF-8 JSON or nesting") from exc

def exact_keys(obj, keys, context):
    if type(obj) is not dict or set(obj) != set(keys):
        raise Invalid(f"{context}: expected exact keys {sorted(keys)}")

def label(value, context):
    if (type(value) is not str or not 1 <= len(value) <= MAX_LABEL_CHARS
        or value != value.strip()
        or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise Invalid(f"{context}: expected nonempty bounded label without edge whitespace/control characters")
    return value

def labels(value, context):
    if type(value) is not list or not 1 <= len(value) <= MAX_LABELS:
        raise Invalid(f"{context}: expected nonempty bounded array")
    result = [label(v, context) for v in value]
    if len(set(result)) != len(result):
        raise Invalid(f"{context}: duplicate declared label")
    return set(result)

def audit(obj):
    exact_keys(obj, ("source_labels", "target_labels", "claims", "cardinality", "require_target_coverage"), "root")
    sources = labels(obj["source_labels"], "source_labels")
    targets = labels(obj["target_labels"], "target_labels")
    policy = obj["cardinality"]
    if type(policy) is not str or policy not in ("one-to-one", "many-to-one"):
        raise Invalid("cardinality must be one-to-one or many-to-one")
    required = obj["require_target_coverage"]
    if type(required) is not bool:
        raise Invalid("require_target_coverage must be a boolean")
    if type(obj["claims"]) is not list or len(obj["claims"]) > MAX_CLAIMS:
        raise Invalid("claims must be a bounded array")
    counts = Counter()
    unknown_source = set()
    unknown_target = set()
    forward = defaultdict(set)
    reverse = defaultdict(set)
    valid_rows = 0
    for i, claim in enumerate(obj["claims"]):
        exact_keys(claim, ("source", "target"), f"claim {i}")
        s = label(claim["source"], f"claim {i} source")
        t = label(claim["target"], f"claim {i} target")
        counts[s,t] += 1
        if s not in sources:
            unknown_source.add((s,t))
        if t not in targets:
            unknown_target.add((s,t))
        if s in sources and t in targets:
            valid_rows += 1
            forward[s].add(t)
            reverse[t].add(s)
    def rows(pairs):
        return [{"source": s, "target": t} for s,t in sorted(pairs)]
    duplicates = [{"source":s,"target":t,"count":n}
                  for (s,t),n in sorted(counts.items()) if n>1]
    missing = sorted(sources - forward.keys())
    uncovered = sorted(targets - reverse.keys())
    ambiguous = [{"source":s,"targets":sorted(ts)} for s,ts in sorted(forward.items()) if len(ts)>1]
    collisions = [{"target":t,"sources":sorted(ss)} for t,ss in sorted(reverse.items())
                  if len(ss)>1 and policy=="one-to-one"]
    findings = {
        "unknown_source_claims": rows(unknown_source),
        "unknown_target_claims": rows(unknown_target),
        "duplicate_claims": duplicates,
        "missing_sources": missing,
        "ambiguous_sources": ambiguous,
        "one_to_one_collisions": collisions,
        "required_uncovered_targets": uncovered if required else [],
    }
    return {"status": "fail" if any(findings.values()) else "pass",
            "cardinality":policy, "require_target_coverage":required,
            "coverage": {
                "declared_sources":len(sources), "declared_targets":len(targets),
                "total_claim_rows":len(obj["claims"]), "valid_claim_rows":valid_rows,
                "distinct_valid_pairs":sum(len(ts) for ts in forward.values()),
                "covered_sources":len(forward), "covered_targets":len(reverse),
                "uncovered_targets":uncovered,
            }, "findings":findings}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    args = parser.parse_args()
    try:
        result = audit(parse(read_stable(args.manifest)))
    except (Invalid, OSError) as exc:
        print(json.dumps({"status":"invalid", "error":str(exc)}, ensure_ascii=True))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True))
    return 0 if result["status"] == "pass" else 1

if __name__ == "__main__":
    sys.exit(main())
