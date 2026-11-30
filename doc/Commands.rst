.. _COMMANDS:

Commands
########

``findings help COMMAND`` shows every option of a command. Markdown texts can be given inline
(``--description=...``) or from a file or standard input (``--description-file=-``; likewise ``--answer-file``,
``--reason-file``, ``--comment-file``).

Setup
*****

=============================================  ==========================================================================
``init --prefix=XY [--path= --remote=]``       Register a repository and create its database.
``repos``                                      List the registered repositories.
``path``                                       Print a repository's database file.
``validate [--all-repos]``                     Check schemas and integrity; alias ``verify``.
``doctor``                                     Check Python, packages, schemas and data directory.
=============================================  ==========================================================================

Create
******

=============================================  ==========================================================================
``add-finding|todo|question``                  ``--title``, ``--description[-file]``, ``--priority``, ``--status``,
                                               ``--label``, ``--location``, ``--related-id``, ``--issue``, ``--pr``,
                                               ``--by``; questions also ``--proposal``. Prints the new ID.
``promote ID``                                 Create a todo for a finding; both get linked.
=============================================  ==========================================================================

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
``stats``                                      Items per kind and status.
=============================================  ==========================================================================

Change
******

=============================================  ==========================================================================
``update ID``                                  ``--title``, ``--description[-file]``, ``--priority``, ``--status``,
                                               ``--answer[-file]``, ``--add-/--remove-label``, ``-location``,
                                               ``-related-id``, ``-issue``, ``-pr``.
``set-status ID STATUS``                       Set a status.
``close ID... [--status=]``                    Findings -> resolved, todos -> done, questions -> obsolete.
``link ID1 ID2``, ``unlink ID1 ID2``           Relate items, both ways and across repositories.
``delete ID``                                  Remove an item and references to it; prefer ``close``.
``renumber PREFIX [--dry-run]``                Archive closed items and number the open ones from 1.
=============================================  ==========================================================================

Questions
*********

=============================================  ==========================================================================
``add-proposal QID --title=``                  Add a proposal; prints its label.
``update-proposal QID LABEL``                  Change a proposal's title or description.
``withdraw-proposal QID LABEL``                Withdraw a proposal; labels are never reused.
``recommend QID LABEL --reason[-file]=``       Recommend a proposal.
``answer QID [--choose=] [--answer[-file]=]``  Record the answer; status becomes ``answered``.
``mark-asked QID...``                          Record that questions were presented.
=============================================  ==========================================================================

Pipelines
*********

=============================================  ==========================================================================
``add-pipeline ID --url= --result=``           Record an investigated CI run; ``--next-action``, ``--comment``.
``update-pipeline ID --url=``                  Update it; ``checked-at`` is set to now.
``remove-pipeline ID --url=``                  Remove it.
=============================================  ==========================================================================
