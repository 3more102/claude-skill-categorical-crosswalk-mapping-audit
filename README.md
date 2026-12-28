# Claude Code categorical crosswalk mapping audit

Offline, read-only structural audit for an explicit categorical mapping. It checks declared label coverage, unknown pairs, duplicate claims, source ambiguity and injectivity or many-to-one consistency.

Requires Python 3.10+ and POSIX filesystem support (Linux/macOS/WSL). No third-party Python packages or network calls.

```sh
git clone https://github.com/3more102/claude-skill-categorical-crosswalk-mapping-audit.git
cd claude-skill-categorical-crosswalk-mapping-audit
python3 .claude/skills/categorical-crosswalk-mapping-audit/scripts/audit.py .claude/skills/categorical-crosswalk-mapping-audit/examples/pass.json
python3 -m unittest discover -s tests
```

For Claude Code, open the cloned project in Claude Code or install the skill in a personal skills directory; do not overwrite an existing skill:

```sh
name=categorical-crosswalk-mapping-audit
mkdir -p "$HOME/.claude/skills"
dest="$HOME/.claude/skills/$name"
if [ ! -e "$dest" ] && [ ! -L "$dest" ]; then
  cp -R ".claude/skills/$name" "$dest"
else
  printf '%s\n' "Existing destination; not overwritten: $dest" >&2
fi
```

Then ask Claude Code to audit a declared crosswalk, or invoke `/categorical-crosswalk-mapping-audit`. See [Claude Code skills documentation](https://code.claude.com/docs/en/skills) for discovery and invocation. Original local helper, not a verified live Claude Code invocation. Example labels are synthetic; no inferred mappings or input changes.

## Verification

28 native test methods, including 64 seeded CLI oracle cases, plus 240 independent synthetic crosswalk cases each executed twice. Reproduce exact finding and coverage checks:

```sh
python3 evidence/independent_oracle.py .claude/skills/categorical-crosswalk-mapping-audit/scripts/audit.py
```
