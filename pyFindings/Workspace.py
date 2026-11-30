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
"""
The data directory and every operation on it.

A :class:`Workspace` loads files on demand, applies operations in memory and writes them with :meth:`Commit`: all
changed files are validated first (with cross-repository references checked against the in-memory state), and only
if every file is valid are they written. Writing operations hold an exclusive lock on the data directory.
"""
from contextlib import contextmanager
from fcntl      import LOCK_EX, LOCK_NB, LOCK_UN, flock
from os         import environ
from pathlib    import Path
from re         import compile as re_compile, escape
from time       import monotonic, sleep
from typing     import Any, Iterator, NamedTuple, Sequence, cast

from pyTooling.Decorators import export, readonly
from ruamel.yaml.comments import CommentedMap

from pyFindings            import FindingsError
from pyFindings.Database   import INDEX_FILE_NAME, Archive, Database, RepositoryIndex, YAMLFile
from pyFindings.Model      import (
	CLOSE_STATUS, NEXT_ACTIONS, PIPELINE_RESULTS, PREFIX_PATTERN, PRIORITIES, REPOSITORY_NAME_PATTERN, SECTIONS, STATUSES,
	CheckChoice, CheckTitle, IsClosed, ItemId, Kind, UtcNow
)
from pyFindings.Storage    import CanonicalItem, Markdown, WriteFileAtomic
from pyFindings.Validation import Validator

DATA_DIRECTORY_NAME = ".findings"   #: Folder searched upwards from the current directory.
LOCK_FILE_NAME =      ".findings.lock"
LOCK_TIMEOUT =        30.0          #: Seconds to wait for another writer.


@export
class Located(NamedTuple):
	"""An item and where it is stored."""

	Database: Database      #: The database holding the item.
	Section:  str           #: ``findings``, ``todos`` or ``questions``.
	Position: int           #: Position in that list.
	Item:     CommentedMap  #: The item.

	@property
	def Kind(self) -> Kind:
		"""
		The item's kind.

		:returns: Finding, todo or question.
		"""
		return Kind.FromSection(self.Section)


@export
class RenumberResult(NamedTuple):
	"""What :meth:`Workspace.Renumber` did, or would do with ``dryRun``."""

	Mapping:  dict[str, str]  #: Old ID to new ID, for every ID that changes.
	Archived: list[str]       #: IDs of the closed items moved to the archive.
	Files:    list[Path]      #: Files that change.


@export
class Workspace:
	"""
	A findings data directory: ``repositories.yaml``, the databases and archives.
	"""
	_directory: Path                 #: The data directory.
	_validator: Validator            #: Validates files before they are written.
	_index:     RepositoryIndex | None   #: The repository index, loaded on first use.
	_databases: dict[str, Database]  #: Loaded databases by repository name.
	_archives:  dict[str, Archive]   #: Loaded archives by repository name.
	_author:    str                  #: Default ``created-by`` value.

	def __init__(self, directory: Path, schemaDirectory: Path, author: str | None = None) -> None:
		"""
		Initializes a workspace on a data directory.

		:param directory:       The data directory.
		:param schemaDirectory: Directory holding the JSON schemas.
		:param author:          Optional, default value of ``created-by``. Default: ``$FINDINGS_AUTHOR``, ``claude``
		                        inside Claude Code, else ``$USER``.
		:raises FindingsError:  If the data directory doesn't exist.
		"""
		if not directory.is_dir():
			raise FindingsError(f"Data directory '{directory}' does not exist.")

		self._directory = directory
		self._validator = Validator(schemaDirectory)
		self._index =     None
		self._databases = {}
		self._archives =  {}
		self._author =    author if author is not None else DefaultAuthor()

	@classmethod
	def FindDataDirectory(cls, explicit: str | None = None, start: Path | None = None) -> Path:
		"""
		Find the data directory.

		Order: ``explicit``, ``$FINDINGS_DIR``, then the nearest ``.findings`` folder in ``start`` or one of its parents.

		:param explicit:       Optional, a directory given on the command line.
		:param start:          Optional, where the upward search starts. Default: the current directory.
		:returns:              The data directory.
		:raises FindingsError: If no data directory is found.
		"""
		if explicit:
			return Path(explicit)
		if fromEnvironment := environ.get("FINDINGS_DIR"):
			return Path(fromEnvironment)

		start = (start or Path.cwd()).resolve()
		for directory in (start, *start.parents):
			if (candidate := directory / DATA_DIRECTORY_NAME).is_dir():
				return candidate

		ex = FindingsError(f"No '{DATA_DIRECTORY_NAME}' folder found in '{start}' or its parents.")
		ex.add_note(f"Create one in the workspace root (e.g. mkdir /work/{DATA_DIRECTORY_NAME}), or set FINDINGS_DIR.")
		raise ex

	@readonly
	def Directory(self) -> Path:
		"""
		Read-only property to access the data directory.

		:returns: The data directory.
		"""
		return self._directory

	@readonly
	def Index(self) -> RepositoryIndex:
		"""
		Read-only property to access the repository index (loaded on first use).

		:returns: The index.
		"""
		if self._index is None:
			self._index = RepositoryIndex.Load(self._directory / INDEX_FILE_NAME)
		return self._index

	# --- locking and committing ----------------------------------------------------------------------------------------

	@contextmanager
	def Lock(self) -> Iterator[None]:
		"""
		Hold the exclusive write lock of the data directory.

		:raises FindingsError: If another process holds the lock for longer than :data:`LOCK_TIMEOUT`.
		"""
		with (self._directory / LOCK_FILE_NAME).open("a") as lockFile:
			deadline = monotonic() + LOCK_TIMEOUT
			while True:
				try:
					flock(lockFile, LOCK_EX | LOCK_NB)
					break
				except BlockingIOError:
					if monotonic() > deadline:
						raise FindingsError(f"Could not lock '{self._directory}': another findings process is writing.") from None
					sleep(0.05)
			try:
				yield
			finally:
				flock(lockFile, LOCK_UN)

	def _ForeignIds(self, prefix: str) -> set[str] | None:
		"""
		Return the IDs of a repository, including uncommitted changes.

		:param prefix: The repository prefix.
		:returns:      The IDs, or ``None`` for an unknown prefix or a missing database.
		"""
		name = self.Index.NameOf(prefix)
		if name is None or (name not in self._databases and not self.DatabasePath(name).exists()):
			return None
		return self.GetDatabase(name).Ids()

	def ValidateDatabase(self, database: Database) -> list[str]:
		"""
		Validate a database in its current (possibly uncommitted) state.

		:param database: The database.
		:returns:        Error messages; empty if it is valid.
		"""
		return self._validator.ValidateDatabase(database.Plain(), database.Name, self.Index.Plain(), self._ForeignIds)

	def ValidateIndex(self) -> list[str]:
		"""
		Validate the repository index in its current state.

		:returns: Error messages; empty if it is valid.
		"""
		return self._validator.ValidateIndex(self.Index.Plain())

	def ValidateArchive(self, archive: Archive) -> list[str]:
		"""
		Validate an archive in its current state.

		:param archive: The archive.
		:returns:       Error messages; empty if it is valid.
		"""
		return self._validator.ValidateArchive(archive.Plain())

	def Commit(self) -> list[Path]:
		"""
		Validate and write every changed file.

		Nothing is written unless all changed files are valid.

		:returns:              The files written.
		:raises FindingsError: If a changed file would be invalid; the note lists every error.
		"""
		dirty: list[tuple[YAMLFile, list[str]]] = []
		if self._index is not None and self._index.IsDirty:
			dirty.append((self._index, self.ValidateIndex()))
		# validation may load further databases (cross-repository references), so iterate over snapshots
		for database in list(self._databases.values()):
			if database.IsDirty:
				dirty.append((database, self.ValidateDatabase(database)))
		for archive in list(self._archives.values()):
			if archive.IsDirty:
				dirty.append((archive, self.ValidateArchive(archive)))

		errors = [f"{file.Path.name}: {message}" for file, messages in dirty for message in messages]
		if errors:
			ex = FindingsError("The change would make the data invalid - nothing was written.")
			for error in errors:
				ex.add_note(error)
			raise ex

		for file, _ in dirty:
			WriteFileAtomic(file.Path, file.Text())
			file.MarkClean()
		return [file.Path for file, _ in dirty]

	# --- repositories and databases ----------------------------------------------------------------------------------

	def DatabasePath(self, name: str) -> Path:
		"""
		Return the database file of a repository.

		:param name: Repository name.
		:returns:    Path of ``<name>.findings.yaml``.
		"""
		return self._directory / f"{name}.findings.yaml"

	def ArchivePath(self, name: str) -> Path:
		"""
		Return the archive file of a repository.

		:param name: Repository name.
		:returns:    Path of ``<name>.archive.yaml``.
		"""
		return self._directory / f"{name}.archive.yaml"

	def GetDatabase(self, name: str) -> Database:
		"""
		Return a repository's database, loading it on first use.

		:param name:           Repository name.
		:returns:              The database.
		:raises FindingsError: If the database file is missing.
		"""
		if (database := self._databases.get(name)) is None:
			path = self.DatabasePath(name)
			if not path.exists():
				raise FindingsError(f"Database '{path}' is missing, though '{name}' is registered in {INDEX_FILE_NAME}.")
			database = Database.Load(name, path)
			self._databases[name] = database
		return database

	def GetArchive(self, database: Database) -> Archive:
		"""
		Return a repository's archive, loading or starting it on first use.

		:param database: The repository's database.
		:returns:        The archive.
		"""
		if (archive := self._archives.get(database.Name)) is None:
			archive = Archive.Load(self.ArchivePath(database.Name), database.Name, database.Prefix)
			self._archives[database.Name] = archive
		return archive

	def AllDatabases(self) -> list[Database]:
		"""
		Return the databases of all registered repositories, sorted by prefix.

		:returns: The databases whose files exist.
		"""
		databases = []
		for prefix in sorted(self.Index.Repositories):
			name = self.Index.NameOf(prefix)
			if name is not None and (name in self._databases or self.DatabasePath(name).exists()):
				databases.append(self.GetDatabase(name))
		return databases

	def DatabaseOfPrefix(self, prefix: str) -> Database:
		"""
		Return the database of a prefix.

		:param prefix:         The prefix.
		:returns:              The database.
		:raises FindingsError: If the prefix isn't registered.
		"""
		if (name := self.Index.NameOf(prefix)) is None:
			ex = FindingsError(f"Unknown repository prefix '{prefix}'.")
			ex.add_note("See: findings repos")
			raise ex
		return self.GetDatabase(name)

	def ResolveRepository(self, selector: str | None, start: Path | None = None) -> Database:
		"""
		Return the database a command without an ID works on.

		Order: ``selector``, ``$FINDINGS_REPO``, then the git working copy containing ``start``.

		:param selector:       Optional, a repository name or prefix.
		:param start:          Optional, where the search for a git working copy starts. Default: current directory.
		:returns:              The database.
		:raises FindingsError: If no repository is selected, or it isn't registered.
		"""
		selector = selector or environ.get("FINDINGS_REPO")
		if not selector:
			if (top := FindGitWorkingCopy(start or Path.cwd())) is None:
				raise FindingsError("Not inside a git working copy - use --repo=NAME|PREFIX or set FINDINGS_REPO.")
			selector = top.name

		if (found := self.Index.Lookup(selector)) is None:
			ex = FindingsError(f"Repository '{selector}' is not registered.")
			ex.add_note(f"Register it with: findings init --repo={selector} --prefix=XY")
			raise ex
		return self.GetDatabase(found[1])

	def Init(self, name: str, prefix: str, path: str | None, remote: str | None) -> Database:
		"""
		Register a repository and create its empty database.

		Without ``path``, a git working copy named like the repository next to the data directory's parent is used, if
		there is one. Without ``remote``, the URL of the working copy's ``origin`` is read from ``.git/config``.

		:param name:           Repository name.
		:param prefix:         Its ID prefix.
		:param path:           Optional, local path of the git working copy; ``None`` for a repository without one,
		                       like a cross-repository collection.
		:param remote:         Optional, URL of the upstream remote.
		:returns:              The new database.
		:raises FindingsError: If name or prefix are invalid or already in use, or the database file exists.
		"""
		if REPOSITORY_NAME_PATTERN.fullmatch(name) is None:
			raise FindingsError(f"Invalid repository name '{name}'.")
		if PREFIX_PATTERN.fullmatch(prefix) is None:
			raise FindingsError(f"Invalid prefix '{prefix}': use 1 to 6 upper-case letters, e.g. VM.")
		if self.Index.Lookup(name) is not None:
			raise FindingsError(f"Repository '{name}' is already registered.")
		if (other := self.Index.NameOf(prefix)) is not None:
			raise FindingsError(f"Prefix '{prefix}' is already used by '{other}'.")
		if self.DatabasePath(name).exists():
			raise FindingsError(f"'{self.DatabasePath(name)}' exists but isn't registered - register it by hand or remove it.")

		if path is None:
			candidate = self._directory.resolve().parent / name
			if (candidate / ".git").exists():
				path = str(candidate)
		if remote is None and path is not None:
			remote = ReadOriginUrl(Path(path))

		self.Index.Add(prefix, name, path, remote)
		database = Database.New(name, self.DatabasePath(name), prefix, path, remote)
		self._databases[name] = database
		return database

	# --- locating items ----------------------------------------------------------------------------------------------

	def Locate(self, itemId: str) -> Located:
		"""
		Find an item by ID in the database of its prefix.

		:param itemId:         The ID.
		:returns:              The item and where it is stored.
		:raises FindingsError: If the ID is invalid or no such item exists. The note tells what an archive knows
		                       about the ID.
		"""
		parsed = ItemId.Parse(itemId)
		database = self.DatabaseOfPrefix(parsed.Prefix)
		if (found := database.Find(itemId)) is not None:
			section, position, item = found
			return Located(database, section, position, item)

		ex = FindingsError(f"No item '{itemId}' in {database.Path.name}.")
		for event in self.History(itemId):
			ex.add_note(event)
		raise ex

	def History(self, itemId: str) -> list[str]:
		"""
		Describe what renumbering runs did to an ID.

		:param itemId: The ID.
		:returns:      One sentence per event, newest first.
		"""
		parsed = ItemId.Parse(itemId)
		name = self.Index.NameOf(parsed.Prefix)
		if name is None or not self.ArchivePath(name).exists():
			return []
		return self.GetArchive(self.GetDatabase(name)).History(itemId)

	def FindArchived(self, itemId: str) -> CommentedMap | None:
		"""
		Return an archived item by its old ID.

		:param itemId: The ID before archiving.
		:returns:      The archived item, or ``None``.
		"""
		parsed = ItemId.Parse(itemId)
		name = self.Index.NameOf(parsed.Prefix)
		if name is None or not self.ArchivePath(name).exists():
			return None
		return self.GetArchive(self.GetDatabase(name)).FindArchived(itemId)

	def _Store(self, located: Located, item: CommentedMap, touch: bool = True) -> None:
		"""
		Write a changed item back into its database (in memory).

		:param located: Where the item is stored.
		:param item:    The changed item.
		:param touch:   Optional, if ``True``, set ``last-updated-at``. Default: ``True``.
		"""
		if touch:
			item["last-updated-at"] = UtcNow()
		located.Database.Replace(located.Section, located.Position, CanonicalItem(item))

	def _Modify(self, itemId: str) -> tuple[Located, CommentedMap]:
		"""
		Locate an item for a change.

		:param itemId: The ID.
		:returns:      Where the item is stored, and the item to change in place before calling :meth:`_Store`.
		"""
		located = self.Locate(itemId)
		return located, located.Item

	def _Relate(self, itemId: str, otherIds: list[str], add: bool) -> None:
		"""
		Add or remove the back-references of an item in the items it relates to.

		:param itemId:   The item whose ``related-ids`` changed.
		:param otherIds: The IDs added to or removed from it.
		:param add:      ``True`` to add the back-reference, ``False`` to remove it.
		"""
		for otherId in otherIds:
			located, other = self._Modify(otherId)
			related = [str(value) for value in other.get("related-ids") or ()]
			if add and itemId not in related:
				related.append(itemId)
			elif not add and itemId in related:
				related.remove(itemId)
			else:
				continue
			other["related-ids"] = related
			self._Store(located, other)

	# --- items ---------------------------------------------------------------------------------------------------------

	def AddItem(
		self,
		database: Database,
		kind: Kind,
		title: str,
		status: str = "open",
		priority: str = "medium",
		labels: Sequence[str] = (),
		description: str | None = None,
		locations: Sequence[str] = (),
		relatedIds: Sequence[str] = (),
		issues: Sequence[str] = (),
		pullRequests: Sequence[str] = (),
		proposals: Sequence[str] = (),
		author: str | None = None,
	) -> str:
		"""
		Create a finding, todo or question.

		:param database:       The repository's database.
		:param kind:           The kind of item.
		:param title:          One-line title.
		:param status:         Optional, initial status. Default: ``open``.
		:param priority:       Optional, priority. Default: ``medium``.
		:param labels:         Optional, labels.
		:param description:    Optional, Markdown description.
		:param locations:      Optional, code locations ``path[:line[-line]]``.
		:param relatedIds:     Optional, related items, also of other repositories; back-references are added.
		:param issues:         Optional, related issues.
		:param pullRequests:   Optional, related pull requests.
		:param proposals:      Optional, titles of proposals (questions only); labelled A, B, C ...
		:param author:         Optional, ``created-by``. Default: the workspace's author.
		:returns:              The new ID.
		:raises FindingsError: If a value is invalid.
		"""
		CheckTitle(title)
		CheckChoice("priority", priority, PRIORITIES)
		CheckChoice(f"status for a {kind.value}", status, STATUSES[kind])
		if proposals and kind is not Kind.Question:
			raise FindingsError("Proposals are only allowed for questions.")
		for proposal in proposals:
			CheckTitle(proposal)
		if len(proposals) > 26:
			raise FindingsError("A question can have at most 26 proposals.")

		itemId = database.Allocate(kind)
		now = UtcNow()
		item: dict[str, Any] = {
			"id":                   itemId,
			"title":                title,
			"status":               status,
			"priority":             priority,
			"labels":               list(labels),
			"description":          description,
			"proposals":            {chr(ord("A") + i): {"title": proposal} for i, proposal in enumerate(proposals)},
			"locations":            list(locations),
			"related-ids":          list(dict.fromkeys(relatedIds)),
			"related-issues":       list(issues),
			"related-pullrequests": list(pullRequests),
			"created-at":           now,
			"created-by":           author or self._author,
			"last-updated-at":      now,
		}
		if kind is Kind.Question:
			item["ask-count"] = 0

		database.Add(kind.Section, CanonicalItem(item))
		self._Relate(itemId, list(dict.fromkeys(relatedIds)), add=True)
		return itemId

	def Update(
		self,
		itemId: str,
		title: str | None = None,
		description: str | None = None,
		priority: str | None = None,
		status: str | None = None,
		answer: str | None = None,
		add: dict[str, list[str]] | None = None,
		remove: dict[str, list[str]] | None = None,
	) -> None:
		"""
		Change an item. Only given values change.

		:param itemId:         The item.
		:param title:          Optional, new title.
		:param description:    Optional, new Markdown description; an empty text removes it.
		:param priority:       Optional, new priority.
		:param status:         Optional, new status.
		:param answer:         Optional, new answer (questions only).
		:param add:            Optional, values to add, by list key (``labels``, ``locations``, ``related-ids``,
		                       ``related-issues``, ``related-pullrequests``).
		:param remove:         Optional, values to remove, by list key.
		:raises FindingsError: If a value is invalid.
		"""
		located, item = self._Modify(itemId)
		kind = located.Kind

		if title is not None:
			item["title"] = CheckTitle(title)
		if description is not None:
			item["description"] = description
		if priority is not None:
			item["priority"] = CheckChoice("priority", priority, PRIORITIES)
		if status is not None:
			item["status"] = CheckChoice(f"status for a {kind.value}", status, STATUSES[kind])
		if answer is not None:
			if kind is not Kind.Question:
				raise FindingsError("Only questions have an answer.")
			item["answer"] = answer

		add = add or {}
		remove = remove or {}
		for key in set(add) | set(remove):
			values = [str(value) for value in item.get(key) or ()]
			for value in add.get(key, ()):
				if value not in values:
					values.append(value)
			values = [value for value in values if value not in remove.get(key, ())]
			item[key] = values

		self._Store(located, item)
		self._Relate(itemId, add.get("related-ids", []), add=True)
		self._Relate(itemId, remove.get("related-ids", []), add=False)

	def Close(self, itemId: str, status: str | None = None) -> str:
		"""
		Close an item.

		:param itemId: The item.
		:param status: Optional, the closed status. Default: ``resolved``, ``done`` or ``obsolete`` by kind.
		:returns:      The status set.
		"""
		status = status or CLOSE_STATUS[self.Locate(itemId).Kind]
		self.Update(itemId, status=status)
		return status

	def Promote(self, findingId: str, title: str | None = None, priority: str | None = None) -> str:
		"""
		Create a todo for a finding; both are linked.

		:param findingId:      The finding.
		:param title:          Optional, title of the todo. Default: the finding's title.
		:param priority:       Optional, priority of the todo. Default: the finding's priority.
		:returns:              The todo's ID.
		:raises FindingsError: If the item is not a finding.
		"""
		located = self.Locate(findingId)
		if located.Kind is not Kind.Finding:
			raise FindingsError(f"'{findingId}' is not a finding.")
		finding = located.Item
		return self.AddItem(
			located.Database, Kind.Todo,
			title=title or str(finding["title"]),
			priority=priority or str(finding["priority"]),
			labels=[str(label) for label in finding.get("labels") or ()],
			description=f"Follow-up of {findingId}.",
			relatedIds=[findingId],
		)

	def Delete(self, itemId: str) -> None:
		"""
		Delete an item and every reference to it. Its number is not reused.

		:param itemId: The item.
		"""
		located = self.Locate(itemId)
		related = [str(value) for value in located.Item.get("related-ids") or ()]
		self._Relate(itemId, related, add=False)
		located = self.Locate(itemId)   # positions may have moved
		located.Database.Remove(located.Section, located.Position)

	# --- questions -----------------------------------------------------------------------------------------------------

	def _Question(self, itemId: str) -> tuple[Located, CommentedMap]:
		"""
		Locate a question for a change.

		:param itemId:         The ID.
		:returns:              Where the question is stored, and the question.
		:raises FindingsError: If the item is not a question.
		"""
		located, item = self._Modify(itemId)
		if located.Kind is not Kind.Question:
			raise FindingsError(f"'{itemId}' is not a question.")
		return located, item

	def AddProposal(self, itemId: str, title: str, description: str | None = None) -> str:
		"""
		Add a proposal to a question.

		:param itemId:         The question.
		:param title:          One-line title of the proposal.
		:param description:    Optional, Markdown description.
		:returns:              The new label (A, B, C ...).
		:raises FindingsError: If the question has 26 proposals already.
		"""
		located, item = self._Question(itemId)
		CheckTitle(title)
		proposals = item.get("proposals") or CommentedMap()
		if len(proposals) >= 26:
			raise FindingsError("A question can have at most 26 proposals.")
		label = chr(ord("A") + len(proposals))
		proposals[label] = {"title": title, "description": description}
		item["proposals"] = proposals
		self._Store(located, item)
		return label

	def _Proposal(self, item: CommentedMap, itemId: str, label: str) -> CommentedMap:
		"""
		Return a proposal of a question.

		:param item:           The question.
		:param itemId:         Its ID, for the message.
		:param label:          The label.
		:returns:              The proposal.
		:raises FindingsError: If there is no such proposal.
		"""
		proposal = (item.get("proposals") or {}).get(label)
		if proposal is None:
			raise FindingsError(f"{itemId} has no proposal {label}.")
		return cast(CommentedMap, proposal)

	def UpdateProposal(self, itemId: str, label: str, title: str | None = None, description: str | None = None) -> None:
		"""
		Change a proposal.

		:param itemId:      The question.
		:param label:       The proposal's label.
		:param title:       Optional, new title.
		:param description: Optional, new Markdown description; an empty text removes it.
		"""
		located, item = self._Question(itemId)
		proposal = self._Proposal(item, itemId, label)
		if title is not None:
			proposal["title"] = CheckTitle(title)
		if description is not None:
			proposal["description"] = description
		self._Store(located, item)

	def WithdrawProposal(self, itemId: str, label: str) -> None:
		"""
		Withdraw a proposal. Its label is not reused; a recommendation of it is removed.

		:param itemId: The question.
		:param label:  The proposal's label.
		"""
		located, item = self._Question(itemId)
		self._Proposal(item, itemId, label)["withdrawn"] = True
		if item.get("recommended") == label:
			item.pop("recommended")
			item.pop("recommendation", None)
		self._Store(located, item)

	def Recommend(self, itemId: str, label: str, reason: str) -> None:
		"""
		Recommend a proposal.

		:param itemId: The question.
		:param label:  The recommended proposal's label.
		:param reason: Markdown text: why this proposal.
		"""
		located, item = self._Question(itemId)
		self._Proposal(item, itemId, label)
		item["recommended"] = label
		item["recommendation"] = reason
		self._Store(located, item)

	def Answer(self, itemId: str, choose: str | None, answer: str | None, by: str) -> None:
		"""
		Record the answer to a question and set its status to ``answered``.

		:param itemId:         The question.
		:param choose:         Optional, label of the chosen proposal.
		:param answer:         Optional, Markdown answer.
		:param by:             Who answered.
		:raises FindingsError: If neither a choice nor an answer is given.
		"""
		if not choose and not (answer and answer.strip()):
			raise FindingsError("Give --choose and/or --answer.")
		located, item = self._Question(itemId)
		if choose:
			self._Proposal(item, itemId, choose)
			item["chosen"] = choose
		if answer:
			item["answer"] = answer
		item["status"] = "answered"
		item["answered-at"] = UtcNow()
		item["answered-by"] = by
		self._Store(located, item)

	def MarkAsked(self, itemIds: list[str]) -> None:
		"""
		Record that questions were presented: ``last-asked-at`` = now, ``ask-count`` + 1.

		``last-updated-at`` doesn't change, because the content doesn't.

		:param itemIds: The questions.
		"""
		now = UtcNow()
		for itemId in itemIds:
			located, item = self._Question(itemId)
			item["last-asked-at"] = now
			item["ask-count"] = int(item.get("ask-count") or 0) + 1
			self._Store(located, item, touch=False)

	# --- pipelines -----------------------------------------------------------------------------------------------------

	def _PipelineOwner(self, itemId: str) -> tuple[Located, CommentedMap]:
		"""
		Locate a finding or todo for a pipeline change.

		:param itemId:         The ID.
		:returns:              Where the item is stored, and the item.
		:raises FindingsError: If the item is a question.
		"""
		located, item = self._Modify(itemId)
		if located.Kind is Kind.Question:
			raise FindingsError("Pipelines belong to findings and todos, not to questions.")
		return located, item

	def SetPipeline(
		self,
		itemId: str,
		url: str,
		result: str | None,
		nextAction: str | None,
		comment: str | None,
		create: bool
	) -> None:
		"""
		Add a pipeline run to a finding or todo, or update one. ``checked-at`` is set to now.

		:param itemId:         The finding or todo.
		:param url:            The run's URL; identifies the entry.
		:param result:         The run's result; required when adding.
		:param nextAction:     Optional, what to do next.
		:param comment:        Optional, Markdown comment; an empty text removes it.
		:param create:         ``True`` to add a new entry, ``False`` to update an existing one.
		:raises FindingsError: If the entry exists when adding, or is missing when updating, or a value is invalid.
		"""
		if result is not None:
			CheckChoice("result", result, PIPELINE_RESULTS)
		if nextAction is not None:
			CheckChoice("next-action", nextAction, NEXT_ACTIONS)

		located, item = self._PipelineOwner(itemId)
		pipelines = list(item.get("pipelines") or ())
		existing = next((pipeline for pipeline in pipelines if pipeline["url"] == url), None)
		if create:
			if existing is not None:
				raise FindingsError(f"{itemId} already lists this pipeline - use update-pipeline.")
			if result is None:
				raise FindingsError("--result is required when adding a pipeline.")
			existing = CommentedMap(url=url)
			pipelines.append(existing)
		elif existing is None:
			raise FindingsError(f"{itemId} doesn't list this pipeline - use add-pipeline.")

		if result is not None:
			existing["result"] = result
		if nextAction is not None:
			existing["next-action"] = nextAction
		if comment is not None:
			existing["comment"] = comment
		existing["checked-at"] = UtcNow()
		item["pipelines"] = pipelines
		self._Store(located, item)

	def RemovePipeline(self, itemId: str, url: str) -> None:
		"""
		Remove a pipeline run from a finding or todo.

		:param itemId:         The finding or todo.
		:param url:            The run's URL.
		:raises FindingsError: If the item doesn't list this pipeline.
		"""
		located, item = self._PipelineOwner(itemId)
		pipelines = [pipeline for pipeline in item.get("pipelines") or () if pipeline["url"] != url]
		if len(pipelines) == len(item.get("pipelines") or ()):
			raise FindingsError(f"{itemId} doesn't list this pipeline.")
		item["pipelines"] = pipelines
		self._Store(located, item)

	# --- renumbering ---------------------------------------------------------------------------------------------------

	def Renumber(self, prefix: str, dryRun: bool = False) -> RenumberResult:
		"""
		Reset a repository's numbering.

		1. Closed items move, unchanged, to ``<repo>.archive.yaml``.
		2. Open items get new numbers 1, 2, 3 ... in their current order; findings and todos share one sequence,
		   questions have their own.
		3. ``related-ids`` in **every** database are rewritten; references to archived items are removed.
		4. Whole-word mentions of old IDs in titles and Markdown fields of every database are rewritten; mentions of archived
		   items become ``<id> (archived <date>)``.
		5. The counters restart after the highest new number; the archive records the old-to-new mapping.

		:param prefix: The repository's prefix.
		:param dryRun: Optional, if ``True``, only compute the result; nothing changes. Default: ``False``.
		:returns:      Mapping, archived IDs and the files that change.
		"""
		target = self.DatabaseOfPrefix(prefix)
		databases = self.AllDatabases()

		keep: dict[str, list[CommentedMap]] = {section: [] for section in SECTIONS}
		archived: list[CommentedMap] = []
		for section, item in target.Items():
			(archived if IsClosed(item) else keep[section]).append(item)

		mapping: dict[str, str] = {}
		shared = sorted(((ItemId.Parse(item["id"]).Number, item) for section in ("findings", "todos") for item in keep[section]), key=lambda pair: pair[0])
		for number, (_, item) in enumerate(shared, start=1):
			mapping[str(item["id"])] = ItemId.Format(prefix, number, False)
		questions = sorted(((ItemId.Parse(item["id"]).Number, item) for item in keep["questions"]), key=lambda pair: pair[0])
		for number, (_, item) in enumerate(questions, start=1):
			mapping[str(item["id"])] = ItemId.Format(prefix, number, True)

		changed = {old: new for old, new in mapping.items() if old != new}
		archivedIds = [str(item["id"]) for item in archived]
		archivedSet = set(archivedIds)
		today = UtcNow()[:10]

		rewrite = _IdRewriter(changed, {itemId: f"{itemId} (archived {today})" for itemId in archivedIds})
		touchedFiles: list[Path] = []
		for database in databases:
			touched = database is target and (bool(changed) or bool(archived))
			for section, item in database.Items():
				if database is target and str(item["id"]) in archivedSet:
					continue   # archived items stay as they were
				touched |= rewrite.Item(item, dryRun, archivedSet)
			if touched:
				touchedFiles.append(database.Path)
		if archived:
			touchedFiles.append(self.ArchivePath(target.Name))

		if not dryRun:
			for section in SECTIONS:
				for item in keep[section]:
					item["id"] = mapping[str(item["id"])]
				target.SetSection(section, keep[section])
			target.SetNextNumbers(len(shared) + 1, len(questions) + 1)
			for database in databases:
				if database.Path in touchedFiles:
					database.MarkDirty()
			if archived or changed:
				self.GetArchive(target).AddRenumbering(UtcNow(), changed, archived)

		return RenumberResult(changed, archivedIds, touchedFiles)


class _IdRewriter:
	"""Rewrites IDs in ``related-ids`` and in Markdown fields of items during :meth:`Workspace.Renumber`."""

	def __init__(self, mapping: dict[str, str], archivedText: dict[str, str]) -> None:
		"""
		Initializes the rewriter.

		:param mapping:      Old ID to new ID.
		:param archivedText: Archived ID to the text replacing its mentions.
		"""
		self._mapping = mapping
		self._replacements = {**archivedText, **mapping}
		keys = sorted(self._replacements, key=len, reverse=True)
		self._pattern = re_compile(r"(?<![\w-])(" + "|".join(escape(key) for key in keys) + r")(?![\w-])") if keys else None

	def _Text(self, text: Any, markdown: bool = True) -> tuple[Any, bool]:
		"""
		Rewrite the IDs mentioned in a text.

		:param text:     The text, or ``None``.
		:param markdown: Optional, if ``True``, the result is a Markdown ``|`` block; else a plain string (titles).
		:returns:        The new text and whether it changed.
		"""
		if self._pattern is None or not isinstance(text, str):
			return text, False
		result = self._pattern.sub(lambda match: self._replacements[match[1]], str(text))
		if result == text:
			return text, False
		return (Markdown(result) if markdown else result), True

	def Item(self, item: CommentedMap, dryRun: bool, archivedIds: set[str]) -> bool:
		"""
		Rewrite one item in place (unless ``dryRun``).

		:param item:        The item.
		:param dryRun:      If ``True``, only report whether something would change.
		:param archivedIds: IDs of the archived items; references to them are removed.
		:returns:           ``True``, if the item changes.
		"""
		changed = False
		related = [str(value) for value in item.get("related-ids") or ()]
		newRelated = [self._mapping.get(value, value) for value in related if value not in archivedIds]
		if newRelated != related:
			changed = True
			if not dryRun:
				if newRelated:
					item["related-ids"] = newRelated
				else:
					item.pop("related-ids")

		holders: list[tuple[Any, str, bool]] = [(item, "title", False)]
		holders += [(item, key, True) for key in ("description", "answer", "recommendation")]
		holders += [(proposal, "title", False) for proposal in (item.get("proposals") or {}).values()]
		holders += [(proposal, "description", True) for proposal in (item.get("proposals") or {}).values()]
		holders += [(pipeline, "comment", True) for pipeline in item.get("pipelines") or ()]
		for holder, key, markdown in holders:
			newText, textChanged = self._Text(holder.get(key), markdown)
			if textChanged:
				changed = True
				if not dryRun:
					holder[key] = newText
		return changed


@export
def DefaultAuthor() -> str:
	"""
	Return the default ``created-by`` value.

	:returns: ``$FINDINGS_AUTHOR``, else ``claude`` inside Claude Code (``$CLAUDECODE`` is ``1``), else ``$USER``.
	"""
	if author := environ.get("FINDINGS_AUTHOR"):
		return author
	if environ.get("CLAUDECODE") == "1":
		return "claude"
	return environ.get("USER") or "human"


@export
def FindGitWorkingCopy(start: Path) -> Path | None:
	"""
	Find the git working copy containing a directory, without calling git.

	:param start: The directory.
	:returns:     The working copy's top directory (the one holding ``.git``), or ``None``.
	"""
	start = start.resolve()
	for directory in (start, *start.parents):
		if (directory / ".git").exists():
			return directory
	return None


@export
def ReadOriginUrl(workingCopy: Path) -> str | None:
	"""
	Read the URL of the ``origin`` remote from a working copy's ``.git/config``, without calling git.

	:param workingCopy: The working copy's top directory.
	:returns:           The URL, or ``None``.
	"""
	config = workingCopy / ".git" / "config"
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
