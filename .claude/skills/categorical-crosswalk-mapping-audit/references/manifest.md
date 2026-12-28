# Manifest contract

UTF-8 JSON object, exact keys:

- `source_labels`, `target_labels`: nonempty arrays of unique literal strings (maximum 10,000 per list).
- `claims`: array of zero to 50,000 objects with exactly `source` and `target` string keys.
- `cardinality`: exactly `"one-to-one"` or `"many-to-one"`. Each declared source requires exactly one known target in both cases; one-to-one additionally forbids multiple declared sources mapping to the same known target.
- `require_target_coverage`: true or false. If true, every declared target must appear in at least one known source-target pair.

Labels are 1–256 code points, case-sensitive; leading/trailing whitespace, ASCII/C1 controls and surrogate code points are rejected. No numeric values, duplicate object keys, unexpected keys or implicit type conversions are allowed. Inputs are capped at 1 MiB; POSIX regular-file reads only. The helper compares file metadata before/open/after/final read, checks byte count, refuses leaf symlinks and avoids blocking on FIFOs. It is not a filesystem sandbox or protection against a privileged adversary changing ancestors or forging metadata. Use an authorized, stable local path.

An unknown claim cannot contribute to coverage or known-pair cardinality. A row may be listed under both unknown-source and unknown-target findings. Repetition of an identical claim is a duplicate even if its labels are unknown. A source with only unknown target claims is missing a valid mapping. A source mapped to two known targets is ambiguous regardless of policy. Coverage separately counts distinct known pairs, covered sources/targets and uncovered targets even when the overall audit fails.

Output contains coverage, findings and status. Exit 0: pass. Exit 1: findings. Exit 2: malformed/unstable source or invalid schema. Do not interpret exit 2 as an audit result.
