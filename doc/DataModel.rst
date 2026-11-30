.. _DATAMODEL:

Data Model
##########

.. _DATAMODEL/Files:

Files
*****

The data directory holds an index, one database per repository, and the archives written by ``renumber``. All files
are YAML; each file names its JSON schema in its first line, so an editor validates it while typing (see
:ref:`SCHEMAS`).

.. tree::
   :root-icon: 📁
   :leaf-icon: 📄

   - :file:`/work/.findings/`
     - :file:`repositories.yaml`          | prefix |rarr| repository, and the declared labels
     - :file:`pyVHDLModel.findings.yaml`  | findings, todos, questions and rollouts of one repository
     - :file:`pyTooling.findings.yaml`
     - :file:`CrossRepo.findings.yaml`    | work spanning several repositories (prefix ``X``)
     - :file:`pyTooling.archive.yaml`     | closed items and the ID mapping of ``renumber`` runs

.. code-block:: yaml

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Repositories-v0.1.schema.json
   format-version: "0.1"
   repositories:
     T:
       name: pyTooling
       path: /work/pyTooling
       remote: https://github.com/pyTooling/pyTooling.git
     X:
       name: CrossRepo
   labels:
     bug-fix:
       description: Something doesn't work as documented or expected.
     code-quality:
       description: Readability, structure, style or typing; no change in behavior.

.. code-block:: yaml

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json
   format-version: "0.1"
   repository:
     name: pyVHDLModel
     prefix: VM
   next-number:
     finding: 4      # next ID for findings and todos: VM4
     question: 2     # next question ID: VM-Q2
     rollout: 1      # next rollout ID: VM-R1
   findings: [...]
   todos: [...]
   questions: [...]
   rollouts: [...]

.. _DATAMODEL/IDs:

IDs
***

======================  ==========================================  ==========================================
ID                      Kind                                        Counter
======================  ==========================================  ==========================================
``VM23``                finding or todo of the repository ``VM``    ``next-number.finding``, shared
``VM-Q15``              question                                    ``next-number.question``
``X-R3``                rollout                                     ``next-number.rollout``
======================  ==========================================  ==========================================

Numbers are never reused, except after an explicit ``renumber`` (see :ref:`WORKFLOWS/Renumber`).

.. _DATAMODEL/Labels:

Labels
******

:file:`repositories.yaml` declares the labels items may carry, each with a description saying what it is for. An item
with an undeclared label is invalid. A new index declares ``new-feature``, ``breaking-change``, ``deprecation``,
``improvement``, ``bug-fix``, ``performance``, ``code-quality``, ``documentation``, ``test-quality``, ``test-cases``,
``ci``, ``dependencies`` and ``release``; ``findings labels`` lists them, ``add-label`` and ``remove-label`` change
the list. An index without ``labels`` allows any label.

.. _DATAMODEL/Fields:

Fields
******

.. tree::
   :root-icon: 📦
   :node-icon: 📂
   :leaf-icon: 🔹

   - item                       | every kind
     - ``id``                   | ``VM23``, ``VM-Q15`` or ``X-R3``
     - ``title``                | one line, at most 200 characters
     - ``status``               | see :ref:`DATAMODEL/Statuses`
     - ``priority``             | ``low``, ``medium``, ``high``, ``urgent``
     - ``labels``               | declared in :file:`repositories.yaml`
     - ``description``          | Markdown
     - ``locations``            | ``path[:line[-line]][@commit]``, relative to the repository root
     - ``related-ids``          | related items, also in other repositories; kept both ways
     - ``related-issues``       | ``#12``, ``owner/repo#12`` or a URL
     - ``related-pullrequests`` | like ``related-issues``
     - ``created-at``           | when the item was created
     - ``created-by``           | who created it: ``claude`` or a person's name
     - ``last-updated-at``      | when the item was last changed
   - finding, todo
     - ``effort``               | ``xs`` (an hour), ``s`` (half a day), ``m`` (two days), ``l`` (a week), ``xl`` (more)
     - ``pipelines``            | one entry per investigated CI run
       - ``url``                | identifies the entry
       - ``result``             | ``pending``, ``running``, ``success``, ``failure``, ``cancelled``, ``skipped``, ``timed-out``
       - ``next-action``        | ``retry``, ``fix``, ``wait-for-release``, ``none``
       - ``checked-at``         | when the run was last looked at
       - ``comment``            | Markdown
   - question
     - ``proposals``            | by label ``A``, ``B``, ...; labels are never reused
       - ``title``              | one line: the option
       - ``description``        | Markdown: consequences, effort, risks
       - ``withdrawn``          | ``true`` if the option is no longer offered
     - ``recommended``          | label of the recommended proposal
     - ``recommendation``       | Markdown: why
     - ``chosen``               | label of the proposal the human chose
     - ``answer``               | Markdown: the human's answer in their words
     - ``answered-at``          | when the answer was recorded
     - ``answered-by``          | who answered
     - ``last-asked-at``        | when the question was last presented
     - ``ask-count``            | how often it was presented
   - rollout
     - ``effort``               | like a finding's
     - ``repositories``         | by prefix: the repositories the change applies to
       - ``state``              | ``pending``, ``on-hold``, ``pr-created``, ``pr-merged``
       - ``branch``             | the branch carrying the change
       - ``pull-request``       | ``#12``, ``owner/repo#12`` or a URL
       - ``pipelines``          | like a finding's
       - ``comment``            | Markdown
       - ``updated-at``         | when the state last changed

A location's commit tells which version of the file its lines refer to - lines move when code is merged. A location
given without a commit is pinned to the commit checked out in the repository's working copy, if
:file:`repositories.yaml` knows its path.

.. _DATAMODEL/Statuses:

Statuses
********

=========  ========================================  =================================
Kind       Open                                      Closed
=========  ========================================  =================================
finding    open, confirmed, in-progress, on-hold     resolved, wont-fix, invalid
todo       open, in-progress, blocked, on-hold       done, cancelled
question   open, on-hold                             answered, obsolete
rollout    not-started, ongoing, paused              finished
=========  ========================================  =================================

``list`` hides closed items unless ``--all`` or ``--status`` is given. A rollout's status follows its repositories
(see :ref:`WORKFLOWS/Rollouts`).

.. _DATAMODEL/Integrity:

Integrity
*********

Every write is validated before it replaces a file: the JSON schemas, plus

* IDs are unique and carry their repository's prefix,
* the counters are above every number in use,
* related IDs exist, also in other repositories,
* the repositories of a rollout are registered,
* labels are declared in :file:`repositories.yaml`,
* ``recommended`` and ``chosen`` name a proposal that isn't withdrawn,
* pipeline URLs are unique per item.

``findings validate --all-repos`` (alias ``verify``) runs the same checks on demand.
