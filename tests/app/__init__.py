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
Application tests: the ``findings`` program is run as a separate process, as a user or Claude runs it.

The console script ``findings`` must be on ``PATH``: install the package (wheel or ``pip install .``) first.
Every testcase gets its own empty workspace with a ``.findings`` data directory.
"""
from pathlib           import Path
from subprocess        import CompletedProcess
from tempfile          import TemporaryDirectory
from typing            import Any, ClassVar, Optional as Nullable

from ruamel.yaml       import YAML

from pyTooling.Testing import ApplicationTestcase


class FindingsTestcase(ApplicationTestcase):
	"""
	Base-class of the application tests: a temporary workspace and helpers to run the program in it.
	"""

	_CONSOLE_SCRIPT:  ClassVar[str] = "findings"    #: Name of the console script.
	_RUNNABLE_MODULE: ClassVar[str] = "pyFindings"  #: Package run by ``python -m``.

	_temporary: TemporaryDirectory  #: The temporary workspace, removed after each testcase.
	_workspace: Path                #: Its path; holds the data directory ``.findings``.

	def setUp(self) -> None:
		"""
		Create an empty workspace with a ``.findings`` data directory.
		"""
		super().setUp()
		self._temporary = TemporaryDirectory(prefix="findings-")
		self._workspace = Path(self._temporary.name)
		(self._workspace / ".findings").mkdir()

	def tearDown(self) -> None:
		"""
		Remove the workspace.
		"""
		self._temporary.cleanup()
		super().tearDown()

	def _Environment(self) -> dict[str, Nullable[str]]:
		"""
		Return the environment changes for the program: no inherited selection or color setting, a fixed author.

		Everything else - ``PATH``, ``PYTHONPATH`` - is inherited, so the program found is the one installed for the test
		run.

		:returns: Variables to set, or with value ``None``, to remove.
		"""
		return {
			"FINDINGS_DIR":    None,
			"FINDINGS_REPO":   None,
			"CLAUDECODE":      None,
			"FINDINGS_AUTHOR": "test",
			"NO_COLOR":        None,
			"FORCE_COLOR":     None,
		}

	def Run(self, *arguments: str, stdInput: Nullable[str] = None, workingDirectory: Nullable[Path] = None) -> CompletedProcess:
		"""
		Run the console script in the workspace.

		:param arguments:        Command line arguments.
		:param stdInput:         Optional, text for standard input.
		:param workingDirectory: Optional, directory to run in. Default: the workspace.
		:returns:                The completed process.
		"""
		return self.RunEntrypoint(
			*arguments,
			stdInput=stdInput,
			environment=self._Environment(),
			workingDirectory=self._workspace if workingDirectory is None else workingDirectory,
			timeout=60.0,
		)

	def Ok(self, *arguments: str, stdInput: Nullable[str] = None) -> str:
		"""
		Run the console script and expect success.

		:param arguments: Command line arguments.
		:param stdInput:  Optional, text for standard input.
		:returns:         Standard output without the final newline.
		"""
		result = self.Run(*arguments, stdInput=stdInput)
		self.assertExitCode(result, 0)

		return result.stdout.rstrip("\n")

	def Fails(self, *arguments: str, expected: int = 1) -> str:
		"""
		Run the console script and expect an error.

		:param arguments: Command line arguments.
		:param expected:  Optional, the expected exit code. Default: 1.
		:returns:         Standard error.
		"""
		result = self.Run(*arguments)
		self.assertExitCode(result, expected)

		return result.stderr

	def Data(self, name: str, suffix: str = "findings") -> Any:
		"""
		Load a data file of the workspace.

		:param name:   Repository name, or ``repositories`` for the index.
		:param suffix: Optional, ``findings`` or ``archive``. Ignored for the index.
		:returns:      The file's content.
		"""
		fileName = "repositories.yaml" if name == "repositories" else f"{name}.{suffix}.yaml"

		return YAML(typ="rt").load((self._workspace / ".findings" / fileName).read_text(encoding="utf-8"))

	def File(self, name: str) -> Path:
		"""
		Return a file of the data directory.

		:param name: File name.
		:returns:    Its path.
		"""
		return self._workspace / ".findings" / name

	def InitRepositories(self) -> None:
		"""
		Register pyTooling (``T``), pyVHDLModel (``VM``) and CrossRepo (``X``).
		"""
		self.Ok("init", "--repo=pyTooling", "--prefix=T")
		self.Ok("init", "--repo=pyVHDLModel", "--prefix=VM")
		self.Ok("init", "--repo=CrossRepo", "--prefix=X")
