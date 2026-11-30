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
"""Unit tests of :mod:`pyFindings.Git`: plain working copies, submodules and worktrees."""
from pathlib           import Path
from tempfile          import TemporaryDirectory

from pyTooling.Testing import Testcase

from pyFindings.Git    import GitWorkingCopy


COMMIT = "3f2a9c1d0e4b5a6978877665544332211aabbccd"
"""A commit hash."""

ORIGIN = "https://github.com/Paebbels/pyFindings.git"
"""URL of the origin remote."""


def CreateGitDirectory(gitDirectory: Path, head: str = "ref: refs/heads/main") -> None:
	"""
	Create a minimal git directory: ``HEAD``, branch ``main`` at :data:`COMMIT` and an ``origin`` remote.

	:param gitDirectory: The directory to create.
	:param head:         Content of ``HEAD``.
	"""
	(gitDirectory / "refs" / "heads").mkdir(parents=True)
	(gitDirectory / "HEAD").write_text(f"{head}\n", encoding="utf-8")
	(gitDirectory / "refs" / "heads" / "main").write_text(f"{COMMIT}\n", encoding="utf-8")
	(gitDirectory / "config").write_text(f'[remote "origin"]\n\turl = {ORIGIN}\n', encoding="utf-8")


class WorkingCopies(Testcase):
	"""The git directory, the checked out commit and the origin remote of the forms a working copy takes."""

	_temporary: TemporaryDirectory[str]  #: The temporary directory of a testcase.
	_root:      Path                     #: Its path.

	def setUp(self) -> None:
		"""Create an empty temporary directory."""
		self._temporary = TemporaryDirectory()
		self._root = Path(self._temporary.name).resolve()

	def tearDown(self) -> None:
		"""Remove the temporary directory."""
		self._temporary.cleanup()

	def test_Plain(self) -> None:
		"""``.git`` is the git directory; ``Find`` searches upwards."""
		CreateGitDirectory(self._root / "repo" / ".git")
		(self._root / "repo" / "src").mkdir()

		workingCopy = GitWorkingCopy.Find(self._root / "repo" / "src")
		self.assertIsNotNone(workingCopy)
		self.assertEqual(self._root / "repo" / ".git", workingCopy.GitDirectory)
		self.assertEqual(COMMIT[:12], workingCopy.HeadCommit)
		self.assertEqual(ORIGIN, workingCopy.OriginUrl)

	def test_Submodule(self) -> None:
		"""A submodule's ``.git`` file points into the parent's ``.git/modules``."""
		CreateGitDirectory(self._root / "parent" / ".git" / "modules" / "lib", head=COMMIT)
		(self._root / "parent" / "lib").mkdir()
		(self._root / "parent" / "lib" / ".git").write_text("gitdir: ../.git/modules/lib\n", encoding="utf-8")

		workingCopy = GitWorkingCopy.Find(self._root / "parent" / "lib")
		self.assertEqual(self._root / "parent" / "lib", workingCopy.Directory)
		self.assertEqual(self._root / "parent" / ".git" / "modules" / "lib", workingCopy.GitDirectory)
		self.assertEqual(COMMIT[:12], workingCopy.HeadCommit)
		self.assertEqual(ORIGIN, workingCopy.OriginUrl)

	def test_Worktree(self) -> None:
		"""A worktree's git directory holds its ``HEAD``; branches and configuration are in the common directory."""
		CreateGitDirectory(self._root / "main" / ".git")
		worktreeGitDirectory = self._root / "main" / ".git" / "worktrees" / "feature"
		worktreeGitDirectory.mkdir(parents=True)
		(worktreeGitDirectory / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
		(worktreeGitDirectory / "commondir").write_text("../..\n", encoding="utf-8")
		(self._root / "feature").mkdir()
		(self._root / "feature" / ".git").write_text(f"gitdir: {worktreeGitDirectory}\n", encoding="utf-8")

		workingCopy = GitWorkingCopy(self._root / "feature")
		self.assertEqual(self._root / "main" / ".git", workingCopy.CommonDirectory)
		self.assertEqual(COMMIT[:12], workingCopy.HeadCommit)
		self.assertEqual(ORIGIN, workingCopy.OriginUrl)

	def test_NoGitDirectory(self) -> None:
		"""A ``.git`` file without ``gitdir:`` leaves commit and remote unknown."""
		(self._root / "broken").mkdir()
		(self._root / "broken" / ".git").write_text("nothing\n", encoding="utf-8")

		workingCopy = GitWorkingCopy(self._root / "broken")
		self.assertIsNone(workingCopy.GitDirectory)
		self.assertIsNone(workingCopy.HeadCommit)
		self.assertIsNone(workingCopy.OriginUrl)
