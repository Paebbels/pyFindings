.. _WORKFLOWS:

Workflows
#########

.. _WORKFLOWS/Questions:

Questions
*********

Questions exist so that nothing asked gets lost when a human skips it.

1. Claude records a non-blocking question with context in the description, one proposal per option, and a
   recommendation:

   .. code-block:: bash

      findings --repo=VM add-question --title="Merge or warn on conflicting context items?" --related-id=VM3 \
               --proposal="Merge silently" --proposal="Merge and warn"
      findings recommend VM-Q1 B --reason="Keeps the information for tools built on the model."

2. At the end of a task, after a review, or when asked, Claude presents the open questions and records that it did:

   .. code-block:: bash

      findings open-questions --all-repos --not-asked-since=1h
      findings mark-asked VM-Q1

3. The human answers with a letter, or in words; Claude records it and acts on it:

   .. code-block:: bash

      findings answer VM-Q1 --choose=B --answer="B, but warn only once per unit."

.. _WORKFLOWS/Pipelines:

CI Pipelines
************

When Claude investigates a CI run for a todo or finding, it records the result and what to do next:

.. code-block:: bash

   findings add-pipeline VM2 --url=https://github.com/VHDL/pyVHDLModel/actions/runs/123 --result=failure \
            --next-action=retry --comment="No macOS runner available; not caused by this change."
   findings pipelines --all-repos --next-action=retry      # everything to retry
   findings update-pipeline VM2 --url=... --result=success --next-action=none

``wait-for-release`` marks a run that needs an upstream release; the comment names it, and the todo goes to
``blocked``.

.. _WORKFLOWS/CrossRepo:

Work across repositories
************************

A repository without a git working copy, by convention ``CrossRepo`` with prefix ``X``, collects work that spans
repositories:

.. code-block:: bash

   findings init --repo=CrossRepo --prefix=X
   findings --repo=X add-todo --title="Decide on one version scheme for all packages" --related-id=T1 --related-id=VM2

.. _WORKFLOWS/Rollouts:

Rollouts
********

A rollout applies one change to several repositories - a new pipeline version, a raised dependency, a renamed API - and
tracks it per repository: its state, branch, pull request and CI runs.

.. code-block:: bash

   findings --repo=X add-rollout --title="Use pyTooling/Actions r10" --effort=m --target=T --target=VM --target=OS
   findings update-target X-R1 T --branch=claude/actions-r10 --pr=https://github.com/pyTooling/pyTooling/pull/41
   findings update-target X-R1 T --pipeline=https://github.com/pyTooling/pyTooling/actions/runs/7 --result=success
   findings update-target X-R1 T --state=pr-merged
   findings update-target X-R1 OS --state=on-hold --comment="Waits for the OSVVM 2026.12 release."
   findings rollouts --all-repos                 # status, merged/total, repositories still to do

====================  ==================================================================================================
Repository state      Meaning
====================  ==================================================================================================
``pending``           Not worked on yet.
``on-hold``           Parked on purpose, e.g. waiting for a release; the comment says why.
``pr-created``        A pull request waits for its merge; ``--pr`` sets this state.
``pr-merged``         Merged: done in this repository.
====================  ==================================================================================================

The rollout's status follows: ``not-started`` becomes ``ongoing`` when the first repository leaves ``pending``, and
``finished`` when every repository is merged. ``paused`` is set by hand with ``set-status``. Finished rollouts stay in
the database until ``renumber`` moves them to the archive (see :ref:`WORKFLOWS/Renumber`).

.. _WORKFLOWS/Renumber:

Renumbering and archiving
*************************

After a while most numbers belong to closed items. ``renumber`` archives them and resets a repository's numbering:

1. Closed items - also finished rollouts - move, unchanged, to :file:`<repo>.archive.yaml`.
2. Open items get new numbers 1, 2, 3 ... in their current order; findings and todos share one sequence, questions
   and rollouts have their own.
3. ``related-ids`` in every database are rewritten; references to archived items are removed.
4. Mentions of old IDs in titles and Markdown fields of every database are rewritten; mentions of archived items
   become ``T5 (archived 2026-12-01)``.
5. The counters restart after the highest new number; the archive records the old-to-new mapping, so
   ``findings show T121`` tells what became of ``T121``.

.. code-block:: bash

   findings renumber T --dry-run    # show the mapping and the files that would change
   findings renumber T

.. attention::

   Renumbering reuses numbers: an old ID in a commit message or chat may now name a different item. Only the
   archive's mapping leads back.
