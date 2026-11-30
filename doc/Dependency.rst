.. _DEP:

Dependency
##########

.. _DEP/package:

pyFindings Package (Mandatory)
******************************

.. rubric:: Manually Installing Package Requirements

Use the :file:`requirements.txt` file to install all dependencies via ``pip3`` or install the package directly from
GitHub (see :ref:`INSTALL`).

.. code-block:: bash

   pip3 install -U -r requirements.txt

.. rubric:: Dependency List

.. dependency-table:: package
   :caption: Mandatory dependencies of the pyFindings package.


.. _DEP/testing:

Unit Testing / Application Testing / Type Checking (Optional)
*************************************************************

Additional Python packages needed for unit and application tests, code coverage collection and static type checking.
These packages are only needed for developers or on a CI server.

.. rubric:: Manually Installing Test Requirements

Use the :file:`tests/requirements.txt` file to install all dependencies via ``pip3``. The file will recursively install
the mandatory dependencies too.

.. code-block:: bash

   pip3 install -U -r tests/requirements.txt

.. rubric:: Dependency List

.. dependency-table:: testing
   :caption: Dependencies for testing, code coverage and static type checking.


.. _DEP/documentation:

Sphinx Documentation (Optional)
*******************************

Additional Python packages needed for documentation generation. These packages are only needed for developers or on a
CI server.

.. rubric:: Manually Installing Documentation Requirements

Use the :file:`doc/requirements.txt` file to install all dependencies via ``pip3``. The file will recursively install
the mandatory dependencies too.

.. code-block:: bash

   pip3 install -U -r doc/requirements.txt

.. rubric:: Dependency List

.. dependency-table:: documentation
   :caption: Dependencies for building the documentation.


.. _DEP/packaging:

Packaging (Optional)
********************

Additional Python packages needed for installation package generation. These packages are only needed for developers or
on a CI server.

.. rubric:: Building an Installation Package

:file:`pyproject.toml` lists them as build requirements (``[build-system]``), so ``build`` installs them into an
isolated build environment itself.

.. code-block:: bash

   python3 -m build --wheel

.. rubric:: Dependency List

.. dependency-table:: packaging
   :caption: Dependencies for generating an installation package.
