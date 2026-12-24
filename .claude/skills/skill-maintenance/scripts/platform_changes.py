#!/usr/bin/env python3
"""Report new Claude models and Claude Code versions for skill-maintenance Platform mode.

Usage:
  python3 platform_changes.py [--out FILE]   report changes since the baseline
  python3 platform_changes.py --save         record the current state as the baseline

Reads the models and Claude Code version this monorepo's sessions actually ran
on from their transcripts (`claude --version` reports the separate terminal
CLI, not the version bundled with the desktop app). When the version moved,
--out gets the changelog entries between the baseline and the version in use.
--save merges into ../state.json and keeps its other keys.
"""
import argparse, glob, json, os, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "..", "state.json")
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
SLUG = ROOT.replace("/", "-").replace(".", "-")
PROJECTS = os.path.expanduser("~/.claude/projects")
CHANGELOG = "https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md"
DAYS = 30


def ver(s):
    return tuple(int(n) for n in re.findall(r"\d+", s))


def in_use():
    """Models used, and the newest Claude Code version, in the last DAYS days."""
    models, versions = set(), set()
    for f in glob.glob(os.path.join(PROJECTS, SLUG + "*", "*.jsonl")):
        if os.path.getmtime(f) < time.time() - DAYS * 86400:
            continue
        for line in open(f, errors="replace"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("version"):
                versions.add(o["version"])
            msg = o.get("message")
            model = msg.get("model") if isinstance(msg, dict) else None
            if model and not model.startswith("<"):
                models.add(model)
    return models, max(versions, key=ver, default=None)


def changelog_between(old, new):
    with urllib.request.urlopen(CHANGELOG, timeout=30) as r:
        text = r.read().decode("utf-8", "replace")
    changed, fixed = [], []
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        v = ver(head)
        if not v or not (ver(old) < v <= ver(new)):
            continue
        for line in body.splitlines():
            if not line.startswith("- ") or line.startswith("- Bug fixes and"):
                continue
            is_fix = re.match(r"- (?:[^:]{1,30}: )?Fixed\b", line)
            (fixed if is_fix else changed).append(f"- [{head.strip()}] {line[2:]}")
    return changed, fixed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    base = state.get("platform") or {}
    known, old = set(base.get("models", [])), base.get("claudeCode")
    models, new = in_use()
    if not new:
        sys.exit(f"no transcripts from the last {DAYS} days under {PROJECTS}/{SLUG}*")

    if a.save:
        newest = max([v for v in (old, new) if v], key=ver)
        state["platform"] = {"claudeCode": newest, "models": sorted(known | models)}
        with open(STATE, "w") as f:
            f.write(json.dumps(state) + "\n")
        print("saved", state["platform"])
        return

    if not base:
        print("no baseline: treat every model below as new, and review all skills")
    added = sorted(models - known)
    print("New models:", ", ".join(added) or "none")
    if old and ver(new) <= ver(old):
        print(f"Claude Code: {new}, unchanged")
        return
    print(f"Claude Code: {old or '(no baseline)'} -> {new}")
    if not old or not a.out:
        return
    changed, fixed = changelog_between(old, new)
    with open(a.out, "w") as f:
        f.write(f"# Claude Code changes, after {old} up to {new}\n\n## Added, changed, removed\n\n"
                + "\n".join(changed) + "\n\n## Fixed\n\n" + "\n".join(fixed) + "\n")
    print(f"wrote {a.out}: {len(changed)} changes, {len(fixed)} fixes")


main()
