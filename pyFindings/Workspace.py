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
The data directory and every operation on it.

A :class:`Workspace` loads files on demand and changes them in memory. :meth:`Workspace.Change` runs a change while
holding the data directory's lock and commits it: every changed file is validated first - cross-repository references
against the in-memory state - and only if all of them are valid, they are written.
"""
from os                    import environ
from pathlib               import Path
from typing                import Callable, Iterable, Optional as Nullable, TypeVar

from pyTooling.Common      import getFullyQualifiedName
from pyTooling.Decorators  import export, readonly
from pyTooling.MetaClasses import ExtendedType
from pyTooling.Warning     import WarningCollector

from pyFindings            import DataDirectoryLockedError, DataDirectoryNotFoundError, DataFileError, InvalidValueError, \
                                  LabelInUseError, NoRepositorySelectedError, PipelineError, PrefixInUseError, \
                                  RepositoryExistsError, UnknownItemError, UnknownPrefixError, UnknownRepositoryError, \
                                  ValidationError, WrongKindError
from pyFindings.Database   import ARCHIVE_SUFFIX, DATABASE_SUFFIX, INDEX_FILE_NAME, Archive, Database, Repository, \
                                  RepositoryIndex, YAMLFile
from pyFindings.Git        import GitWorkingCopy
from pyFindings.Item       import ITEM_CLASSES, EstimatedItem, IdRewriter, Item, Pipeline, Question, Rollout, WorkItem
from pyFindings.Lock       import FileLock, FileLockError
from pyFindings.Model      import PREFIX_PATTERN, REPOSITORY_NAME_PATTERN, Counter, Effort, ItemId, Kind, Location, \
                                  NextAction, PipelineResult, Priority, RolloutState, Status, Timestamp
from pyFindings.Validation import Validator


__all__ = ["DATA_DIRECTORY_NAME", "LOCK_FILE_NAME", "LOCK_TIMEOUT", "LIST_KEYS"]

DATA_DIRECTORY_NAME = ".findings"
"""Name of the data directory, searched in the current directory and its parents."""

LOCK_FILE_NAME = ".findings.lock"
"""Lock file in the data directory, held while a change is committed."""

LOCK_TIMEOUT = 10.0
"""Seconds to wait for another process holding the lock; a change itself takes a fraction of a second."""

LIST_KEYS = ("labels", "locations", "related-ids", "related-issues", "related-pullrequests")
"""Keys of the list values :meth:`Workspace.Update` adds to and removes from."""

ResultType = TypeVar("ResultType")


@export
class RenumberResult(metaclass=ExtendedType, slots=True):
	"""
	What :meth:`Workspace.Renumber` did, or would do in a dry run.
	"""

	_mapping:  dict[str, str]  #: Old ID to new ID, for every ID that changes.
	_archived: list[str]       #: IDs of the closed items moved to the archive.
	_files:    list[Path]      #: Files that change.

	def __init__(self, mapping: dict[str, str], archived: list[str], files: list[Path]) -> None:
		"""
		Initializes a result.

		:param mapping:  Old ID to new ID, for every ID that changes.
		:param archived: IDs of the closed items moved to the archive.
		:param files:    Files that change.
		"""
		self._mapping =  mapping
		self._archived = archived
		self._files =    files

	@readonly
	def Mapping(self) -> dict[str, str]:
		"""
		Read-only property to access the old-to-new ID mapping (:attr:`_mapping`).

		:returns: Old ID to new ID.
		"""
		return self._mapping

	@readonly
	def Archived(self) -> list[str]:
		"""
		Read-only property to access the IDs of the archived items (:attr:`_archived`).

		:returns: The IDs.
		"""
		return self._archived

	@readonly
	def Files(self) -> list[Path]:
		"""
		Read-only property to access the files that change (:attr:`_files`).

		:returns: The files.
		"""
		return self._files


@export
class Workspace(metaclass=ExtendedType, slots=True):
	"""
	A data directory: ``repositories.yaml``, the databases and archives.
	"""

	_directory: Path                       #: The data directory.
	_validator: Validator                  #: Validates files before they are written.
	_index:     Nullable[RepositoryIndex]  #: The repository index, loaded on first use.
	_databases: dict[str, Database]        #: Loaded databases by repository name.
	_archives:  dict[str, Archive]         #: Loaded archives by repository name.
	_author:    str                        #: Default ``created-by`` value.

	def __init__(self, directory: Path, author: Nullable[str] = None) -> None:
		"""
		Initializes a workspace on a data directory.

		:param directory:                   The data directory.
		:param author:                      Optional, default value of ``created-by``. Default: :meth:`DefaultAuthor`.
		:raises ValueError:                 If parameter 'directory' is None.
		:raises TypeError:                  If parameter 'directory' is not of type :class:`~pathlib.Path`.
		:raises TypeError:                  If parameter 'author' is not of type :class:`str`.
		:raises DataDirectoryNotFoundError: If the data directory doesn't exist.
		"""
		if directory is None:
			raise ValueError("Parameter 'directory' is None.")
		elif not isinstance(directory, Path):
			ex = TypeError("Parameter 'directory' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(directory)}'.")
			raise ex
		elif not directory.is_dir():
			raise DataDirectoryNotFoundError(directory)

		if author is not None and not isinstance(author, str):
			ex = TypeError("Parameter 'author' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(author)}'.")
			raise ex

		self._directory = directory
		self._validator = Validator()
		self._index =     None
		self._databases = {}
		self._archives =  {}
		self._author =    self.DefaultAuthor() if author is None else author

	@classmethod
	def FindDataDirectory(cls, explicit: Nullable[Path] = None, start: Nullable[Path] = None) -> Path:
		"""
		Find the data directory.

		Order: ``explicit``, ``$FINDINGS_DIR``, then the nearest :data:`DATA_DIRECTORY_NAME` folder in ``start`` or one of
		its parents.

		:param explicit:                    Optional, a directory given on the command line.
		:param start:                       Optional, where the upward search starts. Default: the current directory.
		:returns:                           The data directory.
		:raises TypeError:                  If parameter 'explicit' is not of type :class:`~pathlib.Path`.
		:raises TypeError:                  If parameter 'start' is not of type :class:`~pathlib.Path`.
		:raises DataDirectoryNotFoundError: If no data directory is found.
		"""
		for name, value in (
			("explicit", explicit),
			("start",    start)
		):
			if value is not None and not isinstance(value, Path):
				ex = TypeError(f"Parameter '{name}' is not of type 'Path'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex

		if explicit is not None:
			return explicit
		elif (fromEnvironment := environ.get("FINDINGS_DIR", "")) != "":
			return Path(fromEnvironment)

		if start is None:
			start = Path.cwd()

		start = start.resolve()
		for directory in (start, *start.parents):
			if (candidate := directory / DATA_DIRECTORY_NAME).is_dir():
				return candidate

		ex = DataDirectoryNotFoundError(start, searchedParents=True)
		ex.add_note(f"Create one in the workspace root (e.g. mkdir /work/{DATA_DIRECTORY_NAME}), or set FINDINGS_DIR.")
		raise ex

	@classmethod
	def DefaultAuthor(cls) -> str:
		"""
		Return the default ``created-by`` value.

		:returns: ``$FINDINGS_AUTHOR``, else ``claude`` inside Claude Code (``$CLAUDECODE`` is ``1``), else ``$USER``,
		          else ``human``.
		"""
		if (author := environ.get("FINDINGS_AUTHOR", "")) != "":
			return author
		elif environ.get("CLAUDECODE") == "1":
			return "claude"

		return environ.get("USER", "") or "human"

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the data directory (:attr:`_directory`).

		:returns: The data directory.
		"""
		return self._directory

	@readonly
	def Author(self) -> str:
		"""
		Read-only property to access the default ``created-by`` value (:attr:`_author`).

		:returns: The author.
		"""
		return self._author

	@readonly
	def Index(self) -> RepositoryIndex:
		"""
		Read-only property to access the repository index, loaded on first use (:attr:`_index`).

		An index that doesn't exist yet starts empty.

		:returns: The index.
		"""
		if self._index is None:
			path = self._directory / INDEX_FILE_NAME
			self._index = RepositoryIndex.Load(path, parent=self) if path.exists() else RepositoryIndex(path, parent=self)

		return self._index

	# --- changing and committing ---------------------------------------------------------------------------------------

	def Change(self, action: Callable[[], ResultType]) -> ResultType:
		"""
		Run a change while holding the data directory's lock, then commit it.

		:param action:                    The change.
		:returns:                         The action's result.
		:raises DataDirectoryLockedError: If another process holds the lock for longer than :data:`LOCK_TIMEOUT` seconds.
		:raises ValidationError:          If the change would make a file invalid; nothing is written then.
		"""
		try:
			lock = FileLock(self._directory / LOCK_FILE_NAME, LOCK_TIMEOUT)
			lock.__enter__()
		except FileLockError as cause:
			ex = DataDirectoryLockedError(self._directory, LOCK_TIMEOUT)
			ex.add_note(f"Waited {LOCK_TIMEOUT} seconds. A change takes a fraction of a second, so the lock may be stale.")
			raise ex from cause

		try:
			result = action()
			self.Commit()
		finally:
			lock.__exit__()

		return result

	def _ForeignIds(self, prefix: str) -> Nullable[set[str]]:
		"""
		Return the IDs of a repository, including uncommitted changes.

		:param prefix: The repository prefix.
		:returns:      The IDs, or ``None`` for an unknown prefix or a missing database.
		"""
		if (repository := self.Index.GetByPrefix(prefix)) is None:
			return None
		elif repository.Name not in self._databases and not self.DatabasePath(repository.Name).exists():
			return None

		return self.GetDatabase(repository.Name).Ids()

	def Validate(self, file: YAMLFile) -> None:
		"""
		Validate a file in its current, possibly uncommitted state.

		The problems are raised as :class:`~pyFindings.Validation.ValidationWarning` to the current
		:class:`~pyTooling.Warning.WarningCollector`.

		:param file:        The index, a database or an archive.
		:raises ValueError: If parameter 'file' is None.
		:raises TypeError:  If parameter 'file' is not of type :class:`~pyFindings.Database.YAMLFile`.
		"""
		if file is None:
			raise ValueError("Parameter 'file' is None.")
		elif isinstance(file, Database):
			self._validator.ValidateDatabase(file, self.Index, self._ForeignIds)
		elif isinstance(file, RepositoryIndex):
			self._validator.ValidateIndex(file)
		elif isinstance(file, Archive):
			self._validator.ValidateArchive(file)
		else:
			ex = TypeError("Parameter 'file' is not of type 'YAMLFile'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(file)}'.")
			raise ex

	def Commit(self) -> list[Path]:
		"""
		Validate and write every changed file. Nothing is written unless all changed files are valid.

		:returns:                The files written.
		:raises ValidationError: If a changed file would be invalid. |br|
		                         A note per problem names the file and the place in it; the problem's own notes follow,
		                         indented.
		"""
		dirty: list[YAMLFile] = []
		if self._index is not None and self._index.IsDirty:
			dirty.append(self._index)
		# validation may load further databases (cross-repository references), so iterate over copies
		dirty.extend(database for database in list(self._databases.values()) if database.IsDirty)
		dirty.extend(archive for archive in list(self._archives.values()) if archive.IsDirty)

		with WarningCollector() as problems:
			for file in dirty:
				self.Validate(file)

		if len(problems) > 0:
			raise ValidationError(problems)

		for file in dirty:
			file.Write()

		return [file.Path for file in dirty]

	# --- repositories and databases ----------------------------------------------------------------------------------

	def DatabasePath(self, name: str) -> Path:
		"""
		Return the database file of a repository.

		:param name: Repository name.
		:returns:    Path of ``<name>.findings.yaml``.
		"""
		return self._directory / f"{name}{DATABASE_SUFFIX}"

	def ArchivePath(self, name: str) -> Path:
		"""
		Return the archive file of a repository.

		:param name: Repository name.
		:returns:    Path of ``<name>.archive.yaml``.
		"""
		return self._directory / f"{name}{ARCHIVE_SUFFIX}"

	def GetDatabase(self, name: str) -> Database:
		"""
		Return a repository's database, loading it on first use.

		:param name:           Repository name.
		:returns:              The database.
		:raises DataFileError: If the database file is missing.
		"""
		if (database := self._databases.get(name)) is None:
			path = self.DatabasePath(name)
			if not path.exists():
				ex = DataFileError(f"Database '{path}' is missing.", path)
				ex.add_note(f"'{name}' is registered in {INDEX_FILE_NAME}.")
				raise ex

			database = Database.Load(path, parent=self)
			self._databases[name] = database

		return database

	def GetArchive(self, database: Database) -> Archive:
		"""
		Return a repository's archive, loading or starting it on first use.

		:param database: The repository's database.
		:returns:        The archive.
		"""
		if (archive := self._archives.get(database.Name)) is None:
			path = self.ArchivePath(database.Name)
			archive = Archive.Load(path, parent=self) if path.exists() else Archive(path, database.Name, database.Prefix, parent=self)
			self._archives[database.Name] = archive

		return archive

	def AllDatabases(self) -> list[Database]:
		"""
		Return the databases of all registered repositories, sorted by prefix.

		:returns: The databases whose files exist.
		"""
		return [
			self.GetDatabase(repository.Name)
			for prefix, repository in sorted(self.Index.Repositories.items())
			if repository.Name in self._databases or self.DatabasePath(repository.Name).exists()
		]

	def DatabaseOfPrefix(self, prefix: str) -> Database:
		"""
		Return the database of a prefix.

		:param prefix:              The prefix.
		:returns:                   The database.
		:raises UnknownPrefixError: If the prefix isn't registered.
		"""
		if (repository := self.Index.GetByPrefix(prefix)) is None:
			ex = UnknownPrefixError(prefix)
			ex.add_note(f"Registered: {', '.join(sorted(self.Index.Repositories)) or 'none'}. See: findings repos")
			raise ex

		return self.GetDatabase(repository.Name)

	def ResolveRepository(self, selector: Nullable[str], start: Nullable[Path] = None) -> Database:
		"""
		Return the database a command without an ID works on.

		Order: ``selector``, ``$FINDINGS_REPO``, then the git working copy containing ``start``.

		:param selector:                   Optional, a repository name or prefix.
		:param start:                      Optional, where the search for a git working copy starts. Default: current directory.
		:returns:                          The database.
		:raises TypeError:                 If parameter 'selector' is not of type :class:`str`.
		:raises NoRepositorySelectedError: If no repository is given and the directory isn't inside a git working copy.
		:raises UnknownRepositoryError:    If the repository isn't registered.
		"""
		if selector is not None and not isinstance(selector, str):
			ex = TypeError("Parameter 'selector' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(selector)}'.")
			raise ex

		if selector is None and (fromEnvironment := environ.get("FINDINGS_REPO", "")) != "":
			selector = fromEnvironment
		if selector is None:
			directory = Path.cwd() if start is None else start
			if (workingCopy := GitWorkingCopy.Find(directory)) is None:
				error = NoRepositorySelectedError(directory)
				error.add_note("Use --repo=NAME|PREFIX or set FINDINGS_REPO.")
				raise error

			selector = workingCopy.Name

		if (repository := self.Index.Lookup(selector)) is None:
			ex = UnknownRepositoryError(selector)
			ex.add_note(f"Register it with: findings init --repo={selector} --prefix=XY")
			raise ex

		return self.GetDatabase(repository.Name)

	def Init(self, name: str, prefix: str, path: Nullable[Path] = None, remote: Nullable[str] = None) -> Database:
		"""
		Register a repository and create its empty database.

		Without ``path``, a git working copy named like the repository next to the data directory is used, if there is
		one. Without ``remote``, the URL of the working copy's ``origin`` is read from ``.git/config``.

		:param name:                   Repository name.
		:param prefix:                 Its ID prefix.
		:param path:                   Optional, local path of the git working copy; ``None`` for a repository without one,
		                               like a cross-repository collection.
		:param remote:                 Optional, URL of the upstream remote.
		:returns:                      The new database.
		:raises ValueError:            If parameter 'name' is None.
		:raises TypeError:             If parameter 'name' is not of type :class:`str`.
		:raises InvalidValueError:     If parameter 'name' isn't a repository name.
		:raises ValueError:            If parameter 'prefix' is None.
		:raises TypeError:             If parameter 'prefix' is not of type :class:`str`.
		:raises InvalidValueError:     If parameter 'prefix' isn't 1 to 6 upper-case letters.
		:raises TypeError:             If parameter 'path' is not of type :class:`~pathlib.Path`.
		:raises RepositoryExistsError: If the name is registered already, or the database file exists.
		:raises PrefixInUseError:      If the prefix is registered already.
		"""
		if name is None:
			raise ValueError("Parameter 'name' is None.")
		elif not isinstance(name, str):
			ex = TypeError("Parameter 'name' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(name)}'.")
			raise ex
		elif REPOSITORY_NAME_PATTERN.fullmatch(name) is None:
			ex = InvalidValueError(f"'{name}' isn't a repository name.")
			ex.add_note("Use letters, digits, '.', '_' and '-'.")
			raise ex

		if prefix is None:
			raise ValueError("Parameter 'prefix' is None.")
		elif not isinstance(prefix, str):
			ex = TypeError("Parameter 'prefix' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(prefix)}'.")
			raise ex
		elif PREFIX_PATTERN.fullmatch(prefix) is None:
			ex = InvalidValueError(f"'{prefix}' isn't a repository prefix.")
			ex.add_note("Use 1 to 6 upper-case letters, e.g. VM.")
			raise ex

		if path is not None and not isinstance(path, Path):
			ex = TypeError("Parameter 'path' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(path)}'.")
			raise ex

		if self.Index.Lookup(name) is not None:
			raise RepositoryExistsError(name)
		elif (other := self.Index.GetByPrefix(prefix)) is not None:
			raise PrefixInUseError(prefix, other.Name)
		elif (databasePath := self.DatabasePath(name)).exists():
			error = RepositoryExistsError(name, f"File '{databasePath}' exists, but isn't registered.")
			error.add_note("Register it by hand in repositories.yaml, or remove it.")
			raise error

		if path is None and ((candidate := self._directory.resolve().parent / name) / ".git").exists():
			path = candidate
		if remote is None and path is not None:
			remote = GitWorkingCopy(path).OriginUrl

		self.Index.Register(Repository(prefix, name, path, remote))
		database = Database(databasePath, name, prefix, path, remote, parent=self)
		self._databases[name] = database

		return database

	def RemoveLabel(self, label: str) -> None:
		"""
		Remove the declaration of a label that no item uses.

		:param label:              The label.
		:raises LabelInUseError:   If items use the label. |br|
		                           The note lists the items using it.
		:raises UnknownLabelError: If the label isn't declared.
		"""
		users = [item.Id for database in self.AllDatabases() for item in database.Items() if label in item.Labels]
		if len(users) > 0:
			ex = LabelInUseError(label, users)
			ex.add_note(f"Used by: {', '.join(str(user) for user in users)}.")
			ex.add_note(f"Remove it first, e.g. findings update {users[0]} --remove-label={label}")
			raise ex

		self.Index.RemoveLabel(label)

	# --- locating items ----------------------------------------------------------------------------------------------

	def Locate(self, itemId: ItemId) -> Item:
		"""
		Find an item by ID in the database of its prefix.

		:param itemId:              The ID.
		:returns:                   The item.
		:raises ValueError:         If parameter 'itemId' is None.
		:raises TypeError:          If parameter 'itemId' is not of type :class:`~pyFindings.Model.ItemId`.
		:raises UnknownPrefixError: If the ID's prefix isn't registered.
		:raises UnknownItemError:   If no such item exists. |br|
		                            A note per event tells what renumbering did to the ID.
		"""
		if itemId is None:
			raise ValueError("Parameter 'itemId' is None.")
		elif not isinstance(itemId, ItemId):
			ex = TypeError("Parameter 'itemId' is not of type 'ItemId'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(itemId)}'.")
			raise ex

		database = self.DatabaseOfPrefix(itemId.Prefix)
		if (item := database.GetItem(itemId)) is not None:
			return item

		ex = UnknownItemError(itemId, database.Path)
		for event in self.History(itemId):
			ex.add_note(event)
		raise ex

	def _LocateKind(self, itemId: ItemId, itemType: type[Item], what: str) -> Item:
		"""
		Find an item and check its type.

		:param itemId:            The ID.
		:param itemType:          The class the item must be an instance of.
		:param what:              The kind for the message, e.g. ``question``.
		:returns:                 The item.
		:raises UnknownItemError: If the item doesn't exist.
		:raises WrongKindError:   If the item is of another kind.
		"""
		if not isinstance(item := self.Locate(itemId), itemType):
			raise WrongKindError(itemId, item.KIND, what)

		return item

	def History(self, itemId: ItemId) -> list[str]:
		"""
		Describe what renumbering runs did to an ID.

		:param itemId: The ID.
		:returns:      One sentence per event, newest first.
		"""
		if (repository := self.Index.GetByPrefix(itemId.Prefix)) is None or not self.ArchivePath(repository.Name).exists():
			return []

		return self.GetArchive(self.GetDatabase(repository.Name)).History(itemId)

	def FindArchived(self, itemId: ItemId) -> Nullable[Item]:
		"""
		Return an archived item by its old ID.

		:param itemId: The ID before archiving.
		:returns:      The archived item, or ``None``.
		"""
		if (repository := self.Index.GetByPrefix(itemId.Prefix)) is None or not self.ArchivePath(repository.Name).exists():
			return None

		return self.GetArchive(self.GetDatabase(repository.Name)).FindArchived(itemId)

	def _Relate(self, itemId: ItemId, otherIds: Iterable[ItemId], add: bool) -> None:
		"""
		Add or remove the back-references of an item in the items it relates to.

		:param itemId:   The item whose related IDs changed.
		:param otherIds: The IDs added to or removed from it.
		:param add:      ``True`` to add the back-reference, ``False`` to remove it.
		"""
		for otherId in otherIds:
			other = self.Locate(otherId)
			related = other.RelatedIds
			if add and itemId not in related:
				other.RelatedIds = [*related, itemId]
			elif not add and itemId in related:
				other.RelatedIds = [relatedId for relatedId in related if relatedId != itemId]
			else:
				continue

			other.Touch()

	# --- items ---------------------------------------------------------------------------------------------------------

	def _PinLocations(self, prefix: str, locations: Iterable[str]) -> list[str]:
		"""
		Pin code locations without a commit to the commit checked out in the repository's working copy.

		:param prefix:    The repository's prefix.
		:param locations: The locations.
		:returns:         The locations; unchanged if the working copy isn't known or its commit can't be read.
		"""
		parsed = [Location.Parse(location) for location in locations]
		commit = None
		if (repository := self.Index.GetByPrefix(prefix)) is not None and (workingCopy := repository.WorkingCopy) is not None:
			if (workingCopy / ".git").is_dir():
				commit = GitWorkingCopy(workingCopy).HeadCommit

		return [str(location if location.Commit is not None or commit is None else location.WithCommit(commit)) for location in parsed]

	def AddItem(
		self,
		database:     Database,
		kind:         Kind,
		title:        str,
		status:       Nullable[Status] = None,
		priority:     Nullable[Priority] = None,
		labels:       Nullable[Iterable[str]] = None,
		description:  Nullable[str] = None,
		locations:    Nullable[Iterable[str]] = None,
		relatedIds:   Nullable[Iterable[ItemId]] = None,
		issues:       Nullable[Iterable[str]] = None,
		pullRequests: Nullable[Iterable[str]] = None,
		proposals:    Nullable[Iterable[str]] = None,
		author:       Nullable[str] = None,
		effort:       Nullable[Effort] = None,
		targets:      Nullable[Iterable[str]] = None,
	) -> Item:
		"""
		Create a finding, todo or question.

		:param database:            The repository's database.
		:param kind:                The kind of item.
		:param title:               One-line title.
		:param status:              Optional, initial status. Default: ``open``.
		:param priority:            Optional, priority. Default: ``medium``.
		:param labels:              Optional, labels.
		:param description:         Optional, Markdown description.
		:param locations:           Optional, code locations ``path[:line[-line]][@commit]``. A location without a commit
		                            is pinned to the commit checked out in the repository's working copy, if it is known.
		:param relatedIds:          Optional, related items, also of other repositories; back-references are added.
		:param issues:              Optional, related issues.
		:param pullRequests:        Optional, related pull requests.
		:param proposals:           Optional, titles of proposals (questions only); labelled A, B, C ...
		:param author:              Optional, ``created-by``. Default: the workspace's :attr:`Author`.
		:param effort:              Optional, estimated effort (findings, todos and rollouts).
		:param targets:             Optional, prefixes of the repositories a rollout applies to (rollouts only).
		:returns:                   The new item.
		:raises ValueError:         If parameter 'database' is None.
		:raises TypeError:          If parameter 'database' is not of type :class:`~pyFindings.Database.Database`.
		:raises ValueError:         If parameter 'kind' is None.
		:raises TypeError:          If parameter 'kind' is not of type :class:`~pyFindings.Model.Kind`.
		:raises InvalidValueError:  If proposals are given for a finding or todo.
		:raises InvalidValueError:  If an effort is given for a question.
		:raises InvalidValueError:  If target repositories are given for another kind than a rollout.
		:raises UnknownPrefixError: If a target repository isn't registered.
		"""
		if database is None:
			raise ValueError("Parameter 'database' is None.")
		elif not isinstance(database, Database):
			ex = TypeError("Parameter 'database' is not of type 'Database'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(database)}'.")
			raise ex

		if kind is None:
			raise ValueError("Parameter 'kind' is None.")
		elif not isinstance(kind, Kind):
			ex = TypeError("Parameter 'kind' is not of type 'Kind'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(kind)}'.")
			raise ex

		proposalList = [] if proposals is None else list(proposals)
		if proposalList and kind is not Kind.Question:
			raise InvalidValueError(f"A {kind} has no proposals; only questions have.")

		relatedIdList = [] if relatedIds is None else list(dict.fromkeys(relatedIds))
		locationList = [] if locations is None else self._PinLocations(database.Prefix, locations)
		item = ITEM_CLASSES[kind](
			database.AllocateId(kind), title, status, priority, labels, description, locationList, relatedIdList, issues,
			pullRequests, self._author if author is None else author
		)
		if isinstance(item, Question):
			for proposal in proposalList:
				item.AddProposal(proposal)
		if effort is not None:
			if not isinstance(item, EstimatedItem):
				raise InvalidValueError(f"A {kind} has no effort estimate.")

			item.Effort = effort
		if targets is not None:
			targetList = list(targets)
			if targetList and not isinstance(item, Rollout):
				raise InvalidValueError(f"A {kind} applies to no repositories; only rollouts do.")

			for prefix in targetList:
				self.DatabaseOfPrefix(prefix)
				assert isinstance(item, Rollout)
				item.AddTarget(prefix)

		database.AddItem(item)
		self._Relate(item.Id, relatedIdList, add=True)

		return item

	def Update(
		self,
		itemId:      ItemId,
		title:       Nullable[str] = None,
		description: Nullable[str] = None,
		priority:    Nullable[Priority] = None,
		status:      Nullable[Status] = None,
		answer:      Nullable[str] = None,
		effort:      Nullable[Effort] = None,
		add:         Nullable[dict[str, list[str]]] = None,
		remove:      Nullable[dict[str, list[str]]] = None,
	) -> Item:
		"""
		Change an item. Only given values change.

		:param itemId:             The item.
		:param title:              Optional, new title.
		:param description:        Optional, new Markdown description; an empty text removes it.
		:param priority:           Optional, new priority.
		:param status:             Optional, new status of the item's kind.
		:param answer:             Optional, new answer (questions only).
		:param effort:             Optional, new effort estimate (findings, todos and rollouts).
		:param add:                Optional, values to add, by list key (:data:`LIST_KEYS`). Locations are pinned to a
		                           commit like in :meth:`AddItem`.
		:param remove:             Optional, values to remove, by list key. A location without a commit removes the
		                           location with any commit.
		:returns:                  The item.
		:raises UnknownItemError:  If the item doesn't exist.
		:raises WrongKindError:    If an answer is given for another kind than a question, or an effort for a question.
		:raises InvalidValueError: If a value isn't allowed.
		"""
		item = self.Locate(itemId)
		if title is not None:
			item.Title = title
		if description is not None:
			item.Description = description
		if priority is not None:
			item.Priority = priority
		if status is not None:
			if not isinstance(status, item.KIND.StatusType):
				ex = InvalidValueError(f"'{status}' is not a {item.KIND.StatusType.Description()}.")
				ex.add_note(f"Allowed values: {', '.join(item.KIND.StatusType)}.")
				raise ex

			item.Status = status
		if answer is not None:
			if not isinstance(item, Question):
				raise WrongKindError(itemId, item.KIND, "question")

			item.Answer = answer
		if effort is not None:
			if not isinstance(item, EstimatedItem):
				raise WrongKindError(itemId, item.KIND, "finding, todo or rollout")

			item.Effort = effort

		add =    {} if add is None else add
		remove = {} if remove is None else remove
		for key in set(add) | set(remove):
			if key not in LIST_KEYS:
				keyError = ValueError(f"Parameter 'add' or 'remove' has an unknown key '{key}'.")
				keyError.add_note(f"Known keys: {', '.join(LIST_KEYS)}.")
				raise keyError

			added =   add.get(key, [])
			removed = remove.get(key, [])
			if key == "locations":
				added =   self._PinLocations(itemId.Prefix, added)
				removed = [*removed, *(str(Location.Parse(value).WithoutCommit()) for value in removed)]

			values = [str(value) for value in item.YAMLNode.get(key) or ()]
			for value in added:
				if value not in values:
					values.append(value)
			values = [value for value in values if value not in removed and value.partition("@")[0] not in removed]
			if key == "labels":
				item.Labels = values
			elif key == "locations":
				item.Locations = values
			elif key == "related-issues":
				item.Issues = values
			elif key == "related-pullrequests":
				item.PullRequests = values
			else:
				item.RelatedIds = [ItemId.Parse(value) for value in values]

		item.Touch()
		self._Relate(item.Id, [ItemId.Parse(value) for value in add.get("related-ids", [])], add=True)
		self._Relate(item.Id, [ItemId.Parse(value) for value in remove.get("related-ids", [])], add=False)

		return item

	def Close(self, itemId: ItemId, status: Nullable[Status] = None) -> Status:
		"""
		Close an item.

		:param itemId:             The item.
		:param status:             Optional, the closed status. Default: ``resolved``, ``done`` or ``obsolete`` by kind.
		:returns:                  The status set.
		:raises InvalidValueError: If the status isn't a closed one.
		"""
		item = self.Locate(itemId)
		if status is None:
			status = item.KIND.CloseStatus
		elif not status.IsClosed:
			ex = InvalidValueError(f"'{status}' doesn't close an item.")
			ex.add_note(f"Closed statuses of a {item.KIND}: {', '.join(value for value in item.KIND.StatusType if value.IsClosed)}.")
			raise ex

		self.Update(itemId, status=status)

		return status

	def Promote(self, findingId: ItemId, title: Nullable[str] = None, priority: Nullable[Priority] = None) -> Item:
		"""
		Create a todo for a finding; both are linked.

		:param findingId:       The finding.
		:param title:           Optional, title of the todo. Default: the finding's title.
		:param priority:        Optional, priority of the todo. Default: the finding's priority.
		:returns:               The todo.
		:raises WrongKindError: If the item isn't a finding.
		"""
		finding = self.Locate(findingId)
		if finding.KIND is not Kind.Finding:
			raise WrongKindError(findingId, finding.KIND, "finding")

		return self.AddItem(
			self.DatabaseOfPrefix(findingId.Prefix), Kind.Todo,
			title=finding.Title if title is None else title,
			priority=finding.Priority if priority is None else priority,
			labels=finding.Labels,
			effort=finding.Effort if isinstance(finding, EstimatedItem) else None,
			description=f"Follow-up of {findingId}.",
			relatedIds=[findingId],
		)

	def Delete(self, itemId: ItemId) -> None:
		"""
		Delete an item and every reference to it. Its number isn't given out again.

		:param itemId: The item.
		"""
		item = self.Locate(itemId)
		self._Relate(itemId, item.RelatedIds, add=False)
		self.DatabaseOfPrefix(itemId.Prefix).RemoveItem(item)

	# --- questions -----------------------------------------------------------------------------------------------------

	def _LocateQuestion(self, itemId: ItemId) -> Question:
		"""
		Find a question.

		:param itemId:            The ID.
		:returns:                 The question.
		:raises UnknownItemError: If the item doesn't exist.
		:raises WrongKindError:   If the item isn't a question.
		"""
		question = self._LocateKind(itemId, Question, "question")
		assert isinstance(question, Question)

		return question

	def AddProposal(self, questionId: ItemId, title: str, description: Nullable[str] = None) -> str:
		"""
		Add a proposal to a question.

		:param questionId:  The question.
		:param title:       One-line title of the proposal.
		:param description: Optional, Markdown description.
		:returns:           The new label (A, B, C ...).
		"""
		question = self._LocateQuestion(questionId)
		proposal = question.AddProposal(title, description)
		question.Touch()

		return proposal.Label

	def UpdateProposal(self, questionId: ItemId, label: str, title: Nullable[str] = None, description: Nullable[str] = None) -> None:
		"""
		Change a proposal.

		:param questionId:  The question.
		:param label:       The proposal's label.
		:param title:       Optional, new title.
		:param description: Optional, new Markdown description; an empty text removes it.
		"""
		question = self._LocateQuestion(questionId)
		proposal = question.GetProposal(label)
		if title is not None:
			proposal.Title = title
		if description is not None:
			proposal.Description = description
		question.Touch()

	def WithdrawProposal(self, questionId: ItemId, label: str) -> None:
		"""
		Withdraw a proposal. Its label isn't reused; a recommendation of it is removed.

		:param questionId: The question.
		:param label:      The proposal's label.
		"""
		question = self._LocateQuestion(questionId)
		question.WithdrawProposal(label)
		question.Touch()

	def Recommend(self, questionId: ItemId, label: str, reason: Nullable[str]) -> None:
		"""
		Recommend a proposal.

		:param questionId: The question.
		:param label:      The recommended proposal's label.
		:param reason:     Markdown text: why this proposal.
		"""
		question = self._LocateQuestion(questionId)
		question.Recommend(label, reason)
		question.Touch()

	def Answer(self, questionId: ItemId, chosen: Nullable[str], answer: Nullable[str], answeredBy: str) -> None:
		"""
		Record the answer to a question and close it as ``answered``.

		:param questionId: The question.
		:param chosen:     Optional, label of the chosen proposal.
		:param answer:     Optional, Markdown answer.
		:param answeredBy: Who answered.
		"""
		question = self._LocateQuestion(questionId)
		question.SetAnswer(chosen, answer, answeredBy)
		question.Touch()

	def MarkAsked(self, questionIds: Iterable[ItemId]) -> None:
		"""
		Record that questions were presented now. Their content - and ``last-updated-at`` - doesn't change.

		:param questionIds: The questions.
		"""
		for questionId in questionIds:
			self._LocateQuestion(questionId).MarkAsked()

	# --- pipelines -----------------------------------------------------------------------------------------------------

	def _LocateWorkItem(self, itemId: ItemId) -> WorkItem:
		"""
		Find a finding or todo.

		:param itemId:            The ID.
		:returns:                 The finding or todo.
		:raises UnknownItemError: If the item doesn't exist.
		:raises WrongKindError:   If the item is a question.
		"""
		item = self._LocateKind(itemId, WorkItem, "finding or todo")
		assert isinstance(item, WorkItem)

		return item

	def AddPipeline(
		self,
		itemId:     ItemId,
		url:        str,
		result:     PipelineResult,
		nextAction: Nullable[NextAction] = None,
		comment:    Nullable[str] = None
	) -> None:
		"""
		Add an investigated CI run to a finding or todo.

		:param itemId:         The finding or todo.
		:param url:            The run's URL; identifies the entry.
		:param result:         The run's result.
		:param nextAction:     Optional, what to do next.
		:param comment:        Optional, Markdown comment.
		:raises PipelineError: If the item is a question, or lists the run already.
		"""
		item = self._LocateWorkItem(itemId)
		item.AddPipeline(Pipeline(url, result, nextAction, comment))
		item.Touch()

	def UpdatePipeline(
		self,
		itemId:     ItemId,
		url:        str,
		result:     Nullable[PipelineResult] = None,
		nextAction: Nullable[NextAction] = None,
		comment:    Nullable[str] = None
	) -> None:
		"""
		Update an investigated CI run of a finding or todo; ``checked-at`` is set to now.

		:param itemId:         The finding or todo.
		:param url:            The run's URL.
		:param result:         Optional, the new result.
		:param nextAction:     Optional, what to do next.
		:param comment:        Optional, Markdown comment; an empty text removes it.
		:raises PipelineError: If the item is a question, or doesn't list the run.
		"""
		item = self._LocateWorkItem(itemId)
		if (pipeline := item.GetPipeline(url)) is None:
			ex = PipelineError(f"{itemId} doesn't list pipeline '{url}'.", itemId, url)
			ex.add_note("Use 'add-pipeline' to add it.")
			raise ex

		if result is not None:
			pipeline.Result = result
		if nextAction is not None:
			pipeline.NextAction = nextAction
		if comment is not None:
			pipeline.Comment = comment
		pipeline.MarkChecked()
		item.Touch()

	def RemovePipeline(self, itemId: ItemId, url: str) -> None:
		"""
		Remove an investigated CI run from a finding or todo.

		:param itemId:         The finding or todo.
		:param url:            The run's URL.
		:raises PipelineError: If the item doesn't list the run.
		"""
		item = self._LocateWorkItem(itemId)
		item.RemovePipeline(url)
		item.Touch()

	# --- rollouts ------------------------------------------------------------------------------------------------------

	def _LocateRollout(self, itemId: ItemId) -> Rollout:
		"""
		Find a rollout.

		:param itemId:            The ID.
		:returns:                 The rollout.
		:raises UnknownItemError: If the item doesn't exist.
		:raises WrongKindError:   If the item isn't a rollout.
		"""
		rollout = self._LocateKind(itemId, Rollout, "rollout")
		assert isinstance(rollout, Rollout)

		return rollout

	def AddTargets(self, rolloutId: ItemId, prefixes: Iterable[str]) -> None:
		"""
		Add repositories to a rollout, in state ``pending``.

		:param rolloutId:           The rollout.
		:param prefixes:            The repositories' prefixes.
		:raises UnknownPrefixError: If a repository isn't registered.
		:raises TargetError:        If the rollout applies to a repository already.
		"""
		rollout = self._LocateRollout(rolloutId)
		for prefix in prefixes:
			self.DatabaseOfPrefix(prefix)
			rollout.AddTarget(prefix)
		rollout.Touch()

	def RemoveTarget(self, rolloutId: ItemId, prefix: str) -> None:
		"""
		Remove a repository from a rollout.

		:param rolloutId:    The rollout.
		:param prefix:       The repository's prefix.
		:raises TargetError: If the rollout doesn't apply to the repository.
		"""
		rollout = self._LocateRollout(rolloutId)
		rollout.RemoveTarget(prefix)
		rollout.Touch()

	def UpdateTarget(
		self,
		rolloutId:      ItemId,
		prefix:         str,
		state:          Nullable[RolloutState] = None,
		branch:         Nullable[str] = None,
		pullRequest:    Nullable[str] = None,
		comment:        Nullable[str] = None,
		pipelineUrl:    Nullable[str] = None,
		pipelineResult: Nullable[PipelineResult] = None,
		nextAction:     Nullable[NextAction] = None
	) -> Rollout:
		"""
		Change a rollout in one repository; only given values change. The rollout's status follows (see
		:meth:`~pyFindings.Item.Rollout.UpdateStatus`).

		:param rolloutId:          The rollout.
		:param prefix:             The repository's prefix.
		:param state:              Optional, the new state.
		:param branch:             Optional, the branch the change is made on.
		:param pullRequest:        Optional, the pull request.
		:param comment:            Optional, Markdown comment; an empty text removes it.
		:param pipelineUrl:        Optional, URL of a CI run to add or update.
		:param pipelineResult:     Optional, the run's result; required for a new run.
		:param nextAction:         Optional, what to do next about the run.
		:returns:                  The rollout.
		:raises TargetError:       If the rollout doesn't apply to the repository.
		:raises InvalidValueError: If a result or next action is given without a pipeline URL.
		"""
		rollout = self._LocateRollout(rolloutId)
		target = rollout.GetTarget(prefix)
		if branch is not None:
			target.Branch = branch
		if pullRequest is not None:
			target.PullRequest = pullRequest
			if state is None and target.State in (RolloutState.Pending, RolloutState.OnHold):
				state = RolloutState.PullRequestCreated
		if comment is not None:
			target.Comment = comment
		if pipelineUrl is not None:
			target.SetPipeline(pipelineUrl, pipelineResult, nextAction)
		elif pipelineResult is not None or nextAction is not None:
			ex = InvalidValueError("A pipeline result or next action needs the pipeline's URL.")
			ex.add_note("Give --pipeline=URL.")
			raise ex
		if state is not None:
			target.State = state

		rollout.UpdateStatus()
		rollout.Touch()

		return rollout

	# --- renumbering ---------------------------------------------------------------------------------------------------

	def Renumber(self, prefix: str, dryRun: bool = False) -> RenumberResult:
		"""
		Archive the closed items of a repository and renumber the open ones.

		1. Closed items move, unchanged, to ``<repo>.archive.yaml``.
		2. Open items get new numbers 1, 2, 3 ... in their current order; findings and todos share one sequence,
		   questions have their own.
		3. Related IDs in **every** database are rewritten; references to archived items are removed.
		4. Whole-word mentions of old IDs in titles and Markdown texts of every database are rewritten; mentions of
		   archived items become ``<id> (archived <date>)``.
		5. The counters restart after the highest new number; the archive records the old-to-new mapping.

		:param prefix: The repository's prefix.
		:param dryRun: Optional, if ``True``, only compute the result; nothing changes. Default: ``False``.
		:returns:      Mapping, archived IDs and the files that change.
		"""
		target = self.DatabaseOfPrefix(prefix)
		databases = self.AllDatabases()

		keep: dict[Kind, list[Item]] = {kind: [] for kind in Kind}
		archived: list[Item] = []
		for item in target.Items():
			if item.IsClosed:
				archived.append(item)
			else:
				keep[item.KIND].append(item)

		newIds: dict[str, ItemId] = {}
		for counter in Counter:
			items = sorted((item for kind in Kind if kind.Counter is counter for item in keep[kind]), key=lambda item: item.Id.Number)
			for number, item in enumerate(items, start=1):
				newIds[str(item.Id)] = ItemId(prefix, counter, number)

		changed = {oldId: str(newId) for oldId, newId in newIds.items() if oldId != str(newId)}
		archivedIds = [str(item.Id) for item in archived]
		today = Timestamp.Now()[:10]
		rewriter = IdRewriter(changed, {itemId: f"{itemId} (archived {today})" for itemId in archivedIds})

		files: list[Path] = []
		for database in databases:
			touched = database is target and (len(changed) > 0 or len(archived) > 0)
			for item in database.Items():
				if database is target and str(item.Id) in archivedIds:
					continue   # archived items stay as they were

				touched |= item.RewriteIds(rewriter, dryRun)
			if touched:
				files.append(database.Path)
		if archived:
			files.append(self.ArchivePath(target.Name))

		if not dryRun:
			for kind in Kind:
				for item in keep[kind]:
					item.Id = newIds[str(item.Id)]
				target.ReplaceItems(kind, keep[kind])
			for counter in Counter:
				target.SetNextNumber(counter, 1 + sum(1 for newId in newIds.values() if newId.Counter is counter))
			if archived or changed:
				self.GetArchive(target).AddRenumbering(changed, archived)

		return RenumberResult(changed, archivedIds, files)
