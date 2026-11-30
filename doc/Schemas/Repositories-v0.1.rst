.. _SCHEMAS/Repositories-v0.1:

Repositories v0.1
#################

The schema of the **repository index** :file:`repositories.yaml` in the findings data directory, which :class:`~pyFindings.Database.RepositoryIndex` reads and ``findings init`` writes. It maps each ID prefix - one to six upper-case letters - to a repository name and, optionally, the path of its git working copy and its upstream URL. Prefixes are unique as mapping keys; that names are unique too is checked by ``findings validate``.

.. grid:: 2

   .. grid-item::
      :columns: 6

      .. admonition:: Download

         :download:`Repositories-v0.1.schema.json <../../pyFindings/Resources/Repositories-v0.1.schema.json>`

   .. grid-item::
      :columns: 6

      .. admonition:: Validate a file

         .. code-block:: bash

            check-jsonschema --schemafile Repositories-v0.1.schema.json repositories.yaml

``findings validate --all-repos`` checks the same schema plus the integrity rules a schema can't express (see
:ref:`DATAMODEL`).

.. _SCHEMAS/Repositories-v0.1/Editor:

Validating while writing
************************

An editor validates the file **as it is typed** when the YAML names the schema on its first line. :program:`findings` writes
this line into every new file:

.. code-block:: YAML

   # yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Repositories-v0.1.schema.json

.. _SCHEMAS/Repositories-v0.1/Source:

Source
******

.. literalinclude:: ../../pyFindings/Resources/Repositories-v0.1.schema.json
   :caption: Repositories-v0.1.schema.json
   :language: json
   :linenos:
   :tab-width: 2
