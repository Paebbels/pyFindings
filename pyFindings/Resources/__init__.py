# ==================================================================================================================== #
#               _____ _           _ _                                                                                  #
#   _ __  _   _|  ___(_)_ __   __| (_)_ __   __ _ ___                                                                  #
#  | '_ \| | | | |_  | | '_ \ / _` | | '_ \ / _` / __|                                                                 #
#  | |_) | |_| |  _| | | | | | (_| | | | | | (_| \__ \                                                                 #
#  | .__/ \__, |_|   |_|_| |_|\__,_|_|_| |_|\__, |___/                                                                 #
#  |_|    |___/                             |___/                                                                      #
# ==================================================================================================================== #
# Authors:                                                                                                             #
#   Patrick Lehmann                                                                                                    #
#                                                                                                                      #
# License:                                                                                                             #
# ==================================================================================================================== #
# Copyright 2026-2026 Patrick Lehmann - Boetzingen, Germany                                                            #
#                                                                                                                      #
# Licensed under the Apache License, Version 2.0 (the "License");                                                      #
# you may not use this file except in compliance with the License.                                                     #
# You may obtain a copy of the License at                                                                              #
#                                                                                                                      #
#   http://www.apache.org/licenses/LICENSE-2.0                                                                         #
#                                                                                                                      #
# Unless required by applicable law or agreed to in writing, software                                                  #
# distributed under the License is distributed on an "AS IS" BASIS,                                                    #
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.                                             #
# See the License for the specific language governing permissions and                                                  #
# limitations under the License.                                                                                       #
#                                                                                                                      #
# SPDX-License-Identifier: Apache-2.0                                                                                  #
# ==================================================================================================================== #
#
"""
A resource package holding the data files shipped with pyFindings.

**Every schema file name carries the version of the structure it describes**, so a later version is added beside it
rather than replacing it. Each class reading a file maps a version to its schema in a ``SCHEMA_FILES`` dictionary,
with ``SCHEMA_VERSION_LATEST`` naming the newest.

.. rubric:: JSON Schema Files

* :file:`Repositories-v0.1.schema.json` - the repository index ``repositories.yaml``. Named by
  :attr:`~pyFindings.Database.RepositoryIndex.SCHEMA_FILES`.
* :file:`Findings-v0.1.schema.json` - a repository's database ``<repo>.findings.yaml``. Named by
  :attr:`~pyFindings.Database.Database.SCHEMA_FILES`.
* :file:`Archive-v0.1.schema.json` - a repository's archive ``<repo>.archive.yaml``, written by ``renumber``. Named by
  :attr:`~pyFindings.Database.Archive.SCHEMA_FILES`.

.. seealso::

   :ref:`SCHEMAS`
      |rarr| Every schema with its source, a download and how to validate against it.

.. rubric:: Usage

:func:`~pyTooling.Common.getResourceFile` returns a resource's **path**, :func:`~pyTooling.Common.readResourceFile`
its **content**; both work in a checkout and for an installed wheel.

.. admonition:: ``example.py``

   .. code-block:: python

      from pathlib             import Path
      from pyTooling.Common    import getResourceFile
      from pyFindings          import Resources
      from pyFindings.Database import Database

      schemaPath: Path = getResourceFile(Resources, Database.SCHEMA_FILES[Database.SCHEMA_VERSION_LATEST])
"""
