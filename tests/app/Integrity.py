# ==================================================================================================================== #
# pyFindings - Manage findings, todos and questions raised by AI agents.                                               #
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
from pathlib import Path

from tests.app import FindingsTestcase

EXAMPLES = Path(__file__).resolve().parent.parent.parent / "examples" / ".findings"


class Integrity(FindingsTestcase):
	"""Schema and integrity checks."""

	def test_Valid(self) -> None:
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		self.Ok("validate", "--all-repos")

	def test_LoweredCounter(self) -> None:
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("finding: 2", "finding: 1"))
		result = self.Run("verify", "--all-repos")
		self.assertExitCode(result, 1)
		self.assertIn("next-number.finding", result.stdout)

	def test_SchemaError(self) -> None:
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=x")
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("priority: medium", "priority: whenever"))
		result = self.Run("validate", "--repo=VM")
		self.assertExitCode(result, 1)
		self.assertIn("'whenever' is not one of", result.stdout)

	def test_UnknownFormatVersion(self) -> None:
		self.InitRepositories()
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace('format-version: "0.1"', 'format-version: "9.9"'))
		result = self.Run("validate", "--repo=VM")
		self.assertExitCode(result, 1)
		self.assertIn("'9.9' is not a structure version this program reads (0.1)", result.stdout)

	def test_SchemaLine(self) -> None:
		"""New files name their schema in the first line, for editors."""
		self.InitRepositories()
		self.assertStartsWith(self.File("pyVHDLModel.findings.yaml").read_text(), "# yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json\n")
		self.assertStartsWith(self.File("repositories.yaml").read_text(), "# yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Repositories-v0.1.schema.json\n")

	def test_Examples(self) -> None:
		self.Ok(f"--dir={EXAMPLES}", "validate", "--all-repos")
