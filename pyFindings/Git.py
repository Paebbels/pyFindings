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
	def OriginUrl(self) -> Nullable[str]:
		"""
		Read-only property returning the URL of the ``origin`` remote from ``.git/config``.

		:returns: The URL, or ``None``.
		"""
		config = self._directory / ".git" / "config"
		if not config.is_file():
			return None

		inOrigin = False
		for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
			line = line.strip()
			if line.startswith("["):
				inOrigin = line.replace(" ", "") == '[remote"origin"]'
			elif inOrigin and line.startswith("url"):
				return line.partition("=")[2].strip()

		return None
