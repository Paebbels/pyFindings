.. _SCHEMAS/Findings-v0.1:

Findings v0.1
#############

The schema of a repository's **database** :file:`<repo>.findings.yaml`, which :class:`~pyFindings.Database.Database` reads and writes. It holds the repository's prefix, the counters ``next-number`` and the three lists :program:`findings`, ``todos`` and ``questions``. Findings and todos may list investigated CI pipeline runs; questions carry proposals keyed by label, a recommendation and the answer.

.. grid:: 2

   .. grid-item::
      :columns: 6

      .. admonition:: Download

         :download:`Findings-v0.1.schema.json <../../pyFindings/Resources/Findings-v0.1.schema.json>`

   .. grid-item::
      :columns: 6

      .. admonition:: Validate a file

         .. code-block:: bash

            check-jsonschema --schemafile Findings-v0.1.schema.json pyVHDLModel.findings.yaml

``findings validate --all-repos`` checks the same schema plus the integrity rules a schema can't express (see
:ref:`DATAMODEL`).

.. _SCHEMAS/Findings-v0.1/Editor:

Validating while writing
************************

An editor validates the file **as it is typed** when the YAML names the schema on its first line. :program:`findings` writes
this line into every new file:

.. code-block:: YAML

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json

.. _SCHEMAS/Findings-v0.1/Source:

Source
******

.. literalinclude:: ../../pyFindings/Resources/Findings-v0.1.schema.json
   :caption: Findings-v0.1.schema.json
   :language: json
   :linenos:
   :tab-width: 2
