.. _COMMANDS:

Commands
########

``findings help COMMAND`` shows every option of a command. Markdown texts can be given inline
(``--description=...``) or from a file or standard input (``--description-file=-``; likewise ``--answer-file``,
``--reason-file``, ``--comment-file``).

.. _COMMANDS/Output:

Output and exit codes
*********************

A command writes its **result** - an ID, a list, JSON - unchanged to *STDOUT*, so it can be piped into another program:

.. code-block:: bash

   findings list --all-repos --format=json | jq '.[] | select(.priority == "urgent") | .id'

Messages for a human go to *STDOUT* too; errors and their notes go to *STDERR*:

.. code-block:: text

   [ERROR]     'whenever' is not a priority.
               > Allowed values: low, medium, high, urgent.

Colors are used per stream, only when it is a terminal; a non-empty ``NO_COLOR`` switches them off, a non-empty
``FORCE_COLOR`` on. ``--verbose``, ``--debug`` and ``--quiet`` before the command change how much is written.

======  ===============================================================================================================
Code    Meaning
======  ===============================================================================================================
0       Success.
1       Error, e.g. an unknown ID or a value that isn't allowed. Nothing was written.
2       Usage error: an unknown option or a missing argument.
141     The reader of *STDOUT* closed the pipe early, e.g. ``head``; the rest of the output was dropped.
255     ``validate`` or ``doctor`` found problems.
======  ===============================================================================================================

.. _COMMANDS/Setup:

Setup
*****

=============================================  ==========================================================================
``init --prefix=XY [--path= --remote=]``       Register a repository and create its database.
``repos``                                      List the registered repositories.
``labels``                                     List the declared labels and what they are for.
``add-label LABEL --description=``             Declare a label.
``remove-label LABEL``                         Remove a label no item uses.
``path``                                       Print a repository's database file.
``validate [--all-repos]``                     Check schemas and integrity; alias ``verify``.
``doctor``                                     Check the schemas and the data directory.
``version``                                    Show the version, the data format and the project's URLs.
=============================================  ==========================================================================

.. _COMMANDS/Create:

Create
******

=============================================  ==========================================================================
``add-finding|todo|question|rollout``          ``--title``, ``--description[-file]``, ``--priority``, ``--status``,
                                               ``--label``, ``--location``, ``--related-id``, ``--issue``, ``--pr``,
                                               ``--by``; findings, todos and rollouts also ``--effort``; questions
                                               also ``--proposal``; rollouts also ``--target``. Prints the new ID.
``promote ID``                                 Create a todo for a finding; both get linked.
=============================================  ==========================================================================

.. _COMMANDS/Read:

Read
****

=============================================  ==========================================================================
``list [--kind=]``                             Open items, highest priority first. Filters: ``--status``, ``--all``,
                                               ``--priority``, ``--min-priority``, ``--label``, ``--created-by``,
                                               ``--text``, ``--pipeline-result``, ``--pipeline-action``,
                                               ``--all-repos``. Formats: ``table``, ``ids``, ``json``, ``yaml``,
                                               ``md``.
``list-findings``, ``list-todos``,             ``list`` for one kind.
``list-questions``
``show ID...``                                 Items as YAML, JSON or Markdown; for an ID that ``renumber`` changed,
                                               what happened to it.
``open-questions``                             Open questions as Markdown, ready to present;
                                               ``--not-asked-since=30m|12h|2d``.
``pipelines``                                  One row per investigated CI run; ``--result``, ``--next-action``.
``rollouts``                                   Open rollouts with their progress and the repositories still to do.
``stats``                                      Items per kind and status; ``--format=json``.
=============================================  ==========================================================================

.. _COMMANDS/Change:

Change
******

=============================================  ==========================================================================
``update ID``                                  ``--title``, ``--description[-file]``, ``--priority``, ``--effort``,
                                               ``--status``, ``--answer[-file]``, ``--add-/--remove-label``,
                                               ``-location``, ``-related-id``, ``-issue``, ``-pr``.
``set-status ID STATUS``                       Set a status.
``close ID... [--status=]``                    Findings |rarr| resolved, todos |rarr| done, questions |rarr| obsolete,
                                               rollouts |rarr| finished.
``link ID1 ID2``, ``unlink ID1 ID2``           Relate items, both ways and across repositories.
``delete ID``                                  Remove an item and references to it; prefer ``close``.
``renumber PREFIX [--dry-run]``                Archive closed items and number the open ones from 1.
=============================================  ==========================================================================

.. _COMMANDS/Questions:

Questions
*********

=============================================  ==========================================================================
``add-proposal QUESTION-ID --title=``          Add a proposal; prints its label.
``update-proposal QUESTION-ID LABEL``          Change a proposal's title or description.
``withdraw-proposal QUESTION-ID LABEL``        Withdraw a proposal; labels are never reused.
``recommend QUESTION-ID LABEL``                Recommend a proposal; ``--reason[-file]``.
``answer QUESTION-ID``                         Record the answer: ``--choose=LABEL`` and/or ``--answer[-file]``;
                                               status becomes ``answered``.
``mark-asked QUESTION-ID...``                  Record that questions were presented.
=============================================  ==========================================================================

.. _COMMANDS/Pipelines:

Pipelines
*********

=============================================  ==========================================================================
``add-pipeline ID --url= --result=``           Record an investigated CI run; ``--next-action``, ``--comment``.
``update-pipeline ID --url=``                  Update it; ``checked-at`` is set to now.
``remove-pipeline ID --url=``                  Remove it.
=============================================  ==========================================================================

.. _COMMANDS/Rollouts:

Rollouts
********

``ROLLOUT-ID`` is the rollout's ID, e.g. ``X-R1``; ``PREFIX`` the prefix of a repository the rollout applies to, e.g.
``VM``.

=============================================  ==========================================================================
``add-target ROLLOUT-ID PREFIX...``            Add repositories to a rollout, in state ``pending``.
``remove-target ROLLOUT-ID PREFIX``            Remove a repository from a rollout.
``update-target ROLLOUT-ID PREFIX``            ``--state``, ``--branch``, ``--pr`` (implies ``pr-created``),
                                               ``--pipeline=URL --result= --next-action=``, ``--comment[-file]``.
                                               Prints the rollout's status and progress.
=============================================  ==========================================================================
