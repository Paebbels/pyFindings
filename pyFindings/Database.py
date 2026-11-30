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
The three file types of a data directory: the repository index, a repository's database and its archive.
"""
from pathlib import Path
from typing  import Any, ClassVar, Iterator, cast

from pyTooling.Decorators import export, readonly
from pyTooling.Versioning import SemanticVersion
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from pyFindings         import FindingsError
from pyFindings.Model   import ItemId, Kind, SECTIONS
from pyFindings.Storage import BlockSequence, DumpYAMLString, LoadYAML, LoadYAMLString, ToPlain

INDEX_FILE_NAME = "repositories.yaml"

SCHEMA_URL = "https://Paebbels.GitHub.io/pyFindings/Schemas/"   #: Where the schemas are published, matching their ``$id``.

_INDEX_TEMPLATE = """\
# yaml-language-server: $schema={schemaUrl}
# Index of all findings databases: prefix -> repository.
# Do not edit by hand - use 'findings init' (see README.md).
format-version: "{version}"
repositories: {{}}
"""

_DATABASE_TEMPLATE = """\
# yaml-language-server: $schema={schemaUrl}
# Findings database of repository '{name}' (prefix {prefix}).
# Do not edit by hand - use 'findings' (see README.md).
format-version: "{version}"
repository:
  name: {name}
  prefix: {prefix}
next-number:
  finding: 1
  question: 1
findings: []
todos: []
questions: []
"""

_ARCHIVE_TEMPLATE = """\
# yaml-language-server: $schema={schemaUrl}
# Archive of repository '{name}' (prefix {prefix}): items moved here by 'findings renumber'.
# Do not edit by hand.
format-version: "{version}"
repository:
  name: {name}
  prefix: {prefix}
renumberings: []
"""


@export
class YAMLFile:
	"""
	Base-class of a YAML file of the data directory, loaded in round-trip mode and written back on demand.
	"""
	#: Structure version written into new files (``format-version``).
	SCHEMA_VERSION_LATEST: ClassVar[SemanticVersion] = SemanticVersion(0, 1)

	#: JSON schema file per structure version, in :mod:`pyFindings.Resources`. A later version is added beside the one in
	#: use, not instead of it, so a file written for an older structure keeps a schema to be checked against.
	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {}

	_path:  Path          #: Location of the file.
	_data:  CommentedMap  #: The file's content.
	_dirty: bool          #: ``True``, if the content changed since loading.

	@classmethod
	def _TemplateValues(cls) -> dict[str, str]:
		"""
		Return the values every file template needs: the structure version and the URL of its schema.

		:returns: ``version`` and ``schemaUrl``.
		"""
		return {
			"version":   str(cls.SCHEMA_VERSION_LATEST),
			"schemaUrl": SCHEMA_URL + cls.SCHEMA_FILES[cls.SCHEMA_VERSION_LATEST].name,
		}

	def __init__(self, path: Path, data: CommentedMap) -> None:
		"""
		Initializes a YAML file from its content.

		:param path: Location of the file.
		:param data: The file's content.
		"""
		self._path =  path
		self._data =  data
		self._dirty = False

	@readonly
	def Path(self) -> Path:
		"""
		Read-only property to access the file's location.

		:returns: Path of the file.
		"""
		return self._path

	@readonly
	def Data(self) -> CommentedMap:
		"""
		Read-only property to access the file's content.

		:returns: The root mapping.
		"""
		return self._data

	@readonly
	def IsDirty(self) -> bool:
		"""
		Read-only property telling whether the content changed since loading.

		:returns: ``True``, if the file has to be written.
		"""
		return self._dirty

	def MarkDirty(self) -> None:
		"""Mark the content as changed, so the next commit writes the file."""
		self._dirty = True

	def MarkClean(self) -> None:
		"""Mark the content as written."""
		self._dirty = False

	def Plain(self) -> dict[str, Any]:
		"""
		Return the content as plain JSON-compatible data, e.g. for schema validation.

		:returns: The content.
		"""
		return cast(dict[str, Any], ToPlain(self._data))

	def Text(self) -> str:
		"""
		Serialize the content.

		:returns: The YAML text of the file.
		"""
		return DumpYAMLString(self._data)


@export
class RepositoryIndex(YAMLFile):
	"""
	``repositories.yaml``: maps each ID prefix to a repository name and, optionally, its path and remote.

	.. code-block:: yaml

	   repositories:
	     T:
	       name: pyTooling
	       path: /work/pyTooling
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Repositories-v0.1.schema.json"),
	}

	@classmethod
	def Load(cls, path: Path) -> "RepositoryIndex":
		"""
		Load the index, or start an empty one if the file doesn't exist yet.

		:param path: Location of ``repositories.yaml``.
		:returns:    The index.
		"""
		if path.exists():
			return cls(path, LoadYAML(path))
		return cls(path, LoadYAMLString(_INDEX_TEMPLATE.format(**cls._TemplateValues())))

	@readonly
	def Repositories(self) -> CommentedMap:
		"""
		Read-only property to access the repositories.

		:returns: Mapping of prefix to repository entry (``name``, ``path``, ``remote``).
		"""
		repositories = self._data.get("repositories")
		return repositories if repositories is not None else CommentedMap()

	def Lookup(self, selector: str) -> tuple[str, str] | None:
		"""
		Find a repository by prefix or name.

		:param selector: A prefix (``VM``) or repository name (``pyVHDLModel``).
		:returns:        Prefix and name, or ``None`` if neither matches.
		"""
		for prefix, entry in self.Repositories.items():
			if selector == prefix or selector == entry.get("name"):
				return str(prefix), str(entry["name"])
		return None

	def NameOf(self, prefix: str) -> str | None:
		"""
		Return the repository name of a prefix.

		:param prefix: The prefix.
		:returns:      The repository name, or ``None`` for an unknown prefix.
		"""
		entry = self.Repositories.get(prefix)
		return None if entry is None else str(entry["name"])

	def Add(self, prefix: str, name: str, path: str | None, remote: str | None) -> None:
		"""
		Register a repository.

		:param prefix: The new prefix.
		:param name:   The repository name.
		:param path:   Optional, local path of its git working copy.
		:param remote: Optional, URL of its upstream remote.
		"""
		repositories = self._data["repositories"]
		repositories.fa.set_block_style()
		entry = CommentedMap(name=name)
		if path:
			entry["path"] = path
		if remote:
			entry["remote"] = remote
		repositories[prefix] = entry
		self.MarkDirty()


@export
class Database(YAMLFile):
	"""
	``<repo>.findings.yaml``: the findings, todos and questions of one repository.
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Findings-v0.1.schema.json"),
	}

	_name: str  #: Repository name; the file is named after it.

	def __init__(self, name: str, path: Path, data: CommentedMap) -> None:
		"""
		Initializes a database from its content.

		:param name: Repository name.
		:param path: Location of the file.
		:param data: The file's content.
		"""
		super().__init__(path, data)
		self._name = name

	@classmethod
	def Load(cls, name: str, path: Path) -> "Database":
		"""
		Load a database file.

		:param name: Repository name.
		:param path: Location of the file.
		:returns:    The database.
		"""
		return cls(name, path, LoadYAML(path))

	@classmethod
	def New(cls, name: str, path: Path, prefix: str, repositoryPath: str | None, remote: str | None) -> "Database":
		"""
		Create an empty database (not yet written).

		:param name:           Repository name.
		:param path:           Location of the file.
		:param prefix:         The repository's ID prefix.
		:param repositoryPath: Optional, local path of the git working copy.
		:param remote:         Optional, URL of the upstream remote.
		:returns:              The database, marked as changed.
		"""
		data = LoadYAMLString(_DATABASE_TEMPLATE.format(name=name, prefix=prefix, **cls._TemplateValues()))
		repository = data["repository"]
		if repositoryPath:
			repository["path"] = repositoryPath
		if remote:
			repository["remote"] = remote
		database = cls(name, path, data)
		database.MarkDirty()
		return database

	@readonly
	def Name(self) -> str:
		"""
		Read-only property to access the repository name.

		:returns: Repository name.
		"""
		return self._name

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the repository's ID prefix.

		:returns: The prefix, e.g. ``VM``.
		"""
		return str(self._data["repository"]["prefix"])

	def Items(self, sections: tuple[str, ...] = SECTIONS) -> Iterator[tuple[str, CommentedMap]]:
		"""
		Iterate over items.

		:param sections: Optional, the lists to visit. Default: all three.
		:returns:        Pairs of list name and item.
		"""
		for section in sections:
			for item in self._data.get(section) or ():
				yield section, item

	def Ids(self) -> set[str]:
		"""
		Return the IDs of all items.

		:returns: The IDs.
		"""
		return {str(item["id"]) for _, item in self.Items()}

	def Find(self, itemId: str) -> tuple[str, int, CommentedMap] | None:
		"""
		Find an item by ID.

		:param itemId: The ID.
		:returns:      List name, position and item, or ``None``.
		"""
		for section in SECTIONS:
			for position, item in enumerate(self._data.get(section) or ()):
				if item["id"] == itemId:
					return section, position, item
		return None

	def Allocate(self, kind: Kind) -> str:
		"""
		Take the next number of a kind's sequence and return the new ID.

		:param kind: The kind of the new item.
		:returns:    The new ID, e.g. ``VM24``.
		"""
		isQuestion = kind is Kind.Question
		key = "question" if isQuestion else "finding"
		number = int(self._data["next-number"][key])
		self._data["next-number"][key] = number + 1
		self.MarkDirty()
		return ItemId.Format(self.Prefix, number, isQuestion)

	def SetNextNumbers(self, finding: int, question: int) -> None:
		"""
		Set both counters, e.g. after renumbering.

		:param finding:  Next number for findings and todos.
		:param question: Next number for questions.
		"""
		self._data["next-number"]["finding"] = finding
		self._data["next-number"]["question"] = question
		self.MarkDirty()

	def _Section(self, section: str) -> CommentedSeq:
		"""
		Return a list of items, prepared for appending in block style.

		:param section: ``findings``, ``todos`` or ``questions``.
		:returns:       The list.
		"""
		sequence = cast(CommentedSeq | None, self._data.get(section))
		if sequence is None:
			sequence = CommentedSeq()
			self._data[section] = sequence
		sequence.fa.set_block_style()
		return sequence

	def Add(self, section: str, item: CommentedMap) -> None:
		"""
		Append an item.

		:param section: ``findings``, ``todos`` or ``questions``.
		:param item:    The item.
		"""
		self._Section(section).append(item)
		self.MarkDirty()

	def Replace(self, section: str, position: int, item: CommentedMap) -> None:
		"""
		Replace an item.

		:param section:  ``findings``, ``todos`` or ``questions``.
		:param position: Position in the list.
		:param item:     The new item.
		"""
		self._Section(section)[position] = item
		self.MarkDirty()

	def Remove(self, section: str, position: int) -> None:
		"""
		Remove an item.

		:param section:  ``findings``, ``todos`` or ``questions``.
		:param position: Position in the list.
		"""
		del self._Section(section)[position]
		self.MarkDirty()

	def SetSection(self, section: str, items: list[CommentedMap]) -> None:
		"""
		Replace a whole list of items, e.g. after renumbering.

		:param section: ``findings``, ``todos`` or ``questions``.
		:param items:   The new items.
		"""
		self._data[section] = BlockSequence(items) if items else CommentedSeq()
		self.MarkDirty()


@export
class Archive(YAMLFile):
	"""
	``<repo>.archive.yaml``: the history of :meth:`~pyFindings.Workspace.Workspace.Renumber` runs - the old-to-new ID
	mapping and the closed items moved out of the database.
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Archive-v0.1.schema.json"),
	}

	@classmethod
	def Load(cls, path: Path, name: str, prefix: str) -> "Archive":
		"""
		Load an archive, or start an empty one if the file doesn't exist yet.

		:param path:   Location of the file.
		:param name:   Repository name.
		:param prefix: The repository's ID prefix.
		:returns:      The archive.
		"""
		if path.exists():
			return cls(path, LoadYAML(path))
		return cls(path, LoadYAMLString(_ARCHIVE_TEMPLATE.format(name=name, prefix=prefix, **cls._TemplateValues())))

	def AddRenumbering(self, at: str, mapping: dict[str, str], archived: list[CommentedMap]) -> None:
		"""
		Record a renumbering run.

		:param at:       Time of the run.
		:param mapping:  Old ID to new ID, for every item whose ID changed.
		:param archived: The closed items moved out of the database.
		"""
		renumberings = self._data.get("renumberings")
		if renumberings is None:
			renumberings = CommentedSeq()
			self._data["renumberings"] = renumberings
		renumberings.fa.set_block_style()

		entry = CommentedMap(at=at)
		entry["mapping"] = CommentedMap(mapping)
		entry["archived"] = BlockSequence(archived)
		renumberings.append(entry)
		self.MarkDirty()

	def History(self, itemId: str) -> list[str]:
		"""
		Describe what happened to an ID in renumbering runs, newest first.

		:param itemId: The ID.
		:returns:      One sentence per event, e.g. ``T121 was renumbered to T7 on 2026-12-01T10:00:00Z.``
		"""
		events = []
		for entry in reversed(self._data.get("renumberings") or ()):
			at = entry["at"]
			if (newId := (entry.get("mapping") or {}).get(itemId)) is not None:
				events.append(f"{itemId} was renumbered to {newId} on {at}.")
			for item in entry.get("archived") or ():
				if item["id"] == itemId:
					events.append(f"{itemId} was archived on {at} with status '{item['status']}': {item['title']}")
		return events

	def FindArchived(self, itemId: str) -> CommentedMap | None:
		"""
		Return the most recently archived item with an ID.

		:param itemId: The ID.
		:returns:      The archived item, or ``None``.
		"""
		for entry in reversed(self._data.get("renumberings") or ()):
			for item in entry.get("archived") or ():
				if item["id"] == itemId:
					return cast(CommentedMap, item)
		return None


@export
def CheckNoDuplicates(values: list[str], what: str) -> None:
	"""
	Raise an error if a list contains a value twice.

	:param values:         The values.
	:param what:           Name of the values for the message.
	:raises FindingsError: If a value occurs twice.
	"""
	seen: set[str] = set()
	for value in values:
		if value in seen:
			raise FindingsError(f"{what} '{value}' is given twice.")
		seen.add(value)
