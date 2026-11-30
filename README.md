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

As a Claude Code plugin, in a Claude Code session:

```
/plugin install findings --marketplace Paebbels/pyFindings
```

Then install the Python packages the program needs (Python 3.15):

```bash
python3 -m pip install -r https://raw.githubusercontent.com/Paebbels/pyFindings/main/requirements.txt
```

While the plugin is enabled, `findings` is on `PATH`, and the `findings` skill tells Claude when and how to use it.


## Usage

```bash
mkdir /work/.findings                                  # data directory, found from any folder below /work
cd /work/pyVHDLModel && findings init --prefix=VM      # register a repository
findings init --repo=CrossRepo --prefix=X              # work spanning several repositories

findings --repo=VM add-finding --title="Name resolution ignores secondary units" --priority=high --label=bug
findings promote VM1                                   # -> VM2, a todo linked to VM1
findings --repo=VM add-question --title="Merge or warn?" --proposal="Merge" --proposal="Warn"
findings recommend VM-Q1 B --reason="Keeps the information."
findings add-pipeline VM2 --url=https://github.com/... --result=failure --next-action=retry --comment="No runner."

findings list --all-repos                              # open items, highest priority first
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
