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
   * Rollouts (``X-R3``): a change applied to several repositories, tracked per repository with state, branch, pull
     request and CI runs; the rollout's status follows its repositories.
   * Labels are declared with a description in :file:`repositories.yaml`; items may carry only declared labels.
   * Findings, todos and rollouts have an effort estimate (``xs`` to ``xl``).
   * Code locations name the commit their lines refer to (``path:12-30@3f2a9c1``); a location without one is pinned to
     the working copy's checked-out commit.
   * Every write is validated against JSON schemas and integrity checks before it replaces a file.
   * Claude Code plugin with the skill :program:`findings`.
