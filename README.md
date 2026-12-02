# pyFindings

Manage findings, todos and questions raised by AI agents.

AI agents like Claude Code notice more than they can act on in one task: a bug next to the code they change, work to
do later, a design decision they need from a human. `findings` gives them, and the humans working with them, a small
local database for exactly that - one YAML file per git repository, readable and queryable with any YAML tool.

* **Findings** record what *is*: bugs, risks, smells, inconsistencies.
* **Todos** record what somebody *committed to do*, including the CI pipeline runs investigated for it.
* **Questions** record what a human has to decide, with proposals and a recommendation, so a question skipped in a
  review is asked again instead of being lost.

IDs carry the repository: `VM23` is a finding or todo of the repository with prefix `VM`, `VM-Q15` a question.
Items relate to each other across repositories.


## Installation

Two parts: the Python package provides the program `findings`, the Claude Code plugin teaches Claude to use it.

```bash
python3 -m pip install git+https://github.com/Paebbels/pyFindings.git    # Python 3.15; registers the 'findings' command
```

In a Claude Code session:

```
/plugin install findings --marketplace Paebbels/pyFindings
```

The plugin contains only the `findings` skill; it expects the `findings` command of the same version on `PATH`.


## Usage

```bash
mkdir /work/.findings                                  # data directory, found from any folder below /work
cd /work/pyVHDLModel && findings init --prefix=VM      # register a repository
findings init --repo=CrossRepo --prefix=X              # work spanning several repositories

findings --repo=VM add-finding --title="Name resolution ignores secondary units" --priority=high --label=bug-fix
findings promote VM1                                   # -> VM2, a todo linked to VM1
findings --repo=VM add-question --title="Merge or warn?" --proposal="Merge" --proposal="Warn"
findings recommend VM-Q1 B --reason="Keeps the information."
findings add-pipeline VM2 --url=https://github.com/... --result=failure --next-action=retry --comment="No runner."
findings --repo=X add-rollout --title="Use Actions r10" --target=T --target=VM   # -> X-R1
findings update-target X-R1 T --pr=https://github.com/... --branch=claude/actions-r10

findings list --all-repos                              # open items, highest priority first
findings rollouts --all-repos                          # rollouts with their progress
findings open-questions --all-repos                    # Markdown, ready to present
findings answer VM-Q1 --choose=B
findings renumber VM --dry-run                         # archive closed items, number open ones from 1
findings validate --all-repos
findings help
```

Documentation: https://Paebbels.github.io/pyFindings


## Contributors

* [Patrick Lehmann](https://GitHub.com/Paebbels) (Maintainer)
* [and more...](https://GitHub.com/Paebbels/pyFindings/graphs/contributors)


## License

This Python package (source code) is licensed under [Apache License 2.0](LICENSE.md).  
The accompanying documentation is licensed under [Creative Commons - Attribution 4.0 (CC-BY 4.0)](doc/Doc-License.rst).
