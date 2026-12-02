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
Read-only access to a git working copy's metadata, without calling ``git``.
"""
from pathlib               import Path
from typing                import Optional as Nullable, Self

from pyTooling.Common      import getFullyQualifiedName
from pyTooling.Decorators  import export, readonly
from pyTooling.MetaClasses import ExtendedType


@export
class GitWorkingCopy(metaclass=ExtendedType, slots=True):
	"""
	A git working copy: the directory holding ``.git``.

	``.git`` is either the git directory itself, or - in a submodule and in a worktree added with ``git worktree add`` -
	a file pointing to it: ``gitdir: ../.git/modules/lib``. A worktree's git directory holds only its ``HEAD``; the
	branches, packed references and the configuration are in the *common* directory named by its ``commondir`` file.
	"""

	_directory: Path  #: The working copy's top directory.

	def __init__(self, directory: Path) -> None:
		"""
		Initializes a working copy.

		:param directory:   The working copy's top directory.
		:raises ValueError: If parameter 'directory' is None.
		:raises TypeError:  If parameter 'directory' is not of type :class:`~pathlib.Path`.
		"""
		if directory is None:
			raise ValueError("Parameter 'directory' is None.")
		elif not isinstance(directory, Path):
			ex = TypeError("Parameter 'directory' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(directory)}'.")
			raise ex

		self._directory = directory

	@classmethod
	def Find(cls, start: Path) -> Nullable[Self]:
		"""
		Find the working copy containing a directory.

		:param start:       The directory.
		:returns:           The working copy, or ``None`` if the directory isn't inside one.
		:raises ValueError: If parameter 'start' is None.
		:raises TypeError:  If parameter 'start' is not of type :class:`~pathlib.Path`.
		"""
		if start is None:
			raise ValueError("Parameter 'start' is None.")
		elif not isinstance(start, Path):
			ex = TypeError("Parameter 'start' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(start)}'.")
			raise ex

		start = start.resolve()
		for directory in (start, *start.parents):
			if (directory / ".git").exists():
				return cls(directory)

		return None

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the working copy's top directory (:attr:`_directory`).

		:returns: The directory.
		"""
		return self._directory

	@readonly
	def Name(self) -> str:
		"""
		Read-only property returning the name of the working copy's directory, used as repository name.

		:returns: The directory name.
		"""
		return self._directory.name

	@readonly
	def GitDirectory(self) -> Nullable[Path]:
		"""
		Read-only property returning the git directory: ``.git``, or the directory a ``.git`` file points to.

		:returns: The git directory, or ``None`` if ``.git`` is neither a directory nor a file starting with ``gitdir:``.
		"""
		dotGit = self._directory / ".git"
		if dotGit.is_dir():
			return dotGit
		elif not dotGit.is_file():
			return None

		try:
			content = dotGit.read_text(encoding="utf-8").strip()
		except OSError:
			return None

		if not content.startswith("gitdir:"):
			return None

		gitDirectory = Path(content[len("gitdir:"):].strip())
		if not gitDirectory.is_absolute():
			gitDirectory = self._directory / gitDirectory

		return gitDirectory.resolve()

	@readonly
	def CommonDirectory(self) -> Nullable[Path]:
		"""
		Read-only property returning the git directory holding references and configuration.

		That's the git directory itself, except in a worktree, whose ``commondir`` file names it.

		:returns: The common git directory, or ``None`` if there's no git directory.
		"""
		if (gitDirectory := self.GitDirectory) is None:
			return None

		try:
			commonDirectory = Path((gitDirectory / "commondir").read_text(encoding="utf-8").strip())
		except OSError:
			return gitDirectory

		if not commonDirectory.is_absolute():
			commonDirectory = gitDirectory / commonDirectory

		return commonDirectory.resolve()

	@readonly
	def OriginUrl(self) -> Nullable[str]:
		"""
		Read-only property returning the URL of the ``origin`` remote from the git configuration.

		:returns: The URL, or ``None``.
		"""
		if (commonDirectory := self.CommonDirectory) is None or not (config := commonDirectory / "config").is_file():
			return None

		inOrigin = False
		for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
			line = line.strip()
			if line.startswith("["):
				inOrigin = line.replace(" ", "") == '[remote"origin"]'
			elif inOrigin and line.startswith("url"):
				return line.partition("=")[2].strip()

		return None

	@readonly
	def HeadCommit(self) -> Nullable[str]:
		"""
		Read-only property returning the commit checked out in the working copy, from ``HEAD`` in the git directory.

		A branch is resolved through ``refs/heads`` or ``packed-refs`` in the common directory.

		:returns: The first 12 hex digits of the commit hash, or ``None`` if it can't be read.
		"""
		if (gitDirectory := self.GitDirectory) is None or (commonDirectory := self.CommonDirectory) is None:
			return None

		try:
			head = (gitDirectory / "HEAD").read_text(encoding="utf-8").strip()
			if not head.startswith("ref: "):
				return head[:12]

			reference = head[5:]
			if (referenceFile := commonDirectory / reference).is_file():
				return referenceFile.read_text(encoding="utf-8").strip()[:12]

			for line in (commonDirectory / "packed-refs").read_text(encoding="utf-8").splitlines():
				commit, _, name = line.partition(" ")
				if name == reference:
					return commit[:12]
		except OSError:
			return None

		return None
