.. _CLAUDECODE:

Claude Code Integration
#######################

The repository is a Claude Code plugin:

.. tree::
   :root-icon: 📦
   :node-icon: 📁
   :leaf-icon: 📄

   - pyFindings
     - :file:`.claude-plugin`
       - :file:`plugin.json`        | plugin manifest
       - :file:`marketplace.json`   | makes the repository installable as a marketplace
     - :file:`skills/findings`
       - :file:`SKILL.md`           | tells Claude when and how to use :program:`findings`

The program itself comes from the Python package (see :ref:`INSTALL`): the plugin doesn't install Python packages,
and the program's dependencies need pip anyway. The skill checks that the installed :program:`findings` has the plugin's
version.

.. _CLAUDECODE/Skill:

The :program:`findings` skill
*****************************

Claude loads the skill when its description matches the task: noticing a problem it won't fix now, deferring work,
investigating a CI run, tracking a rollout, having a non-blocking question, or being asked about open findings, todos,
questions or rollouts. The skill sets the rules:

* write only through :program:`findings`; read with ``list``, ``show``, ``open-questions`` or plain ``yq``/``jq``,
* pass ``--repo`` when working on several repositories,
* hand Markdown over through standard input with a quoted heredoc,
* present open questions at the end of a task, then ``mark-asked``.

When Claude runs :program:`findings`, items get ``created-by: claude`` (detected through ``$CLAUDECODE``).
