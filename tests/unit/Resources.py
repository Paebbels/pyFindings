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
"""Unit tests of :mod:`pyFindings.Resources` and the schema metadata of :mod:`pyFindings.Database`."""
from json                import loads

from pyTooling.Common    import getResourceFile, readResourceFile
from pyTooling.Testing   import Testcase

from pyFindings          import Resources
from pyFindings.Database import SCHEMA_URL, Archive, Database, RepositoryIndex


class Schemas(Testcase):
	"""The JSON schema files in :mod:`pyFindings.Resources` and the file classes naming them."""

	def test_FilesExist(self) -> None:
		"""Every schema a file class names exists, and its name carries its version."""
		for fileClass in (RepositoryIndex, Database, Archive):
			for version, fileName in fileClass.SCHEMA_FILES.items():
				with self.subTest(file=fileName.name):
					self.assertTrue(getResourceFile(Resources, fileName).is_file())
					self.assertIn(f"-v{version}.schema.json", fileName.name)

	def test_LatestIsListed(self) -> None:
		"""The latest structure version of every file class has a schema."""
		for fileClass in (RepositoryIndex, Database, Archive):
			with self.subTest(fileClass=fileClass.__name__):
				self.assertIn(fileClass.SCHEMA_VERSION_LATEST, fileClass.SCHEMA_FILES)

	def test_IdAndVersion(self) -> None:
		"""A schema's ``$id`` is its published URL, and it accepts exactly its own structure version."""
		for fileClass in (RepositoryIndex, Database, Archive):
			for version, fileName in fileClass.SCHEMA_FILES.items():
				with self.subTest(file=fileName.name):
					schema = loads(readResourceFile(Resources, fileName))
					self.assertEqual(SCHEMA_URL + fileName.name, schema["$id"])
					self.assertEqual(str(version), schema["properties"]["format-version"]["const"])
