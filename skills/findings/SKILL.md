---
name: findings
description: Local per-repository database of findings (bugs, risks, smells), todos (deferred work, CI pipeline follow-ups) and questions for the human, managed with the `findings` command. Use it when you notice a problem you won't fix right now, defer work, investigate a CI pipeline run, have a non-blocking question, when the user asks about open findings/todos/questions/pipelines, and at the end of a task or review to present open questions.
---

# findings – findings, todos and questions per repository

Run `findings`, the console script of the Python package `pyFindings`. Once per session, check
`findings --version`: this skill describes **findings 0.1**. If the command is missing or another version,
tell the user to run `python3 -m pip install -U git+https://github.com/Paebbels/pyFindings.git` and stop.
Data: the nearest `.findings/` folder above the current directory (or `$FINDINGS_DIR`), holding
`repositories.yaml` (prefix index) and one `<repo>.findings.yaml` per repository.
Reference: `findings help` and `findings help COMMAND`. Schemas: `https://Paebbels.GitHub.io/pyFindings/Schemas/` (named in each file's first line).

## Rules

1. **Write only through `findings`.** Never edit the YAML files with Write/Edit/sed/`yq -i`.
   Every write is validated; a rejected write changes nothing.
2. **Read however you like:** `list`, `show`, `open-questions`, `pipelines`, or `yq`/`jq` on the files.
3. **IDs carry the repository:** `VM23` is a finding or todo of the repository with prefix `VM`,
   `VM-Q15` a question. Commands that take an ID need no `--repo`.
4. For commands without an ID (`add-*`, `list`, ...) pass `--repo=NAME|PREFIX` when you work on several
   repositories; otherwise the git working copy around the current directory is used.
5. Unknown repository → ask the user for a prefix (1–6 upper-case letters), then
   `findings init --repo=NAME --prefix=XY`. Work spanning repositories goes to `CrossRepo` (prefix `X`).
6. Pass Markdown through stdin with a quoted heredoc: `--description-file=- <<'EOF' … EOF`
   (same for `--answer-file`, `--reason-file`, `--comment-file`).
7. Tell the user the ID of every item you create. Never run `renumber` unless the user asks for it.

## Which kind?

| Kind | Use when | Statuses (closed in bold) |
|---|---|---|
| finding `VM23` | you **observed** something: bug, risk, smell, inconsistency, missing test | open, confirmed, in-progress, on-hold, **resolved**, **wont-fix**, **invalid** |
| todo `VM24` | somebody **committed** to doing something later | open, in-progress, blocked, on-hold, **done**, **cancelled** |
| question `VM-Q15` | you need a **decision or information** from a human and can continue without it | open, on-hold, **answered**, **obsolete** |

Findings and todos share one counter. A finding that should be fixed gets a todo: `findings promote VM23`.
Priorities: `low`, `medium` (default), `high`, `urgent`. Items may relate across repositories
(`--related-id=T5`); `related-ids` are kept symmetric.

## Creating items

```bash
findings --repo=pyVHDLModel add-finding --title="Name resolution ignores context items of secondary units" \
   --priority=high --label=bug --location=pyVHDLModel/__init__.py:1840-1875 --description-file=- <<'EOF'
`LinkContextItems` only walks primary units.
EOF
findings promote VM1                                    # -> new todo, linked
findings --repo=X add-todo --title="Apply pyTooling 8.1 to all requirements.txt files" --related-id=T1 --related-id=VM2
```

## Questions: proposals and recommendation

A question must be answerable with one letter. Give context in the description, one proposal per option,
then recommend one:

```bash
Q=$(findings --repo=VM add-question --title="Merge or warn on conflicting context items?" --related-id=VM3 \
      --proposal="Merge silently" --proposal="Merge and warn" --description-file=- <<'EOF'
Context the human needs, in a few lines.
EOF
)
findings add-proposal "$Q" --title="Ask the user" --description="Consequences, effort, risks."   # prints: VM-Q1 C
findings recommend "$Q" B --reason-file=- <<'EOF'
Why B.
EOF
```

Presenting and recording:

1. Before finishing a task, after a review, or when asked "any questions?":
   `findings open-questions --all-repos --not-asked-since=1h` and show the Markdown.
2. Right after presenting: `findings mark-asked VM-Q1 VM-Q4`.
3. When the user answers: `findings answer VM-Q1 --choose=B` and/or `--answer-file=- <<'EOF' their words EOF`.
   Then act on it.
4. No longer relevant: `findings close VM-Q3` (→ obsolete). A better option found later: `add-proposal`,
   or `withdraw-proposal VM-Q1 A` (labels are never reused).
5. Still open with `ask-count` ≥ 3: say that it was asked repeatedly.

## CI pipelines

When you investigate a CI run for a todo or finding, record it:

```bash
findings add-pipeline VM2 --url=https://github.com/OWNER/REPO/actions/runs/123 --result=failure \
   --next-action=retry --comment-file=- <<'EOF'
Job *Unit tests (macOS, 3.15)* never started: no runner available. Not caused by this change.
EOF
findings update-pipeline VM2 --url=... --result=success --next-action=none   # after the retry
findings pipelines --all-repos --next-action=retry                          # everything to retry
```

Results: `pending running success failure cancelled skipped timed-out`.
Next actions: `retry` (flaky/infrastructure), `fix` (our code or CI config), `wait-for-release`
(needs an upstream release; name it in the comment and set the todo to `blocked`), `none`.

## Reading

```bash
findings --repo=VM list                         # open items, by priority
findings list --all-repos --min-priority=high
findings --repo=VM list-todos --label=ci --format=md
findings show VM2 VM-Q1 --format=md             # also explains IDs changed by 'renumber'
findings stats --all-repos
findings validate --all-repos                   # integrity check (alias: verify)

DB=$(findings --repo=VM path)
yq '.todos[] | select(.status == "blocked") | .id + " " + .title' "$DB"
```
