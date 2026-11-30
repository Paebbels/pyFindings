.. _SCHEMAS:

Schema Files
############

pyFindings ships the schemas of the files it reads and writes, so the data directory can be validated, and edited with
an editor's help, without running :program:`findings`. Each schema is listed here with its full source, ready to read, to copy,
or to download.

.. _SCHEMAS/Files:

Available schemas
*****************

Schema URL prefix: ``https://Paebbels.GitHub.io/pyFindings/Schemas/***``

.. list-table::
   :header-rows: 1
   :widths: 25 15 10 50

   * - Schema
     - Latest Version
     - Language
     - Describes
   * - :ref:`Repositories <SCHEMAS/Repositories-v0.1>`
     - v0.1
     - JSON
     - :file:`repositories.yaml`, read and written by :class:`pyFindings.Database.RepositoryIndex`
   * - :ref:`Findings <SCHEMAS/Findings-v0.1>`
     - v0.1
     - JSON
     - :file:`<repo>.findings.yaml`, read and written by :class:`pyFindings.Database.Database`
   * - :ref:`Archive <SCHEMAS/Archive-v0.1>`
     - v0.1
     - JSON
     - :file:`<repo>.archive.yaml`, read and written by :class:`pyFindings.Database.Archive`

.. _SCHEMAS/Versioning:

Schema Versioning
*****************

Each schema file has a major and minor version following the format ``SCHEMANAME-vXX.YY`` like ``Findings-v0.1``.
Every file states the structure it was written in as ``format-version``; :program:`findings` validates a file against the
schema of that version and rejects a version it doesn't know.

Each file class has a dictionary :pycode:`SCHEMA_FILES`, which lists the available schema versions and their files. In
addition, :pycode:`SCHEMA_VERSION_LATEST` holds the version new files are written in.

.. _SCHEMAS/Access:

Schema file access
******************

The schema files are shipped in the resource package :mod:`pyFindings.Resources`, so a Python program can access the
schema file or its content directly.

.. grid:: 2

   .. grid-item::
      :columns: 6

      .. admonition:: Schema Path

         .. code-block:: python

            from pathlib             import Path
            from pyTooling.Common    import getResourceFile
            from pyFindings          import Resources
            from pyFindings.Database import Database

            schemaPath: Path = getResourceFile(Resources, Database.SCHEMA_FILES[Database.SCHEMA_VERSION_LATEST])

   .. grid-item::
      :columns: 6

      .. admonition:: Schema Content

         .. code-block:: python

            from pyTooling.Common    import readResourceFile
            from pyFindings          import Resources
            from pyFindings.Database import Database

            schemaContent: str = readResourceFile(Resources, Database.SCHEMA_FILES[Database.SCHEMA_VERSION_LATEST])

.. _SCHEMAS/Repositories:

Repositories
************

.. toctree::
   :maxdepth: 1

   Repositories-v0.1

.. _SCHEMAS/Findings:

Findings
********

.. toctree::
   :maxdepth: 1

   Findings-v0.1

.. _SCHEMAS/Archive:

Archive
*******

.. toctree::
   :maxdepth: 1

   Archive-v0.1
