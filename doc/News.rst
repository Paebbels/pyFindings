.. _NEWS:

News
####

See :gh:`pyFindings Release Pages <Paebbels/pyFindings/releases>` for detail release notes on every release.


Version 0.1.0 (2026)
********************

.. topic:: :gh:`v0.1.0 - unreleased <Paebbels/pyFindings/releases/v0.1.0>`

   .. rubric:: New Features

   * Program :program:`findings` with a per-repository YAML database of findings, todos and questions: IDs carry the
     repository prefix (``VM23``, ``VM-Q15``), a prefix index (:file:`repositories.yaml`), relations across repositories,
     proposals and recommendations for questions, CI pipeline records, and ``renumber`` with an archive.
   * Every write is validated against JSON schemas and integrity checks before it replaces a file.
   * Claude Code plugin with the skill :program:`findings`.
