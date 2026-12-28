---
name: categorical-crosswalk-mapping-audit
description: Audit an explicit finite categorical source-to-target mapping against declared one-to-one or many-to-one rules and optional target coverage. Use for taxonomy or codebook crosswalk completeness, duplicate claims, unknown labels, ambiguity and cardinality conflicts. Does not infer mappings or semantic similarity.
---

# Categorical crosswalk mapping audit

1. Establish the exact declared source and target labels, the mapping claims, cardinality policy and target-coverage requirement from user-authorized evidence. If a policy or mapping is missing, ask for it; do not create a guessed association.
2. Read [the manifest contract](references/manifest.md), then prepare a bounded JSON manifest using explicit claims alone. Keep original data unchanged. Treat labels as case-sensitive literal strings; never normalize or merge them silently.
3. Run the local helper, for example `python3 scripts/audit.py examples/pass.json` from this skill's directory. It reads one regular file only and prints JSON. Use exit status 0 for a consistent manifest, 1 for audit findings, 2 for invalid input. Never interpret malformed evidence as an empty or passing crosswalk.
4. Report uncovered source labels, unknown labels, duplicate rows, source ambiguity, one-to-one target collisions, and uncovered targets separately. Coverage counts are observed valid pairs, not proof that the overall mapping passes.
5. If any issue exists, show the exact offending claims and identify the missing evidence or policy. Do not rewrite the user's crosswalk or choose a preferred target automatically.

This is a structural consistency test, not semantic equivalence, ontology alignment, fuzzy matching or proof of correct meaning. A structurally passing set of claims can still be substantively wrong.
