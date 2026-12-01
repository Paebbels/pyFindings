---
name: findings
description: Local per-repository database of findings (bugs, risks, smells), todos (deferred work, CI pipeline follow-ups), questions for the human and rollouts (one change applied to several repositories), managed with the `findings` command. Use it when you notice a problem you won't fix right now, defer work, investigate a CI pipeline run, roll a change out to several repositories, have a non-blocking question, when the user asks about open findings/todos/questions/rollouts/pipelines, and at the end of a task or review to present open questions.
---

# findings – findings, todos, questions and rollouts per repository

Run `findings`, the console script of the Python package `pyFindings`. Once per session, run `findings version`:
this skill describes **findings 0.1** (the line `Version:       v0.1.x`). If the command is missing or has another
version, tell the user to run `python3 -m pip install -U git+https://github.com/Paebbels/pyFindings.git` and stop.
Data: the nearest `.findings/` folder above the current directory (or `$FINDINGS_DIR`), holding
`repositories.yaml` (prefix index and labels) and one `<repo>.findings.yaml` per repository.
Reference: `findings help` and `findings help COMMAND`. Schemas: `https://Paebbels.GitHub.io/pyFindings/Schemas/`
(named in each file's first line).

## Rules

1. **Write only through `findings`.** Never edit the YAML files with Write/Edit/sed/`yq -i`.
   Every write is validated; a rejected write changes nothing.
2. **Read however you like:** `list`, `show`, `open-questions`, `pipelines`, `rollouts`, or `jq` on
   `--format=json` output (`yq`/`jq` on the files works too).
3. **IDs carry the repository:** `VM23` is a finding or todo of the repository with prefix `VM`, `VM-Q15` a
   question, `X-R3` a rollout. Commands that take an ID need no `--repo`.
4. For commands without an ID (`add-*`, `list`, ...) pass `--repo=NAME|PREFIX` when you work on several
   repositories; otherwise the git working copy around the current directory is used.
5. Unknown repository → ask the user for a prefix (1–6 upper-case letters), then
   `findings init --repo=NAME --prefix=XY`. Work spanning repositories goes to `CrossRepo` (prefix `X`).
6. Pass Markdown through stdin with a quoted heredoc: `--description-file=- <<'EOF' … EOF`
   (same for `--answer-file`, `--reason-file`, `--comment-file`).
7. Use only declared labels (`findings labels`). A missing one: ask the user, then
   `findings add-label NAME --description="What it is for."`.
8. Tell the user the ID of every item you create. Never run `renumber` unless the user asks for it.
9. Exit codes: `0` ok, `1` error (message and notes on stderr; nothing was written), `2` usage error,
   `141` output cut by a closed pipe (`| head`), `255` `validate`/`doctor` found problems.

## Which kind?

| Kind              | Use when                                                                        | Statuses (closed in bold)                                                      |
|-------------------|---------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| finding `VM23`    | you **observed** something: bug, risk, smell, inconsistency, missing test       | open, confirmed, in-progress, on-hold, **resolved**, **wont-fix**, **invalid** |
| todo `VM24`       | somebody **committed** to doing something later                                 | open, in-progress, blocked, on-hold, **done**, **cancelled**                   |
| question `VM-Q15` | you need a **decision or information** from a human and can continue without it | open, on-hold, **answered**, **obsolete**                                      |
| rollout `X-R3`    | one **change goes into several repositories**, tracked per repository           | not-started, ongoing, paused, **finished**                                     |

Findings and todos share one counter. A finding that should be fixed gets a todo: `findings promote VM23`.
Priorities: `low`, `medium` (default), `high`, `urgent`. Effort (findings, todos, rollouts): `xs` (an hour),
`s` (half a day), `m` (two days), `l` (a week), `xl` (more). Items may relate across repositories
(`--related-id=T5`); `related-ids` are kept symmetric.

## Creating items

```bash
findings --repo=pyVHDLModel add-finding --title="Name resolution ignores context items of secondary units" \
   --priority=high --effort=m --label=bug-fix --location=pyVHDLModel/__init__.py:1840-1875 --description-file=- <<'EOF'
`LinkContextItems` only walks primary units.
EOF
findings promote VM1                                    # -> new todo, linked
```

A location without `@commit` is pinned to the commit checked out in the repository's working copy, so its line
numbers stay meaningful after merges.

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

## Rollouts: one change, several repositories

```bash
R=$(findings --repo=X add-rollout --title="Use pyTooling/Actions r10" --effort=m --target=T --target=VM --target=OS)
findings update-target "$R" T --branch=claude/actions-r10 --pr=https://github.com/pyTooling/pyTooling/pull/41
findings update-target "$R" T --pipeline=https://github.com/pyTooling/pyTooling/actions/runs/7 --result=success
findings update-target "$R" T --state=pr-merged          # prints: X-R1 ongoing 1/3
findings update-target "$R" OS --state=on-hold --comment="Waits for the OSVVM 2026.12 release."
findings rollouts --all-repos                           # status, merged/total, repositories still to do
```

| State        | Meaning                                             |
|--------------|-----------------------------------------------------|
| `pending`    | not worked on yet                                   |
| `on-hold`    | parked on purpose; say why in `--comment`           |
| `pr-created` | a pull request waits for its merge (`--pr` sets it) |
| `pr-merged`  | merged: done in this repository                     |

The rollout's status follows: `ongoing` when the first repository leaves `pending`, `finished` when all are merged.
Set `paused` with `findings set-status X-R1 paused`. Add or remove repositories with `add-target` / `remove-target`.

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
findings list --all-repos --format=json | jq -r '.[] | select(.effort == "xs") | .id'
findings stats --all-repos
findings validate --all-repos                   # integrity check (alias: verify)
```
