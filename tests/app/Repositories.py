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
"""Application tests: data directory, repository index, version, help and doctor."""
from tests.app import FindingsTestcase


class Program(FindingsTestcase):
	"""The program itself: version, help, doctor, and the same program run as a module."""

	def test_Version(self) -> None:
		self.assertStartsWith(self.Ok("--version"), "findings ")

	def test_RunModule(self) -> None:
		"""``python -m findings`` behaves like the console script."""
		result = self.RunModule("--version", environment=self._Environment(), workingDirectory=self._workspace)
		self.assertExitCode(result)
		self.assertStartsWith(result.stdout, "findings ")

	def test_HelpOfCommand(self) -> None:
		self.assertIn("--proposal", self.Ok("help", "add-question"))

	def test_Doctor(self) -> None:
		self.assertNotIn("FAIL", self.Ok("doctor"))


class Repositories(FindingsTestcase):
	"""Registering repositories in ``repositories.yaml``."""

	def test_Init(self) -> None:
		self.InitRepositories()
		index = self.Data("repositories")
		self.assertEqual(["T", "VM", "X"], list(index["repositories"]))
		self.assertEqual("pyVHDLModel", index["repositories"]["VM"]["name"])
		self.assertIn("pyVHDLModel", self.Ok("repos"))

	def test_InitRefused(self) -> None:
		self.InitRepositories()
		for arguments in (
			("--repo=other", "--prefix=VM"),       # prefix in use
			("--repo=pyTooling", "--prefix=PT"),   # name in use
			("--repo=x", "--prefix=V1"),           # digit in prefix
			("--repo=x", "--prefix=ABCDEFG"),      # prefix too long
		):
			with self.subTest(arguments=arguments):
				self.Fails("init", *arguments)

	def test_Path(self) -> None:
		self.InitRepositories()
		self.assertEndsWith(self.Ok("path", "--repo=VM"), "pyVHDLModel.findings.yaml")

	def test_UnregisteredRepository(self) -> None:
		self.assertIn("is not registered", self.Fails("list", "--repo=nothing"))


class DataDirectory(FindingsTestcase):
	"""Finding the data directory."""

	def test_SearchedUpwards(self) -> None:
		self.InitRepositories()
		subdirectory = self._workspace / "pyTooling" / "src"
		subdirectory.mkdir(parents=True)
		result = self.Run("repos", workingDirectory=subdirectory)
		self.assertExitCode(result)
		self.assertIn("pyTooling", result.stdout)

	def test_Missing(self) -> None:
		(self._workspace / ".findings").rmdir()
		self.assertIn("No '.findings' folder found", self.Fails("repos"))

	def test_GitWorkingCopySelectsRepository(self) -> None:
		"""Without --repo, the git working copy around the current directory selects the repository."""
		self.InitRepositories()
		(self._workspace / "pyVHDLModel" / ".git").mkdir(parents=True)
		result = self.Run("add-todo", "--title=From inside", workingDirectory=self._workspace / "pyVHDLModel")
		self.assertExitCode(result)
		self.assertEqual("VM1", result.stdout.strip())
