.. _INSTALL:

Installation
############

``findings`` needs Python 3.15 and three packages: ``pyTooling``, ``ruamel.yaml`` and ``jsonschema``.

As a Claude Code plugin
***********************

The repository is a Claude Code plugin and a plugin marketplace at once. In a Claude Code session:

.. code-block:: text

   /plugin install findings --marketplace Paebbels/pyFindings

To install it for one workspace only (this writes ``enabledPlugins`` into the workspace's ``.claude/settings.json``):

.. code-block:: bash

   cd /work
   claude plugin marketplace add Paebbels/pyFindings
   claude plugin install findings@pyFindings --scope project

Then install the Python packages the program needs:

.. code-block:: bash

   python3 -m pip install -r https://raw.githubusercontent.com/Paebbels/pyFindings/main/requirements.txt

While the plugin is enabled, its ``bin/`` folder is on ``PATH``, so Claude and you run ``findings`` directly. The
``findings`` skill tells Claude when and how to use it.

To try a local working copy for one session: ``claude --plugin-dir /path/to/pyFindings``.

As a Python package
*******************

.. code-block:: bash

   python3 -m pip install git+https://github.com/Paebbels/pyFindings.git

This installs the console script ``findings``.

Checking the installation
*************************

.. code-block:: bash

   findings doctor

``doctor`` checks the Python version, the packages, the schemas and the data directory.
