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
The three file types of a data directory: the repository index, a repository's database and its archive.

A file is created in one of two ways:

* by its constructor - a new, empty file, built in code and not yet written,
* by :meth:`YAMLFile.Load` - an existing file, read in round-trip mode, so comments, key order and the style of
  scalars survive a write.
"""
from io                       import StringIO
from os                       import chmod, replace
from pathlib                  import Path
from re                       import compile as re_compile
from tempfile                 import NamedTemporaryFile
from typing                   import TYPE_CHECKING, Any, ClassVar, Iterable, Iterator, Optional as Nullable, Self, \
                                     TypeVar, cast

from ruamel.yaml              import YAML
from ruamel.yaml.comments     import CommentedMap, CommentedSeq
from ruamel.yaml.error        import YAMLError
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from pyTooling.Common         import getFullyQualifiedName
from pyTooling.Decorators     import export, readonly
from pyTooling.MetaClasses    import ExtendedType
from pyTooling.Versioning     import SemanticVersion

from pyFindings               import DataFileError, FileFormatError, LabelExistsError, UnknownItemError, UnknownLabelError
from pyFindings.Item          import ITEM_CLASSES, Item, Node
from pyFindings.Model         import Counter, ItemId, Kind, Timestamp

if TYPE_CHECKING:
	from pyFindings.Workspace   import Workspace


__all__ = ["SCHEMA_URL", "INDEX_FILE_NAME", "DATABASE_SUFFIX", "ARCHIVE_SUFFIX", "LABEL_PATTERN", "DEFAULT_LABELS"]

SCHEMA_URL = "https://Paebbels.GitHub.io/pyFindings/Schemas/"
"""Where the schemas are published; a schema's ``$id`` is this URL plus its file name."""

INDEX_FILE_NAME = "repositories.yaml"
"""File name of the repository index."""

DATABASE_SUFFIX = ".findings.yaml"
"""Suffix of a database file, following the repository name."""

ARCHIVE_SUFFIX = ".archive.yaml"
"""Suffix of an archive file, following the repository name."""

LABEL_PATTERN = re_compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
"""A label: lower-case words joined by ``-``."""

DEFAULT_LABELS = {
	"new-feature":     "A feature that doesn't exist yet.",
	"breaking-change": "Changes behavior or an API incompatibly; users have to adapt.",
	"deprecation":     "Deprecates or removes an API, an option or a feature.",
	"improvement":     "Makes an existing feature better.",
	"bug-fix":         "Something doesn't work as documented or expected.",
	"performance":     "Speed or memory consumption.",
	"code-quality":    "Readability, structure, style or typing; no change in behavior.",
	"documentation":   "Documentation, doc-strings and examples.",
	"test-quality":    "Robustness, speed or clarity of existing tests.",
	"test-cases":      "Missing or new test cases.",
	"ci":              "CI pipelines and workflows.",
	"dependencies":    "Versions of dependencies and tools.",
	"release":         "Preparing, doing or following up a release.",
}
"""Labels a new ``repositories.yaml`` declares."""

ItemT = TypeVar("ItemT", bound=Item)
"""An item class, for :meth:`Database.ItemsOfType`."""


@export
class YAMLFile(metaclass=ExtendedType, slots=True):
	"""
	Base-class of a YAML file of the data directory.

	A new file starts with a comment naming its schema, so an editor with a YAML language server validates it while it
	is edited by hand.
	"""

	SCHEMA_VERSION_LATEST: ClassVar[SemanticVersion] = SemanticVersion(0, 1)  #: Structure version written into new files.
	SCHEMA_FILES:          ClassVar[dict[SemanticVersion, Path]]              #: Schema file per structure version, in :mod:`pyFindings.Resources`.

	_path:   Path                   #: Location of the file.
	_root:   CommentedMap           #: The file's content.
	_dirty:  bool                   #: ``True``, if the content changed since it was loaded or written.
	_parent: Nullable["Workspace"]  #: The workspace the file belongs to.

	def __init__(self, path: Path, *, parent: Nullable["Workspace"] = None) -> None:
		"""
		Initializes a new file holding only ``format-version``; derived classes add their content.

		:param path:        Location of the file.
		:param parent:      Optional, the workspace.
		:raises ValueError: If parameter 'path' is None.
		:raises TypeError:  If parameter 'path' is not of type :class:`~pathlib.Path`.
		"""
		if path is None:
			raise ValueError("Parameter 'path' is None.")
		elif not isinstance(path, Path):
			ex = TypeError("Parameter 'path' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(path)}'.")
			raise ex

		self._path =   path
		self._root =   CommentedMap()
		self._dirty =  True
		self._parent = parent

		self._root["format-version"] = DoubleQuotedScalarString(str(self.SCHEMA_VERSION_LATEST))

	def _SetStartComment(self, *lines: str) -> None:
		"""
		Write the comment at the top of a new file: the schema line, then the given lines.

		:param lines: Lines describing the file.
		"""
		schemaUrl = SCHEMA_URL + self.SCHEMA_FILES[self.SCHEMA_VERSION_LATEST].name
		self._root.yaml_set_start_comment("\n".join((f"yaml-language-server: $schema={schemaUrl}", *lines)))

	@classmethod
	def Load(cls, path: Path, *, parent: Nullable["Workspace"] = None) -> Self:
		"""
		Read a file.

		:param path:             Location of the file.
		:param parent:           Optional, the workspace.
		:returns:                The file.
		:raises DataFileError:   If the file doesn't exist.
		:raises FileFormatError: If the file isn't YAML, or its root isn't a mapping.
		"""
		try:
			with path.open(encoding="utf-8") as file:
				root = cls._CreateYAML().load(file)
		except FileNotFoundError as cause:
			raise DataFileError(f"File '{path}' doesn't exist.", path) from cause
		except YAMLError as cause:
			ex = FileFormatError(f"File '{path}' isn't valid YAML.", path)
			ex.add_note(str(cause))
			raise ex from cause

		if not isinstance(root, CommentedMap):
			ex = FileFormatError(f"File '{path}' has no mapping at its root.", path)
			ex.add_note(f"Got type '{getFullyQualifiedName(root)}'.")
			raise ex

		instance = cls.__new__(cls)
		instance._path =   path
		instance._root =   root
		instance._dirty =  False
		instance._parent = parent

		return instance

	@classmethod
	def _CreateYAML(cls) -> YAML:
		"""
		Create a round-trip YAML processor with the layout of the data files.

		Layout: mappings indented by 2, sequence items as ``  - key: value``, no line wrapping.

		:returns: The YAML processor.
		"""
		yaml = YAML(typ="rt")
		yaml.preserve_quotes = True
		yaml.indent(mapping=2, sequence=4, offset=2)
		yaml.width = 4096

		return yaml

	@classmethod
	def Dump(cls, data: Any) -> str:
		"""
		Serialize data in the layout of the data files.

		:param data: A mapping or sequence, e.g. :attr:`Root` or an item's :attr:`~pyFindings.Item.Node.YAMLNode`.
		:returns:    The YAML text.
		"""
		stream = StringIO()
		cls._CreateYAML().dump(data, stream)

		return stream.getvalue()

	@readonly
	def Path(self) -> Path:
		"""
		Read-only property to access the file's location (:attr:`_path`).

		:returns: Path of the file.
		"""
		return self._path

	@readonly
	def Root(self) -> CommentedMap:
		"""
		Read-only property to access the file's content (:attr:`_root`).

		:returns: The root mapping.
		"""
		return self._root

	@readonly
	def Parent(self) -> Nullable["Workspace"]:
		"""
		Read-only property to access the workspace the file belongs to (:attr:`_parent`).

		:returns: The workspace, or ``None``.
		"""
		return self._parent

	@readonly
	def SchemaVersion(self) -> Nullable[SemanticVersion]:
		"""
		Read-only property returning the structure version the file states in ``format-version``.

		:returns: The version, or ``None`` if it is missing or isn't a version.
		"""
		if (stated := self._root.get("format-version")) is None:
			return None

		try:
			return SemanticVersion.Parse(str(stated))
		except ValueError:
			return None

	@readonly
	def IsDirty(self) -> bool:
		"""
		Read-only property telling whether the content changed since it was loaded or written (:attr:`_dirty`).

		:returns: ``True``, if the file has to be written.
		"""
		return self._dirty

	def MarkDirty(self) -> None:
		"""
		Mark the content as changed, so the next commit writes the file.
		"""
		self._dirty = True

	def Text(self) -> str:
		"""
		Serialize the content.

		:returns: The file's YAML text.
		"""
		return self.Dump(self._root)

	def Write(self) -> None:
		"""
		Replace the file's content in one step.

		The text goes into a temporary file in the same directory, which then replaces the file: readers see either the
		old or the new content, never a partial one. An existing file keeps its permissions.

		:raises DataFileError: If the file can't be written.
		"""
		try:
			mode = self._path.stat().st_mode & 0o7777 if self._path.exists() else 0o644
			with NamedTemporaryFile(
				"w", encoding="utf-8", dir=self._path.parent, prefix=f".{self._path.name}.", suffix=".tmp", delete=False
			) as file:
				file.write(self.Text())
				temporary = Path(file.name)
			chmod(temporary, mode)
			replace(temporary, self._path)
		except OSError as cause:
			raise DataFileError(f"File '{self._path}' can't be written.", self._path) from cause

		self._dirty = False


@export
class Repository(Node):
	"""
	A repository registered in ``repositories.yaml``: its prefix, name, and optionally its local path and remote.
	"""

	_KEY_ORDER: ClassVar[tuple[str, ...]] = ("name", "path", "remote")  #: Order of the keys.

	_prefix: str  #: The repository's ID prefix, its key in ``repositories``.

	def __init__(
		self,
		prefix: str,
		name:   str,
		path:   Nullable[Path] = None,
		remote: Nullable[str] = None,
		*,
		parent: Nullable["RepositoryIndex"] = None
	) -> None:
		"""
		Initializes a repository entry.

		:param prefix:      The ID prefix.
		:param name:        The repository name.
		:param path:        Optional, local path of its git working copy.
		:param remote:      Optional, URL of its upstream remote.
		:param parent:      Optional, the index.
		:raises ValueError: If parameter 'prefix' is None.
		:raises TypeError:  If parameter 'prefix' is not of type :class:`str`.
		:raises ValueError: If parameter 'name' is None.
		:raises TypeError:  If parameter 'name' is not of type :class:`str`.
		"""
		super().__init__(parent=parent)

		for parameterName, value in (
			("prefix", prefix),
			("name",   name)
		):
			if value is None:
				raise ValueError(f"Parameter '{parameterName}' is None.")
			elif not isinstance(value, str):
				ex = TypeError(f"Parameter '{parameterName}' is not of type 'str'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex

		self._prefix = prefix
		self._Set("name", name)
		self._Set("path", None if path is None else str(path))
		self._Set("remote", remote)

	@classmethod
	def ParseRepository(cls, prefix: str, node: CommentedMap, *, parent: Nullable["RepositoryIndex"] = None) -> Self:
		"""
		Wrap the mapping of a repository entry loaded from a file.

		:param prefix: The ID prefix.
		:param node:   The mapping.
		:param parent: Optional, the index.
		:returns:      The repository entry.
		"""
		repository = cls.Parse(node, parent=parent)
		repository._prefix = prefix

		return repository

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the ID prefix (:attr:`_prefix`).

		:returns: The prefix.
		"""
		return self._prefix

	@readonly
	def Name(self) -> str:
		"""
		Read-only property to access the repository name.

		:returns: The name.
		"""
		return str(self._node["name"])

	@readonly
	def WorkingCopy(self) -> Nullable[Path]:
		"""
		Read-only property to access the local path of the repository's git working copy.

		:returns: The path, or ``None``.
		"""
		value = self._Get("path")

		return None if value is None else Path(str(value))

	@readonly
	def Remote(self) -> Nullable[str]:
		"""
		Read-only property to access the URL of the upstream remote.

		:returns: The URL, or ``None``.
		"""
		value = self._Get("remote")

		return None if value is None else str(value)



@export
class Label(Node):
	"""
	A label declared in ``repositories.yaml``: its name and what it is for.
	"""

	_KEY_ORDER: ClassVar[tuple[str, ...]] = ("description", )  #: Order of the keys.

	_name: str  #: The label's name, its key in ``labels``.

	def __init__(self, name: str, description: str, *, parent: Nullable["RepositoryIndex"] = None) -> None:
		"""
		Initializes a label.

		:param name:        The name: lower-case words joined by ``-``.
		:param description: What the label is for.
		:param parent:      Optional, the index.
		:raises ValueError: If parameter 'name' is None.
		:raises TypeError:  If parameter 'name' is not of type :class:`str`.
		:raises ValueError: If parameter 'name' isn't lower-case words joined by ``-``.
		:raises ValueError: If parameter 'description' is None.
		:raises TypeError:  If parameter 'description' is not of type :class:`str`.
		:raises ValueError: If parameter 'description' is empty.
		"""
		super().__init__(parent=parent)

		if name is None:
			raise ValueError("Parameter 'name' is None.")
		elif not isinstance(name, str):
			ex = TypeError("Parameter 'name' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(name)}'.")
			raise ex
		elif LABEL_PATTERN.fullmatch(name) is None:
			ex = ValueError(f"'{name}' isn't a label.")
			ex.add_note("A label is lower-case words joined by '-', e.g. code-quality.")
			raise ex

		if description is None:
			raise ValueError("Parameter 'description' is None.")
		elif not isinstance(description, str):
			ex = TypeError("Parameter 'description' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(description)}'.")
			raise ex
		elif description.strip() == "":
			raise ValueError(f"Label '{name}' has no description.")

		self._name = name
		self._Set("description", description)

	@classmethod
	def ParseLabel(cls, name: str, node: CommentedMap, *, parent: Nullable["RepositoryIndex"] = None) -> Self:
		"""
		Wrap the mapping of a label loaded from a file.

		:param name:   The label's name.
		:param node:   The mapping.
		:param parent: Optional, the index.
		:returns:      The label.
		"""
		label = cls.Parse(node, parent=parent)
		label._name = name

		return label

	@readonly
	def Name(self) -> str:
		"""
		Read-only property to access the label's name (:attr:`_name`).

		:returns: The name.
		"""
		return self._name

	@readonly
	def Description(self) -> str:
		"""
		Read-only property to access what the label is for.

		:returns: The description.
		"""
		return str(self._node["description"])


@export
class RepositoryIndex(YAMLFile):
	"""
	``repositories.yaml``: maps each ID prefix to a repository.

	.. code-block:: yaml

	   repositories:
	     T:
	       name: pyTooling
	       path: /work/pyTooling
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Repositories-v0.1.schema.json"),
	}  #: Schema file per structure version.

	def __init__(self, path: Path, *, parent: Nullable["Workspace"] = None) -> None:
		"""
		Initializes an empty index (not yet written).

		:param path:   Location of ``repositories.yaml``.
		:param parent: Optional, the workspace.
		"""
		super().__init__(path, parent=parent)

		self._root["repositories"] = CommentedMap()
		self._root["labels"] =       CommentedMap()
		for name, description in DEFAULT_LABELS.items():
			self.DeclareLabel(Label(name, description))
		self._SetStartComment(
			"Index of all findings databases: prefix -> repository, and the labels items may carry.",
			"Change with 'findings init', 'findings add-label' and 'findings remove-label'."
		)

	@readonly
	def Repositories(self) -> dict[str, Repository]:
		"""
		Read-only property returning the registered repositories.

		:returns: Repository entries by prefix.
		"""
		return {
			str(prefix): Repository.ParseRepository(str(prefix), node, parent=self)
			for prefix, node in (self._root.get("repositories") or {}).items()
		}

	def Lookup(self, selector: str) -> Nullable[Repository]:
		"""
		Find a repository by prefix or name.

		:param selector: A prefix (``VM``) or a repository name (``pyVHDLModel``).
		:returns:        The repository entry, or ``None`` if neither matches.
		"""
		return next(
			(repository for repository in self.Repositories.values() if selector in (repository.Prefix, repository.Name)),
			None
		)

	def GetByPrefix(self, prefix: str) -> Nullable[Repository]:
		"""
		Return the repository of a prefix.

		:param prefix: The prefix.
		:returns:      The repository entry, or ``None`` for an unknown prefix.
		"""
		return self.Repositories.get(prefix)

	@readonly
	def Labels(self) -> Nullable[dict[str, Label]]:
		"""
		Read-only property returning the declared labels.

		:returns: Labels by name, or ``None`` if the file declares no labels at all - then any label is allowed.
		"""
		if (labels := self._root.get("labels")) is None:
			return None

		return {str(name): Label.ParseLabel(str(name), node, parent=self) for name, node in labels.items()}

	def DeclareLabel(self, label: Label) -> None:
		"""
		Declare a label.

		:param label:             The label.
		:raises ValueError:       If parameter 'label' is None.
		:raises TypeError:        If parameter 'label' is not of type :class:`Label`.
		:raises LabelExistsError: If the label is declared already.
		"""
		if label is None:
			raise ValueError("Parameter 'label' is None.")
		elif not isinstance(label, Label):
			ex = TypeError("Parameter 'label' is not of type 'Label'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(label)}'.")
			raise ex

		if (labels := self._root.get("labels")) is None:
			labels = CommentedMap()
			self._root["labels"] = labels
		elif label.Name in labels:
			ex = LabelExistsError(label.Name)
			ex.add_note(f"Its description: {labels[label.Name]['description']}")
			raise ex

		labels.fa.set_block_style()
		labels[label.Name] = label.YAMLNode
		label.Parent = self
		self.MarkDirty()

	def RemoveLabel(self, label: str) -> None:
		"""
		Remove the declaration of a label.

		:param label:              The label.
		:raises UnknownLabelError: If the label isn't declared.
		"""
		if (labels := self._root.get("labels")) is None or label not in labels:
			raise UnknownLabelError(label)

		del labels[label]
		self.MarkDirty()

	def Register(self, repository: Repository) -> None:
		"""
		Register a repository.

		:param repository:  The repository entry.
		:raises ValueError: If parameter 'repository' is None.
		:raises TypeError:  If parameter 'repository' is not of type :class:`Repository`.
		"""
		if repository is None:
			raise ValueError("Parameter 'repository' is None.")
		elif not isinstance(repository, Repository):
			ex = TypeError("Parameter 'repository' is not of type 'Repository'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(repository)}'.")
			raise ex

		repositories = self._root["repositories"]
		repositories.fa.set_block_style()
		repositories[repository.Prefix] = repository.YAMLNode
		repository.Parent = self
		self.MarkDirty()


@export
class Database(YAMLFile):
	"""
	``<repo>.findings.yaml``: the findings, todos, questions and rollouts of one repository.
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Findings-v0.1.schema.json"),
	}  #: Schema file per structure version.

	def __init__(
		self,
		path:           Path,
		name:           str,
		prefix:         str,
		repositoryPath: Nullable[Path] = None,
		remote:         Nullable[str] = None,
		*,
		parent:         Nullable["Workspace"] = None
	) -> None:
		"""
		Initializes an empty database (not yet written).

		:param path:           Location of the file.
		:param name:           Repository name.
		:param prefix:         The repository's ID prefix.
		:param repositoryPath: Optional, local path of the git working copy.
		:param remote:         Optional, URL of the upstream remote.
		:param parent:         Optional, the workspace.
		"""
		super().__init__(path, parent=parent)

		repository = CommentedMap(name=name, prefix=prefix)
		if repositoryPath is not None:
			repository["path"] = str(repositoryPath)
		if remote is not None:
			repository["remote"] = remote

		self._root["repository"] =  repository
		self._root["next-number"] = CommentedMap((counter.value, 1) for counter in Counter)
		for kind in Kind:
			self._root[kind.Section] = CommentedSeq()
		self._SetStartComment(f"Findings database of repository '{name}' (prefix {prefix}).", "Change with the 'findings' program.")

	@readonly
	def Name(self) -> str:
		"""
		Read-only property returning the repository name, taken from the file name.

		:returns: Repository name.
		"""
		return self._path.name.removesuffix(DATABASE_SUFFIX)

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property returning the repository's ID prefix.

		:returns: The prefix, e.g. ``VM``.
		"""
		return str(self._root["repository"]["prefix"])

	def NextNumber(self, counter: Counter) -> int:
		"""
		Return the next number of a sequence.

		:param counter: The sequence.
		:returns:       The number the next ID gets; ``1`` if the file has no counter for the sequence yet.
		"""
		return int(self._root["next-number"].get(counter.value, 1))

	def SetNextNumber(self, counter: Counter, number: int) -> None:
		"""
		Set the next number of a sequence, e.g. after renumbering.

		:param counter: The sequence.
		:param number:  The number the next ID gets.
		"""
		self._root["next-number"][counter.value] = number
		self.MarkDirty()

	def AllocateId(self, kind: Kind) -> ItemId:
		"""
		Take the next number of a kind's sequence. The number is never given out again.

		:param kind: The kind of the new item.
		:returns:    The new ID, e.g. ``VM24``.
		"""
		number = self.NextNumber(kind.Counter)
		self.SetNextNumber(kind.Counter, number + 1)

		return ItemId(self.Prefix, kind.Counter, number)

	def _Section(self, kind: Kind) -> CommentedSeq:
		"""
		Return the list holding the items of a kind, prepared for appending in block style.

		:param kind: The kind.
		:returns:    The list.
		"""
		if (sequence := self._root.get(kind.Section)) is None:
			sequence = CommentedSeq()
			self._root[kind.Section] = sequence
		sequence.fa.set_block_style()

		return cast(CommentedSeq, sequence)

	def Items(self, kinds: Iterable[Kind] = Kind) -> Iterator[Item]:
		"""
		Iterate over the items of the given kinds, in file order.

		:param kinds: Optional, the kinds to visit. Default: all.
		:returns:     The items.
		"""
		for kind in kinds:
			itemClass = ITEM_CLASSES[kind]
			for node in self._root.get(kind.Section) or ():
				yield itemClass.Parse(node, parent=self)

	def ItemsOfType(self, itemType: type[ItemT]) -> Iterator[ItemT]:
		"""
		Iterate over the items that are instances of a class, in file order.

		:param itemType: The class, e.g. :class:`~pyFindings.Item.Question` or :class:`~pyFindings.Item.WorkItem`
		                 (findings and todos).
		:returns:        The items.
		"""
		for kind in Kind:
			if issubclass(itemClass := ITEM_CLASSES[kind], itemType):
				for node in self._root.get(kind.Section, ()):
					yield itemClass.Parse(node, parent=self)

	def Ids(self) -> set[str]:
		"""
		Return the IDs of all items.

		:returns: The IDs as written.
		"""
		return {str(item.YAMLNode["id"]) for item in self.Items()}

	def GetItem(self, itemId: ItemId) -> Nullable[Item]:
		"""
		Find an item by ID.

		:param itemId: The ID.
		:returns:      The item, or ``None``.
		"""
		return next((item for item in self.Items() if str(item.YAMLNode["id"]) == str(itemId)), None)

	def AddItem(self, item: Item) -> None:
		"""
		Append an item to the list of its kind.

		:param item:        The item.
		:raises ValueError: If parameter 'item' is None.
		:raises TypeError:  If parameter 'item' is not of type :class:`~pyFindings.Item.Item`.
		"""
		if item is None:
			raise ValueError("Parameter 'item' is None.")
		elif not isinstance(item, Item):
			ex = TypeError("Parameter 'item' is not of type 'Item'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(item)}'.")
			raise ex

		self._Section(item.KIND).append(item.YAMLNode)
		item.Parent = self
		self.MarkDirty()

	def RemoveItem(self, item: Item) -> None:
		"""
		Remove an item.

		:param item:              The item.
		:raises UnknownItemError: If the item isn't stored in this database.
		"""
		section = self._Section(item.KIND)
		position = next((index for index, node in enumerate(section) if node is item.YAMLNode), None)
		if position is None:
			raise UnknownItemError(item.Id, self._path)

		del section[position]
		self.MarkDirty()

	def ReplaceItems(self, kind: Kind, items: list[Item]) -> None:
		"""
		Replace the whole list of a kind, e.g. after renumbering.

		:param kind:  The kind.
		:param items: The new list.
		"""
		sequence = CommentedSeq(item.YAMLNode for item in items)
		if items:
			sequence.fa.set_block_style()
		self._root[kind.Section] = sequence
		for item in items:
			item.Parent = self
		self.MarkDirty()

	def Statistics(self) -> dict[str, Any]:
		"""
		Count the items per kind and status.

		:returns: Prefix, name, next IDs, and per kind: total, open, and count per status.
		"""
		kinds = {}
		for kind in Kind:
			statuses: dict[str, int] = {}
			total = 0
			openCount = 0
			for item in self.Items((kind, )):
				total += 1
				openCount += 0 if item.IsClosed else 1
				statuses[str(item.Status)] = statuses.get(str(item.Status), 0) + 1
			kinds[kind.Section] = {"total": total, "open": openCount, "statuses": statuses}

		return {
			"prefix":   self.Prefix,
			"name":     self.Name,
			"next-ids": [str(ItemId(self.Prefix, counter, self.NextNumber(counter))) for counter in Counter],
			**kinds
		}


@export
class Archive(YAMLFile):
	"""
	``<repo>.archive.yaml``: the history of ``renumber`` runs - the old-to-new ID mapping and the closed items moved
	out of the database.
	"""

	SCHEMA_FILES: ClassVar[dict[SemanticVersion, Path]] = {
		SemanticVersion(0, 1): Path("Archive-v0.1.schema.json"),
	}  #: Schema file per structure version.

	def __init__(self, path: Path, name: str, prefix: str, *, parent: Nullable["Workspace"] = None) -> None:
		"""
		Initializes an empty archive (not yet written).

		:param path:   Location of the file.
		:param name:   Repository name.
		:param prefix: The repository's ID prefix.
		:param parent: Optional, the workspace.
		"""
		super().__init__(path, parent=parent)

		self._root["repository"] =   CommentedMap(name=name, prefix=prefix)
		self._root["renumberings"] = CommentedSeq()
		self._SetStartComment(f"Archive of repository '{name}' (prefix {prefix}): items moved here by 'findings renumber'.")

	def AddRenumbering(self, mapping: dict[str, str], items: list[Item]) -> None:
		"""
		Record a renumbering run, now.

		:param mapping: Old ID to new ID, for every item whose ID changed.
		:param items:   The closed items moved out of the database.
		"""
		renumberings = self._root.get("renumberings")
		if renumberings is None:
			renumberings = CommentedSeq()
			self._root["renumberings"] = renumberings
		renumberings.fa.set_block_style()

		archived = CommentedMap()
		for kind in Kind:
			if nodes := [item.YAMLNode for item in items if item.KIND is kind]:
				sequence = CommentedSeq(nodes)
				sequence.fa.set_block_style()
				archived[kind.Section] = sequence

		entry = CommentedMap(at=Timestamp.Now())
		entry["mapping"] =  CommentedMap(mapping)
		entry["archived"] = archived
		renumberings.append(entry)
		self.MarkDirty()

	def _ArchivedItems(self, entry: CommentedMap) -> Iterator[Item]:
		"""
		Iterate over the items archived by one renumbering run.

		:param entry: The run's entry.
		:returns:     The archived items.
		"""
		archived = entry.get("archived") or {}
		for kind in Kind:
			for node in archived.get(kind.Section) or ():
				yield ITEM_CLASSES[kind].Parse(node, parent=self)

	def History(self, itemId: ItemId) -> list[str]:
		"""
		Describe what renumbering runs did to an ID, newest first.

		:param itemId: The ID.
		:returns:      One sentence per event, e.g. ``T121 was renumbered to T7 on 2026-12-01T10:00:00Z.``
		"""
		events = []
		for entry in reversed(self._root.get("renumberings") or ()):
			at = entry["at"]
			if (newId := (entry.get("mapping") or {}).get(str(itemId))) is not None:
				events.append(f"{itemId} was renumbered to {newId} on {at}.")
			for item in self._ArchivedItems(entry):
				if str(item.YAMLNode["id"]) == str(itemId):
					events.append(f"{itemId} was archived on {at} with status '{item.Status}': {item.Title}")

		return events

	def FindArchived(self, itemId: ItemId) -> Nullable[Item]:
		"""
		Return the most recently archived item with an ID.

		:param itemId: The ID.
		:returns:      The archived item, or ``None``.
		"""
		for entry in reversed(self._root.get("renumberings") or ()):
			for item in self._ArchivedItems(entry):
				if str(item.YAMLNode["id"]) == str(itemId):
					return item

		return None
