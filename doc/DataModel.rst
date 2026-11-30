.. _DATAMODEL:

Data Model
##########

Files
*****

The data directory holds one database per repository, an index, and archives written by ``renumber``. All files are
YAML; each file names its JSON schema in its first line, so an editor validates it while typing (see
:ref:`SCHEMAS`).

.. code-block:: text

   /work/.findings/
   ├── repositories.yaml          prefix -> repository
   ├── pyVHDLModel.findings.yaml  findings, todos and questions of one repository
   ├── pyTooling.findings.yaml
   ├── CrossRepo.findings.yaml    work spanning several repositories (prefix X)
   └── pyTooling.archive.yaml     closed items and ID mapping of 'renumber' runs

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

.. code-block:: yaml

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json
   format-version: "0.1"
   repository:
     name: pyVHDLModel
     prefix: VM
   next-number:
     finding: 4      # next ID for findings and todos: VM4
     question: 2     # next question ID: VM-Q2
   findings: [...]
   todos: [...]
   questions: [...]

IDs
***

======================  ==========================================  ==========================================
ID                      Kind                                        Counter
======================  ==========================================  ==========================================
``VM23``                finding or todo of the repository ``VM``    ``next-number.finding``, shared
``VM-Q15``              question                                    ``next-number.question``, separate
======================  ==========================================  ==========================================

Numbers are never reused, except after an explicit ``renumber`` (see :ref:`WORKFLOWS:Renumber`).

Fields
******

All kinds: ``id``, ``title`` (one line), ``status``, ``priority`` (``low``, ``medium``, ``high``, ``urgent``),
``labels``, ``description`` (Markdown), ``locations`` (``path:line``), ``related-ids``, ``related-issues``,
``related-pullrequests``, ``created-at``, ``created-by``, ``last-updated-at``.

Findings and todos
  ``pipelines``: one entry per investigated CI run - ``url``, ``result`` (``pending``, ``running``, ``success``,
  ``failure``, ``cancelled``, ``skipped``, ``timed-out``), ``next-action`` (``retry``, ``fix``,
  ``wait-for-release``, ``none``), ``checked-at``, ``comment`` (Markdown).

Questions
  ``proposals`` (a mapping by label ``A``, ``B``, ... of ``title``, ``description``, ``withdrawn``),
  ``recommended`` (label), ``recommendation`` (Markdown), ``chosen`` (label), ``answer`` (Markdown), ``answered-at``,
  ``answered-by``, ``last-asked-at``, ``ask-count``.

Statuses
********

=========  ========================================  =================================
Kind       Open                                      Closed
=========  ========================================  =================================
finding    open, confirmed, in-progress, on-hold     resolved, wont-fix, invalid
todo       open, in-progress, blocked, on-hold       done, cancelled
question   open, on-hold                             answered, obsolete
=========  ========================================  =================================

``list`` hides closed items unless ``--all`` or ``--status`` is given.

Integrity
*********

Every write is validated before it replaces a file: the JSON schemas, plus

* IDs are unique and carry their repository's prefix,
* the counters are above every number in use,
* related IDs exist, also in other repositories,
* ``recommended`` and ``chosen`` name a proposal that isn't withdrawn,
* pipeline URLs are unique per item.

``findings validate --all-repos`` (alias ``verify``) runs the same checks on demand.
