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
A per-repository database of findings, todos and questions, stored as YAML files.

The data directory (see :class:`~pyFindings.Workspace.Workspace`) holds:

* ``repositories.yaml`` - the index mapping ID prefixes to repositories,
* ``<repo>.findings.yaml`` - one database per repository,
* ``<repo>.archive.yaml`` - items moved away by :meth:`~pyFindings.Workspace.Workspace.Renumber`.

IDs carry the repository prefix: ``VM23`` is a finding or todo (one shared counter), ``VM-Q15`` a question.
"""
__author__ =            "Patrick Lehmann"
__email__ =             "Paebbels@gmail.com"
__copyright__ =         "2026-2026, Patrick Lehmann"
__license__ =           "Apache License, Version 2.0"
__version__ =           "0.1.0"
__keywords__ =          ["findings", "todos", "questions", "Claude Code", "AI agents", "YAML"]
__project_url__ =       "https://github.com/Paebbels/pyFindings"
__documentation_url__ = "https://Paebbels.github.io/pyFindings"
__issue_tracker_url__ = "https://GitHub.com/Paebbels/pyFindings/issues"


from pathlib              import Path
from typing               import TYPE_CHECKING, Iterable

from pyTooling.Decorators import export, readonly
from pyTooling.Exceptions import ExceptionBase

if TYPE_CHECKING:
	from pyFindings.Model   import ItemId, Kind


@export
class FindingsException(ExceptionBase):
	"""
	Base-exception of all exceptions raised by pyFindings.

	The program reports such an exception as an error: the message, then each note added with :meth:`add_note` on a
	line of its own. A note says what was given or how to fix the problem.

	A derived exception carries the values it is about as read-only properties, so a caller can react to them without
	parsing the message.
	"""


# --- data directory and files ----------------------------------------------------------------------------------------

@export
class DataDirectoryError(FindingsException):
	"""
	Base-exception of problems with the data directory or one of its files.
	"""


@export
class DataDirectoryNotFoundError(DataDirectoryError):
	"""
	The exception is raised if the data directory doesn't exist, or no ``.findings`` folder was found.
	"""

	_path:            Path  #: The directory given, or where the search started.
	_searchedParents: bool  #: ``True`` if the parents of :attr:`_path` were searched, too.

	def __init__(self, path: Path, searchedParents: bool = False) -> None:
		"""
		Initializes the exception.

		:param path:            The directory given, or where the search started.
		:param searchedParents: Optional, ``True`` if the parents were searched for a ``.findings`` folder.
		"""
		if searchedParents:
			super().__init__(f"No '.findings' folder found in '{path}' or its parents.")
		else:
			super().__init__(f"Data directory '{path}' doesn't exist.")

		self._path = path
		self._searchedParents = searchedParents

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the directory given, or where the search started (:attr:`_path`).

		:returns: The directory.
		"""
		return self._path

	@readonly
	def SearchedParents(self) -> bool:
		"""
		Read-only property to access whether the parents were searched (:attr:`_searchedParents`).

		:returns: ``True`` if the parents were searched.
		"""
		return self._searchedParents


@export
class DataDirectoryLockedError(DataDirectoryError):
	"""
	The exception is raised if the data directory stays locked by another process.
	"""

	_path:    Path   #: The data directory.
	_timeout: float  #: Seconds waited for the lock.

	def __init__(self, path: Path, timeout: float) -> None:
		"""
		Initializes the exception.

		:param path:    The data directory.
		:param timeout: Seconds waited for the lock.
		"""
		super().__init__(f"Data directory '{path}' is locked by another findings process.")

		self._path = path
		self._timeout = timeout

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the data directory (:attr:`_path`).

		:returns: The directory.
		"""
		return self._path

	@readonly
	def Timeout(self) -> float:
		"""
		Read-only property to access the seconds waited for the lock (:attr:`_timeout`).

		:returns: The timeout in seconds.
		"""
		return self._timeout


@export
class DataFileError(DataDirectoryError):
	"""
	The exception is raised if a file of the data directory doesn't exist or can't be written.
	"""

	_path: Path  #: The file.

	def __init__(self, message: str, path: Path) -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param path:    The file.
		"""
		super().__init__(message)

		self._path = path

	@readonly
	def File(self) -> Path:
		"""
		Read-only property to access the file (:attr:`_path`).

		:returns: The file.
		"""
		return self._path


@export
class FileFormatError(DataFileError):
	"""
	The exception is raised if a data file isn't YAML, has no mapping at its root, or states an unknown structure
	version.
	"""


@export
class SchemaResourceError(FindingsException):
	"""
	The exception is raised if a JSON schema can't be read from :mod:`pyFindings.Resources`: the installation is broken.
	"""

	_fileName: str  #: The schema's file name.

	def __init__(self, fileName: str) -> None:
		"""
		Initializes the exception.

		:param fileName: The schema's file name.
		"""
		super().__init__(f"JSON schema '{fileName}' can't be read from pyFindings.Resources.")

		self._fileName = fileName

	@readonly
	def FileName(self) -> str:
		"""
		Read-only property to access the schema's file name (:attr:`_fileName`).

		:returns: The file name.
		"""
		return self._fileName


@export
class ValidationError(FindingsException):
	"""
	The exception is raised if a change would make a data file invalid. Nothing is written then.

	Each problem is attached as a note, followed by the problem's own notes, indented.
	"""

	_problems: list[BaseException]  #: The problems found.

	def __init__(self, problems: Iterable[BaseException]) -> None:
		"""
		Initializes the exception.

		:param problems: The problems found, e.g. :class:`~pyFindings.Validation.ValidationWarning` instances.
		"""
		super().__init__("Change would make the data invalid - nothing was written.")

		self._problems = list(problems)
		for problem in self._problems:
			self.add_note(str(problem))
			if hasattr(problem, "__notes__"):
				for note in problem.__notes__:
					self.add_note(f"  {note}")

	@readonly
	def Problems(self) -> list[BaseException]:
		"""
		Read-only property to access the problems found (:attr:`_problems`).

		:returns: The problems.
		"""
		return self._problems


# --- repositories ----------------------------------------------------------------------------------------------------

@export
class RepositoryError(FindingsException):
	"""
	Base-exception of problems with a repository or prefix.
	"""


@export
class UnknownRepositoryError(RepositoryError):
	"""
	The exception is raised if no repository of that name or prefix is registered.
	"""

	_selector: str  #: The name or prefix given.

	def __init__(self, selector: str, message: str = "") -> None:
		"""
		Initializes the exception.

		:param selector: The name or prefix given.
		:param message:  Optional, the message. Default: ``Repository 'selector' isn't registered.``
		"""
		super().__init__(f"Repository '{selector}' isn't registered." if message == "" else message)

		self._selector = selector

	@readonly
	def Selector(self) -> str:
		"""
		Read-only property to access the name or prefix given (:attr:`_selector`).

		:returns: The name or prefix.
		"""
		return self._selector


@export
class UnknownPrefixError(UnknownRepositoryError):
	"""
	The exception is raised if no repository is registered for a prefix, e.g. the prefix of an ID.
	"""

	def __init__(self, prefix: str) -> None:
		"""
		Initializes the exception.

		:param prefix: The prefix.
		"""
		super().__init__(prefix, f"Repository prefix '{prefix}' isn't registered.")


@export
class NoRepositorySelectedError(RepositoryError):
	"""
	The exception is raised if a command needs a repository, none was given, and the current directory isn't inside a
	git working copy.
	"""

	_directory: Path  #: The directory searched for a working copy.

	def __init__(self, directory: Path) -> None:
		"""
		Initializes the exception.

		:param directory: The directory searched for a working copy.
		"""
		super().__init__("No repository selected: not inside a git working copy.")

		self._directory = directory

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the directory searched for a working copy (:attr:`_directory`).

		:returns: The directory.
		"""
		return self._directory


@export
class RepositoryExistsError(RepositoryError):
	"""
	The exception is raised if a repository of that name, or a database file of that name, exists already.
	"""

	_name: str  #: The repository name.

	def __init__(self, name: str, message: str = "") -> None:
		"""
		Initializes the exception.

		:param name:    The repository name.
		:param message: Optional, the message. Default: ``Repository 'name' is registered already.``
		"""
		super().__init__(f"Repository '{name}' is registered already." if message == "" else message)

		self._name = name

	@readonly
	def Name(self) -> str:
		"""
		Read-only property to access the repository name (:attr:`_name`).

		:returns: The name.
		"""
		return self._name


@export
class PrefixInUseError(RepositoryError):
	"""
	The exception is raised if a prefix belongs to another repository already.
	"""

	_prefix:     str  #: The prefix.
	_repository: str  #: Name of the repository using the prefix.

	def __init__(self, prefix: str, repository: str) -> None:
		"""
		Initializes the exception.

		:param prefix:     The prefix.
		:param repository: Name of the repository using the prefix.
		"""
		super().__init__(f"Prefix '{prefix}' is used by '{repository}' already.")

		self._prefix = prefix
		self._repository = repository

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the prefix (:attr:`_prefix`).

		:returns: The prefix.
		"""
		return self._prefix

	@readonly
	def Repository(self) -> str:
		"""
		Read-only property to access the name of the repository using the prefix (:attr:`_repository`).

		:returns: The repository name.
		"""
		return self._repository


# --- labels ----------------------------------------------------------------------------------------------------------

@export
class LabelError(FindingsException):
	"""
	Base-exception of problems with a label declared in ``repositories.yaml``.
	"""

	_label: str  #: The label.

	def __init__(self, message: str, label: str) -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param label:   The label.
		"""
		super().__init__(message)

		self._label = label

	@readonly
	def Label(self) -> str:
		"""
		Read-only property to access the label (:attr:`_label`).

		:returns: The label.
		"""
		return self._label


@export
class UnknownLabelError(LabelError):
	"""
	The exception is raised if a label isn't declared.
	"""

	def __init__(self, label: str) -> None:
		"""
		Initializes the exception.

		:param label: The label.
		"""
		super().__init__(f"Label '{label}' isn't declared.", label)


@export
class LabelExistsError(LabelError):
	"""
	The exception is raised if a label is declared already.
	"""

	def __init__(self, label: str) -> None:
		"""
		Initializes the exception.

		:param label: The label.
		"""
		super().__init__(f"Label '{label}' is declared already.", label)


@export
class LabelInUseError(LabelError):
	"""
	The exception is raised if a label to be removed is used by items.
	"""

	_users: list["ItemId"]  #: The items using the label.

	def __init__(self, label: str, users: Iterable["ItemId"]) -> None:
		"""
		Initializes the exception.

		:param label: The label.
		:param users: The items using the label.
		"""
		self._users = list(users)
		super().__init__(f"Label '{label}' is used by {len(self._users)} items.", label)

	@readonly
	def Users(self) -> list["ItemId"]:
		"""
		Read-only property to access the items using the label (:attr:`_users`).

		:returns: The IDs of the items.
		"""
		return self._users


# --- items -----------------------------------------------------------------------------------------------------------

@export
class ItemError(FindingsException):
	"""
	Base-exception of problems with an item: it doesn't exist, or an operation doesn't apply to it.
	"""

	_itemId: "ItemId"  #: The item's ID.

	def __init__(self, message: str, itemId: "ItemId") -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param itemId:  The item's ID.
		"""
		super().__init__(message)

		self._itemId = itemId

	@readonly
	def Id(self) -> "ItemId":
		"""
		Read-only property to access the item's ID (:attr:`_itemId`).

		:returns: The ID.
		"""
		return self._itemId


@export
class UnknownItemError(ItemError):
	"""
	The exception is raised if no item has that ID.
	"""

	_path: Path  #: The database file searched.

	def __init__(self, itemId: "ItemId", path: Path) -> None:
		"""
		Initializes the exception.

		:param itemId: The ID.
		:param path:   The database file searched.
		"""
		super().__init__(f"No item {itemId} in '{path.name}'.", itemId)

		self._path = path

	@readonly
	def File(self) -> Path:
		"""
		Read-only property to access the database file searched (:attr:`_path`).

		:returns: The file.
		"""
		return self._path


@export
class WrongKindError(ItemError):
	"""
	The exception is raised if an operation doesn't apply to an item's kind, e.g. ``answer`` on a todo.
	"""

	_kind:     "Kind"  #: The item's kind.
	_expected: str     #: The kinds the operation applies to, for the message.

	def __init__(self, itemId: "ItemId", kind: "Kind", expected: str) -> None:
		"""
		Initializes the exception.

		:param itemId:   The item's ID.
		:param kind:     The item's kind.
		:param expected: The kinds the operation applies to, e.g. ``question`` or ``finding or todo``.
		"""
		super().__init__(f"{itemId} is a {kind}, not a {expected}.", itemId)

		self._kind = kind
		self._expected = expected

	@readonly
	def ItemKind(self) -> "Kind":
		"""
		Read-only property to access the item's kind (:attr:`_kind`).

		:returns: The kind.
		"""
		return self._kind

	@readonly
	def Expected(self) -> str:
		"""
		Read-only property to access the kinds the operation applies to (:attr:`_expected`).

		:returns: The kinds, as written in the message.
		"""
		return self._expected


@export
class ProposalError(ItemError):
	"""
	The exception is raised if a question has no such proposal, the proposal was withdrawn, or no label is left.
	"""

	_label: str  #: The proposal's label.

	def __init__(self, message: str, itemId: "ItemId", label: str) -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param itemId:  The question's ID.
		:param label:   The proposal's label.
		"""
		super().__init__(message, itemId)

		self._label = label

	@readonly
	def Label(self) -> str:
		"""
		Read-only property to access the proposal's label (:attr:`_label`).

		:returns: The label.
		"""
		return self._label


@export
class PipelineError(ItemError):
	"""
	The exception is raised if an item lists a pipeline run already, or doesn't list it.
	"""

	_url: str  #: The pipeline run's URL.

	def __init__(self, message: str, itemId: "ItemId", url: str) -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param itemId:  The item's ID.
		:param url:     The pipeline run's URL.
		"""
		super().__init__(message, itemId)

		self._url = url

	@readonly
	def Url(self) -> str:
		"""
		Read-only property to access the pipeline run's URL (:attr:`_url`).

		:returns: The URL.
		"""
		return self._url


@export
class TargetError(ItemError):
	"""
	The exception is raised if a rollout applies to a repository already, or doesn't apply to it.
	"""

	_prefix: str  #: The repository's prefix.

	def __init__(self, message: str, itemId: "ItemId", prefix: str) -> None:
		"""
		Initializes the exception.

		:param message: The message.
		:param itemId:  The rollout's ID.
		:param prefix:  The repository's prefix.
		"""
		super().__init__(message, itemId)

		self._prefix = prefix

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the repository's prefix (:attr:`_prefix`).

		:returns: The prefix.
		"""
		return self._prefix


# --- values given by a user ------------------------------------------------------------------------------------------

@export
class InvalidValueError(FindingsException, ValueError):
	"""
	The exception is raised if a value given by a user - a title, a status, a priority - is not allowed.

	It belongs to the user interface and the operations of :class:`~pyFindings.Workspace.Workspace`. The data model
	(:mod:`~pyFindings.Model`, :mod:`~pyFindings.Item`, :mod:`~pyFindings.Database`) raises a plain :exc:`ValueError`
	instead; the command line interface converts it into this exception, keeping message and notes.
	"""
