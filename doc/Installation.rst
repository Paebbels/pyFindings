.. _INSTALL:

Installation
############

:program:`findings` has two parts: the Python package ``pyFindings`` provides the program :program:`findings`, and the Claude Code
plugin :program:`findings` teaches Claude to use it. Install both, in the same version.

.. _INSTALL/pip:

As a Python package
*******************

The package needs Python 3.15; pip installs its dependencies ``pyTooling``, ``ruamel.yaml`` and ``jsonschema`` and
registers the console script :program:`findings`.

.. code-block:: bash

   python3 -m pip install git+https://github.com/Paebbels/pyFindings.git

.. _INSTALL/plugin:

As a Claude Code plugin
***********************

The repository is a Claude Code plugin and a plugin marketplace at once. In a Claude Code session:

.. code-block:: text

   /plugin install findings --marketplace Paebbels/pyFindings

To install it for one workspace only (this writes ``enabledPlugins`` into the workspace's :file:`.claude/settings.json`):

.. code-block:: bash

   cd /work
   claude plugin marketplace add Paebbels/pyFindings
   claude plugin install findings@pyFindings --scope project

The plugin contains the :program:`findings` skill only. It tells Claude when and how to use :program:`findings` and expects the
command on ``PATH``.

To try a local working copy for one session: ``claude --plugin-dir /path/to/pyFindings``.

.. _INSTALL/check:

Checking the installation
*************************

.. code-block:: bash

   findings version
   findings doctor

``version`` shows the program's version and the data format it writes; ``doctor`` checks the schemas and the data
directory. Python and the packages need no check: without them, the program doesn't start.

See :ref:`DEP` for the dependencies.
