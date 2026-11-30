.. _SCHEMAS/Archive-v0.1:

Archive v0.1
############

The schema of a repository's **archive** :file:`<repo>.archive.yaml`, which :class:`~pyFindings.Database.Archive` reads and ``findings renumber`` appends to. Each run records its time, the old-to-new ID mapping, and the closed items it moved out of the database, unchanged.

.. grid:: 2

   .. grid-item::
      :columns: 6

      .. admonition:: Download

         :download:`Archive-v0.1.schema.json <../../pyFindings/Resources/Archive-v0.1.schema.json>`

   .. grid-item::
      :columns: 6

      .. admonition:: Validate a file

         .. code-block:: bash

            check-jsonschema --schemafile Archive-v0.1.schema.json pyVHDLModel.archive.yaml

``findings validate --all-repos`` checks the same schema plus the integrity rules a schema can't express (see
:ref:`DATAMODEL`).

.. _SCHEMAS/Archive-v0.1/Editor:

Validating while writing
************************

An editor validates the file **as it is typed** when the YAML names the schema on its first line. :program:`findings` writes
this line into every new file:

.. code-block:: YAML

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Archive-v0.1.schema.json

.. _SCHEMAS/Archive-v0.1/Source:

Source
******

.. literalinclude:: ../../pyFindings/Resources/Archive-v0.1.schema.json
   :caption: Archive-v0.1.schema.json
   :language: json
   :linenos:
   :tab-width: 2
