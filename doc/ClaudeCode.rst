.. _CLAUDECODE:

Claude Code Integration
#######################

The repository is a Claude Code plugin:

.. code-block:: text

   .claude-plugin/plugin.json        plugin manifest
   .claude-plugin/marketplace.json   makes the repository installable as a marketplace
   skills/findings/SKILL.md          tells Claude when and how to use findings

The program itself comes from the Python package (see :ref:`INSTALL`): the plugin doesn't install Python packages,
and the program's dependencies need pip anyway. The skill checks that the installed :program:`findings` has the plugin's
version.

The :program:`findings` skill
*****************************

Claude loads the skill when its description matches the task: noticing a problem it won't fix now, deferring work,
investigating a CI run, having a non-blocking question, or being asked about open findings, todos or questions. The
skill sets the rules:

* write only through :program:`findings`; read with ``list``, ``show``, ``open-questions`` or plain ``yq``/``jq``,
* pass ``--repo`` when working on several repositories,
* hand Markdown over through standard input with a quoted heredoc,
* present open questions at the end of a task, then ``mark-asked``.

When Claude runs :program:`findings`, items get ``created-by: claude`` (detected through ``$CLAUDECODE``).
