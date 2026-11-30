.. _GETTINGSTARTED:

Getting Started
###############

1. Create the data directory in the workspace root. :program:`findings` finds the nearest :file:`.findings` folder in the current
   directory or one of its parents, like git finds ``.git``; ``$FINDINGS_DIR`` or ``--dir`` select another one.

   .. code-block:: bash

      mkdir /work/.findings

2. Register each repository once with an ID prefix of 1 to 6 upper-case letters. Inside a git working copy, the
   repository name and path are taken from it.

   .. code-block:: bash

      cd /work/pyVHDLModel && findings init --prefix=VM
      findings init --repo=pyTooling --prefix=T --path=/work/pyTooling
      findings init --repo=CrossRepo --prefix=X        # work spanning several repositories
      findings repos

3. Record and read items.

   .. code-block:: bash

      findings labels                         # the labels items may carry
      findings --repo=VM add-finding --title="Name resolution ignores secondary units" --priority=high --label=bug-fix
      findings promote VM1                    # -> VM2, a todo linked to VM1
      findings --repo=X add-todo --title="Apply pyTooling 8.1 to all requirements.txt files" --related-id=VM2
      findings list --all-repos
      findings show VM2 --format=md

Commands that take an ID find the repository from the ID's prefix. Other commands use ``--repo=NAME|PREFIX``,
``$FINDINGS_REPO``, or the git working copy around the current directory.
