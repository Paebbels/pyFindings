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
"""Application tests: ``validate`` (alias ``verify``) and the example data."""
from pathlib   import Path

from tests.app import FindingsTestcase


EXAMPLES = Path(__file__).resolve().parent.parent.parent / "examples" / ".findings"
"""The example data directory."""


class Integrity(FindingsTestcase):
	"""Schema and integrity checks; a check that finds problems exits with code 255."""

	def test_Valid(self) -> None:
		"""Data written by the program is valid."""
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		self.assertIn("ok:", self.Ok("validate", "--all-repos"))

	def test_LoweredCounter(self) -> None:
		"""A counter at or below a number in use is reported."""
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("finding: 2", "finding: 1"))
		self.assertIn("next-number.finding = 1 must be greater than 1.", self.Fails("verify", "--all-repos", expected=255))

	def test_SchemaError(self) -> None:
		"""A value the schema doesn't allow is reported with its place in the file."""
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("priority: medium", "priority: whenever"))
		self.assertIn("todos/0/priority: 'whenever' is not one of", self.Fails("validate", "--repo=VM", expected=255))

	def test_ChangeRefused(self) -> None:
		"""A change to an invalid file is refused, and nothing is written."""
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("priority: medium", "priority: whenever"))
		before = path.read_text()
		self.assertIn("nothing was written", self.Fails("add-todo", "--repo=VM", "--title=y"))
		self.assertEqual(before, path.read_text())

	def test_UnknownFormatVersion(self) -> None:
		"""A file written for an unknown structure version is reported, naming the known versions."""
		self.InitRepositories()
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace('format-version: "0.1"', 'format-version: "9.9"'))
		stderr = self.Fails("validate", "--repo=VM", expected=255)
		self.assertIn("format-version: '9.9' is not a structure version this program reads.", stderr)
		self.assertIn("Known versions: 0.1.", stderr)

	def test_SchemaLine(self) -> None:
		"""New files name their schema in the first line, for editors."""
		self.InitRepositories()
		self.assertStartsWith(self.File("pyVHDLModel.findings.yaml").read_text(), "# yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json\n")
		self.assertStartsWith(self.File("repositories.yaml").read_text(), "# yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Repositories-v0.1.schema.json\n")

	def test_Examples(self) -> None:
		"""The example data directory is valid."""
		self.Ok(f"--dir={EXAMPLES}", "validate", "--all-repos")
