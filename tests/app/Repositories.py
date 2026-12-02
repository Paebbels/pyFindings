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
"""Application tests: data directory, repository index, version, help and doctor."""
from json       import loads as json_loads
from subprocess import PIPE, Popen

from tests.app  import FindingsTestcase


class Program(FindingsTestcase):
	"""The program itself: version, help, doctor, and the same program run as a module."""

	def test_Version(self) -> None:
		"""``version`` names the program's version and the data format."""
		output = self.Ok("version")
		self.assertIn("Version:       v", output)
		self.assertIn("Data format:   v0.1", output)

	def test_VersionFlag(self) -> None:
		"""``--version`` prints the same as ``version``."""
		self.assertIn("Version:       v", self.Ok("--version"))

	def test_RunModule(self) -> None:
		"""``python -m pyFindings`` behaves like the console script."""
		result = self.RunModule("version", environment=self._Environment(), workingDirectory=self._workspace)
		self.assertExitCode(result)
		self.assertIn("Version:       v", result.stdout)

	def test_HelpOfCommand(self) -> None:
		"""``help COMMAND`` shows the command's options."""
		self.assertIn("--proposal", self.Ok("help", "add-question"))

	def test_HelpOfUnknownCommand(self) -> None:
		"""``help`` of an unknown command is an error."""
		self.assertIn("Command 'nothing' is unknown.", self.Fails("help", "nothing"))

	def test_UnknownArgument(self) -> None:
		"""An unknown argument is a usage error, not ignored."""
		self.Fails("repos", "--nothing", expected=2)

	def test_NoColorsInPipes(self) -> None:
		"""Output to a pipe - results, messages, errors - contains no ANSI escape sequences."""
		result = self.Run("version")
		self.assertExitCode(result)
		self.assertNotIn("\x1b[", result.stdout)

		result = self.Run("repos", "--nothing")
		self.assertExitCode(result, 2)
		self.assertNotIn("\x1b[", result.stderr)

	def test_ClosedPipe(self) -> None:
		"""A reader closing the pipe early, like ``head``, ends the program quietly with exit code 141."""
		process = Popen(
			[self._CONSOLE_SCRIPT, "version"],
			stdout=PIPE,
			stderr=PIPE,
			cwd=self._workspace,
			env=self._MergeEnvironment(self._Environment()),
			text=True,
		)
		process.stdout.close()                  # before the program writes its first line
		_, error = process.communicate(timeout=60.0)

		self.assertEqual(141, process.returncode)
		self.assertEqual("", error)

	def test_ClosedPipeHelp(self) -> None:
		"""A closed pipe ends a help page quietly with exit code 141, even with an unbuffered *STDOUT*."""
		for command in (["help"], ["help", "add-todo"], []):
			with self.subTest(command=command):
				process = Popen(
					[self._CONSOLE_SCRIPT, *command],
					stdout=PIPE,
					stderr=PIPE,
					cwd=self._workspace,
					env=self._MergeEnvironment({**self._Environment(), "PYTHONUNBUFFERED": "1"}),
					text=True,
				)
				process.stdout.close()          # before the program writes its first line
				_, error = process.communicate(timeout=60.0)

				self.assertEqual(141, process.returncode)
				self.assertEqual("", error)

	def test_Doctor(self) -> None:
		"""``doctor`` finds the schemas and the data directory."""
		self.assertIn("ok:     data directory", self.Ok("doctor"))


class Repositories(FindingsTestcase):
	"""Registering repositories in ``repositories.yaml``."""

	def test_Init(self) -> None:
		"""``init`` registers repositories in order, ``repos`` lists them."""
		self.InitRepositories()
		index = self.Data("repositories")
		self.assertEqual(["T", "VM", "X"], list(index["repositories"]))
		self.assertEqual("pyVHDLModel", index["repositories"]["VM"]["name"])
		self.assertIn("pyVHDLModel", self.Ok("repos"))
		self.assertIn('"name": "pyVHDLModel"', self.Ok("repos", "--format=json"))

	def test_InitRefused(self) -> None:
		"""A used prefix or name, and an invalid prefix, are refused."""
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
		"""``path`` prints the database file."""
		self.InitRepositories()
		self.assertEndsWith(self.Ok("path", "--repo=VM"), "pyVHDLModel.findings.yaml")

	def test_UnregisteredRepository(self) -> None:
		"""An unregistered repository is an error with a hint how to register it."""
		stderr = self.Fails("list", "--repo=nothing")
		self.assertIn("Repository 'nothing' isn't registered.", stderr)
		self.assertIn("findings init --repo=nothing", stderr)


class DataDirectory(FindingsTestcase):
	"""Finding the data directory."""

	def test_SearchedUpwards(self) -> None:
		"""The data directory is found in a parent directory."""
		self.InitRepositories()
		subdirectory = self._workspace / "pyTooling" / "src"
		subdirectory.mkdir(parents=True)
		result = self.Run("repos", workingDirectory=subdirectory)
		self.assertExitCode(result)
		self.assertIn("pyTooling", result.stdout)

	def test_Missing(self) -> None:
		"""Without a data directory, the error says where it was searched."""
		(self._workspace / ".findings").rmdir()
		self.assertIn("No '.findings' folder found", self.Fails("repos"))

	def test_GitWorkingCopySelectsRepository(self) -> None:
		"""Without ``--repo``, the git working copy around the current directory selects the repository."""
		self.InitRepositories()
		(self._workspace / "pyVHDLModel" / ".git").mkdir(parents=True)
		result = self.Run("add-todo", "--title=From inside", workingDirectory=self._workspace / "pyVHDLModel")
		self.assertExitCode(result)
		self.assertEqual("VM1", result.stdout.strip())


class Labels(FindingsTestcase):
	"""The labels declared in ``repositories.yaml``."""

	def setUp(self) -> None:
		"""Register the three test repositories."""
		super().setUp()
		self.InitRepositories()

	def test_Defaults(self) -> None:
		"""A new index declares the default labels, each with a description."""
		self.assertEqual("Something doesn't work as documented or expected.", self.Data("repositories")["labels"]["bug-fix"]["description"])
		self.assertIn("breaking-change  Changes behavior or an API incompatibly", self.Ok("labels"))
		self.assertEqual({"description": "CI pipelines and workflows."}, json_loads(self.Ok("labels", "--format=json"))["ci"])

	def test_Undeclared(self) -> None:
		"""An undeclared label is refused, with a hint how to declare it."""
		stderr = self.Fails("add-todo", "--repo=VM", "--title=x", "--label=uart")
		self.assertIn("label 'uart' isn't declared in repositories.yaml.", stderr)
		self.assertIn("findings add-label uart --description=TEXT", stderr)

	def test_AddAndRemove(self) -> None:
		"""A declared label can be used; a label in use can't be removed."""
		self.Ok("add-label", "uart", "--description=The UART peripheral.")
		self.assertEqual({"description": "The UART peripheral."}, self.Data("repositories")["labels"]["uart"])
		self.Ok("add-todo", "--repo=VM", "--title=x", "--label=uart")
		self.assertIn("Used by: VM1.", self.Fails("remove-label", "uart"))
		self.Ok("update", "VM1", "--remove-label=uart")
		self.Ok("remove-label", "uart")
		self.assertNotIn("uart", self.Data("repositories")["labels"])

	def test_Refused(self) -> None:
		"""A malformed or declared label, and a missing description, are refused."""
		self.assertIn("'UART' isn't a label.", self.Fails("add-label", "UART", "--description=x"))
		self.assertIn("Label 'ci' is declared already.", self.Fails("add-label", "ci", "--description=x"))
		self.Fails("add-label", "uart", expected=2)
