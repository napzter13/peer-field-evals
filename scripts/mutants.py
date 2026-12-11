#!/usr/bin/env python3
"""Break the guards one at a time and check that a test notices.

Each mutant is one replacement in a fresh copy of the repo. It is killed only if pytest
exits 1 (tests ran, some failed). Any other code means the mutant proved nothing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
G, C, S, A, M, L, K, X, H = ("peer_field_evals/guard.py", "peer_field_evals/compare.py", "peer_field_evals/scorer.py",
                       "peer_field_evals/answers.py", "peer_field_evals/__main__.py",
                       "scripts/leak_check.py", "scripts/collect_local.py", "scripts/export_public.py",
                             ".githooks/pre-push")
MUTANTS = [
    # the copy guard
    (G, 'elif same_model(run.models[m], ours):', 'elif False:'),
    (G, 'if run.models[m] == UNKNOWN:', 'if False:'),
    (G, 'if ours == UNKNOWN:', 'if False:'),
    (G, 'or bootstrap(gaps)[0] <= limits.copy_tolerance', ''),
    (G, 'or bootstrap(gaps)[0] <= limits.copy_tolerance', 'or fmean(gaps) <= limits.copy_tolerance'),
    (G, 'or bootstrap(gaps)[0] <= limits.copy_tolerance', 'or guard.member_agreement[m] >= 0.8'),
    (G, 'refuse("NO_SELF_BASELINE", ', '(lambda *a: None)("NO_SELF_BASELINE", '),
    (G, 'if len(copies) > limits.max_copy_share * len(heard):', 'if False:'),
    (G, 'if len(copies) > limits.max_copy_share * len(heard):', 'if len(copies) >= limits.max_copy_share * len(heard):'),
    (G, 'limits.max_copy_share * len(heard)', 'limits.max_copy_share * len(members)'),
    (G, 'if len(guard.silent) > limits.max_silent_share * len(members):', 'if False:'),
    (G, 'if len(usable) < enough:', 'if False:'),
    (G, 'if run.get(m, i)}', 'if run.get(m, i) is not None}'),
    (G, 'if i in member and i in usable]', 'if i in member]'),
    (G, 'len(gaps) < limits.min_items', 'len(gaps) < 1'),
    (G, 'if guard.self_agreement >= limits.max_self_agreement:', 'if False:'),
    (G, 'if not own_gaps or bootstrap(own_gaps)[0] > limits.copy_tolerance:', 'if False:'),
    (G, 'if len(voices) < limits.min_independent:', 'if False:'),
    (G, 'voices = {tuple(tuple(run.get(m, i) or ()) for i in run.posts) for m', 'voices = {m for m'),
    (G, 'if len(result.items) < limits.min_items:', 'if False:'),
    (G, 'if len(result.unread) > limits.max_unread_share * len(run.posts):', 'if False:'),
    (G, 'if candidate in members or set(resamples) & set(members):', 'if set(resamples) & set(members):'),
    (G, 'if candidate in members or set(resamples) & set(members):', 'if candidate in members:'),
    (G, 'if any(not same_model(run.models[r], run.models[candidate]) for r in resamples):', 'if False:'),
    (G, 'if guard.refusals or result.low is None or result.high is None:', 'if result.low is None or result.high is None:'),
    (G, 'if result.low >= -limits.margin:', 'if result.high >= -limits.margin:'),
    (G, 'if result.high < -limits.margin:', 'if result.low < -limits.margin:'),
    (M, '"REFUSED": 12', '"REFUSED": 0'),
    (M, '"BELOW": 10', '"BELOW": 0'),
    (M, '"INCONCLUSIVE": 11', '"INCONCLUSIVE": 0'),
    (M, 'word = verdict(result, guard, limits)', 'word = verdict(result, guard)'),
    (M, 'lines.append("  The scores above are not evidence', 'pass; str("  The scores above are not evidence'),
    # the comparison
    (C, 'if mine is None or len(read) < 2:', 'if mine is None or len(read) < 1:'),
    (C, 'run.get(candidate, item)\n', 'run.get(candidate, item) or []\n'),
    (C, 'read = {m: a for m, a in answers.items() if a is not None}', 'read = {m: a or [] for m, a in answers.items()}'),
    (C, 'if m != member]', ']'),
    (C, 'ours.append(scorer.score(mine, rest,', 'ours.append(scorer.score(mine, list(read.values()),'),
    # input and scorer
    (A, '(row.get("model") or UNKNOWN)', '(row.get("model") or "declared")'),
    (A, 'None if status == "unread" else tags', 'tags'),
    (A, 'if (status == "ok") != bool(tags):', 'if False:'),
    (A, 'if item in mine:', 'if False:'),
    (A, 'if run.models.setdefault(source, model) != model:', 'if run.models.setdefault(source, model) is None:'),
    (A, 'if not hits:', 'if False:'),
    (S, 'if not others:', 'if False:'),
    (S, '[: self.expected]', ''),
    (S, 'for t in mine) / self.expected\n        pairs', 'for t in mine) / max(1, len(mine))\n        pairs'),
    # the collector
    (K, 'if fallbacks != "0":', 'if fallbacks == "1":'),
    (K, '        check_local(reply.headers)\n', ''),
    (K, 'if cost is None or float(cost) != 0:', 'if cost is None:'),
    (K, 'if cost is None or float(cost) != 0:', 'if cost is not None and float(cost) != 0:'),
    (K, 'class NotLocal(RuntimeError)', 'class NotLocal(ValueError)'),
    (K, 'return {"status": "unread",', 'return {"status": "empty",'),
    (K, '"error": type(exc).__name__', '"error": str(exc)'),
    # the export and the push hook
    (X, 'if dest.exists():', 'if False:'),
    (X, 'if dest.resolve().is_relative_to(repo.resolve()):', 'if False:'),
    (X, 'if git(repo, "status", "--porcelain"):', 'if False:'),
    (X, 'if leak_check.main(["--repo", str(dest), "--terms", str(terms)]) != 0:', 'if False:'),
    (X, 'if leak_check.main(["--repo", str(dest), "--terms", str(terms)]) != 0:',
     'if leak_check.main(["--repo", str(dest), "--terms", str(terms)]) == 1:'),
    (X, '        shutil.rmtree(dest)\n', ''),
    (X, 'git(dest, "config", "user.name", leak_check.NAME)', 'git(dest, "config", "user.name", "Somebody")'),
    (H, '= PRIVATE ]', '!= PUBLIC ]'),
    (H, '[ "$code" -eq 3 ] &&', '[ "$code" -ne 0 ] &&'),
    (L, ': private term") for sha', ':") for sha'),
    (L, 'found, known = set_aside(found, accepted)', 'found, known = [], found'),
    (L, 'any(f.startswith(f"commit {sha[:12]}: private', 'any("private term" in f or f.startswith(f"commit {sha[:12]}: private'),
    (L, '        return 3\n', '        return 0\n'),
    # the leak check
    (L, 'if (author, author_mail) != (NAME, EMAIL):', 'if author != NAME:'),
    (L, 'if (author, author_mail) != (NAME, EMAIL):', 'if author_mail != EMAIL:'),
    (L, 'if (committer, committer_mail) != (NAME, EMAIL):', 'if committer != NAME:'),
    (L, 'if (committer, committer_mail) != (NAME, EMAIL):', 'if committer_mail != EMAIL:'),
    (L, '%H%x00%an%x00%ae', '%H%x00%aN%x00%aE'),
    (L, 'git(repo, "log", "--all", "--format=%H', 'git(repo, "log", "--format=%H'),
    (L, '"log", "--all", "-m",', '"log", "-1", "-m",'),
    (L, '("-p", "--text", ', '("-p", '),
    (L, '"--all", "-m", ', '"--all", '),
    (L, '--format=commit %H%n%B%n', '--format=commit %H%n'),
    (L, 'if (tagger or mail) and', 'if False and'),
    (L, 'for line in [name, *contents.split("\\n")]:', 'for line in []:'),
    (L, 'found += [f"file name {name}: {hit}" for hit in rules_hit(name, terms)]', 'pass'),
    (L, 'if "\\0" in text or', 'if'),
    (L, 'steps += [lambda: scan_staged(args.repo, terms), ', 'steps += ['),
    (L, '(?!\\.?\\d)', '(?![\\d.])'),
    (L, 'data = os.fsencode(os.readlink(path))', 'continue'),
    (L, '!= b"false":', '== b"maybe":'),
    (L, 'line[1:] if line[:1] in "+-" else line', 'line'),
    (L, ' if not line.startswith(b"-")), "staged"', '), "staged"'),
    (L, 'if not line.startswith(b"-")), "staged"', 'if not line.startswith(b"+")), "staged"'),
    (L, 'if not people:', 'if False:'),
    (L, 'if not words:', 'if False:'),
    (L, 'if any(len(w) < 3 for w in words):', 'if False:'),
    (L, 'if path.resolve().is_relative_to(repo.resolve()):', 'if False:'),
    (L, 'raise NotChecked("private terms: no readable list") from None', 'return []'),
    (L, 'if done.returncode:', 'if False:'),
    (L, '        return 2\n', '        return 0\n'),
    (L, 'if not ident.startswith(', 'if False and ident.startswith('),
    (L, 'if any(m.group() != EMAIL for m in', 'if any(False for m in'),
    (L, 'not in URL_HOSTS for m in', 'in () for m in'),
    (L, 'for rx in (IP4_RE, IP6_RE)', 'for rx in (IP6_RE,)'),
    (L, 'for rx in (IP4_RE, IP6_RE)', 'for rx in (IP4_RE,)'),
    (L, 'if pattern.search(text)]\n    return hits', 'if False]\n    return hits'),
]


def rule_mutants() -> list[tuple[str, str, str]]:
    """Switch each leak rule off in turn."""
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.dont_write_bytecode = True
    import leak_check
    return [(L, f'for name, pattern in COMPILED.items() if', f'for name, pattern in COMPILED.items() if name != {r!r} and')
            for r in leak_check.RULES]


def pytest_in(copy: Path) -> int:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
                          cwd=copy, env=env, capture_output=True).returncode


def main() -> int:
    bad = 0
    mutants = [(None, "", "")] + MUTANTS + rule_mutants()
    for file, old, new in mutants:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "repo"
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache"))
            if file is None:
                if pytest_in(copy) != 0:
                    print("the tests fail before anything is broken")
                    return 1
                continue
            target = copy / file
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                print(f"BAD MUTANT  {file}: found {text.count(old)} times: {old}")
                bad += 1
                continue
            target.write_text(text.replace(old, new), encoding="utf-8")
            code = pytest_in(copy)
            if code != 1:
                print(f"{'SURVIVED' if code == 0 else f'PROVED NOTHING (pytest exit {code})'}  {file}: {old}  ->  {new}")
                bad += 1
    total = len(mutants) - 1
    print(f"{total - bad} of {total} mutants killed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
