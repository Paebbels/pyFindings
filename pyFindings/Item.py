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
The items of a database - findings, todos and questions - with their proposals and pipeline runs.

Every object here wraps the YAML mapping it is stored in. Reading a property reads the mapping, setting one writes
it and marks the file as changed. The mapping is the one loaded from the file, so comments and the layout of
untouched values survive a write.

An object is created in one of two ways:

* by its constructor, from typed values, e.g. :pycode:`Todo(ItemId.Parse("VM24"), "Fix CI", createdBy="claude")`,
* by :meth:`Node.Parse`, wrapping a mapping loaded from a file.
"""
from re                       import Pattern, compile as re_compile, escape
from typing                   import TYPE_CHECKING, Any, ClassVar, Iterable, Mapping, Optional as Nullable, Self, cast

from ruamel.yaml.comments     import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString

from pyTooling.Common         import getFullyQualifiedName
from pyTooling.Decorators     import export, readonly
from pyTooling.MetaClasses    import ExtendedType

from pyFindings               import PipelineError, ProposalError, TargetError
from pyFindings.Model         import Effort, ItemId, Kind, Location, RolloutState, RolloutStatus, NextAction, \
                                     PipelineResult, Priority, QuestionStatus, Status, Timestamp

if TYPE_CHECKING:
	from pyFindings.Database    import YAMLFile


__all__ = ["ITEM_CLASSES", "MAXIMUM_TITLE_LENGTH", "MAXIMUM_PROPOSALS"]

MAXIMUM_TITLE_LENGTH = 200
"""Maximum number of characters of a title."""

MAXIMUM_PROPOSALS = 26
"""Maximum number of proposals of a question: one per label ``A`` to ``Z``."""


@export
class Node(metaclass=ExtendedType, slots=True):
	"""
	Base-class of an object stored as a mapping in a YAML file.

	Writing a value inserts a missing key at the position :attr:`_KEY_ORDER` gives it, drops an empty value, writes a
	Markdown value as a ``|`` block and a list in block style, and marks the file as changed.
	"""

	_KEY_ORDER:     ClassVar[tuple[str, ...]]                #: Order of the keys in the mapping.
	_MARKDOWN_KEYS: ClassVar[frozenset[str]] = frozenset()   #: Keys holding Markdown text, written as ``|`` blocks.

	_node:   CommentedMap                   #: The mapping storing this object.
	_parent: Nullable["Node | YAMLFile"]    #: The object or file this object belongs to.

	def __init__(self, *, parent: Nullable["Node | YAMLFile"] = None) -> None:
		"""
		Initializes an object with an empty mapping.

		:param parent: Optional, the object or file this object belongs to.
		"""
		self._node =   CommentedMap()
		self._parent = parent

	@classmethod
	def Parse(cls, node: CommentedMap, *, parent: Nullable["Node | YAMLFile"] = None) -> Self:
		"""
		Wrap a mapping loaded from a file.

		The mapping isn't copied: changes go into it, so the file keeps its comments and layout.

		:param node:        The mapping.
		:param parent:      Optional, the object or file the mapping belongs to.
		:returns:           The object.
		:raises ValueError: If parameter 'node' is None.
		:raises TypeError:  If parameter 'node' is not of type :class:`~ruamel.yaml.comments.CommentedMap`.
		"""
		if node is None:
			raise ValueError("Parameter 'node' is None.")
		elif not isinstance(node, CommentedMap):
			ex = TypeError("Parameter 'node' is not of type 'CommentedMap'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(node)}'.")
			raise ex

		instance = cls.__new__(cls)
		instance._node =   node
		instance._parent = parent

		return instance

	@readonly
	def YAMLNode(self) -> CommentedMap:
		"""
		Read-only property to access the mapping storing this object (:attr:`_node`).

		:returns: The mapping.
		"""
		return self._node

	@property
	def Parent(self) -> Nullable["Node | YAMLFile"]:
		"""
		Property to access the object or file this object belongs to (:attr:`_parent`).

		:returns: The parent, or ``None``.
		"""
		return self._parent

	@Parent.setter
	def Parent(self, value: Nullable["Node | YAMLFile"]) -> None:
		self._parent = value

	def MarkDirty(self) -> None:
		"""
		Mark the file holding this object as changed, so the next commit writes it.
		"""
		if self._parent is not None:
			self._parent.MarkDirty()

	def _Rank(self, key: str) -> int:
		"""
		Return the position of a key in :attr:`_KEY_ORDER`; unknown keys go last.

		:param key: The key.
		:returns:   Its rank.
		"""
		try:
			return self._KEY_ORDER.index(key)
		except ValueError:
			return len(self._KEY_ORDER)

	def _Get(self, key: str, default: Any = None) -> Any:
		"""
		Read a value.

		:param key:     The key.
		:param default: Optional, the value of a missing key.
		:returns:       The value.
		"""
		return self._node.get(key, default)

	def _GetString(self, key: str) -> Nullable[str]:
		"""
		Read a string value.

		:param key: The key.
		:returns:   The value as :class:`str`, or ``None`` if the key is missing.
		"""
		value = self._node.get(key)

		return None if value is None else str(value)

	def _GetStrings(self, key: str) -> list[str]:
		"""
		Read a list of strings.

		:param key: The key.
		:returns:   A copy of the list; empty if the key is missing.
		"""
		return [str(value) for value in self._node.get(key, ())]

	def _Set(self, key: str, value: Any) -> None:
		"""
		Write a value.

		``None``, an empty or blank string, an empty list and an empty mapping remove the key. A Markdown value ends with
		exactly one newline and is written as a ``|`` block; a list is written in block style.

		:param key:   The key.
		:param value: The new value.
		"""
		if value is None or (isinstance(value, (str, list, tuple, Mapping)) and len(value) == 0):
			isEmpty = True
		elif key in self._MARKDOWN_KEYS and isinstance(value, str):
			isEmpty = value.strip() == ""
			value =   LiteralScalarString(value.rstrip("\n") + "\n")
		else:
			isEmpty = False

		if isEmpty:
			if key in self._node:
				del self._node[key]
				self.MarkDirty()

			return

		if isinstance(value, (list, tuple)) and not isinstance(value, CommentedSeq):
			sequence = CommentedSeq(value)
			sequence.fa.set_block_style()
			value = sequence

		if key in self._node:
			self._node[key] = value
		else:
			rank = self._Rank(key)
			position = next((index for index, existing in enumerate(self._node) if self._Rank(existing) > rank), len(self._node))
			self._node.insert(position, key, value)

		self.MarkDirty()

	def _RewriteText(self, key: str, rewriter: "IdRewriter", dryRun: bool) -> bool:
		"""
		Rewrite the IDs mentioned in a text value.

		:param key:      The key of the text.
		:param rewriter: The rewriter.
		:param dryRun:   If ``True``, only report whether the text would change.
		:returns:        ``True``, if the text changes.
		"""
		if (text := self._node.get(key)) is None or (newText := rewriter.RewriteText(str(text))) is None:
			return False

		if not dryRun:
			self._Set(key, newText)

		return True

	def ToDict(self) -> dict[str, Any]:
		"""
		Return the content as JSON-compatible data: :class:`dict`, :class:`list`, :class:`str`, :class:`int` and
		:class:`bool`.

		:returns: The content.
		"""
		return cast(dict[str, Any], self._Plain(self._node))

	@classmethod
	def _Plain(cls, value: Any) -> Any:
		"""
		Convert a loaded YAML value into JSON-compatible data.

		:param value: The value.
		:returns:     The converted value.
		"""
		if isinstance(value, Mapping):
			return {str(key): cls._Plain(item) for key, item in value.items()}
		elif isinstance(value, (list, tuple)):
			return [cls._Plain(item) for item in value]
		elif isinstance(value, bool):
			return bool(value)
		elif isinstance(value, int):
			return int(value)
		elif isinstance(value, str):
			return str(value)

		return value


@export
class TitledNode(Node):
	"""
	Base-class of an object with a one-line title: an item or a proposal.
	"""

	@property
	def Title(self) -> str:
		"""
		Property to access the title: one line of at most :data:`MAXIMUM_TITLE_LENGTH` characters.

		Assigning raises :exc:`ValueError` for ``None``, :exc:`TypeError` for a value not of type :class:`str`, and
		:exc:`ValueError` for an empty title, a title of several lines or a too long title.

		:returns: The title.
		"""
		return str(self._node["title"])

	@Title.setter
	def Title(self, value: str) -> None:
		if value is None:
			raise ValueError("Parameter 'title' is None.")
		elif not isinstance(value, str):
			ex = TypeError("Parameter 'title' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex
		elif value.strip() == "":
			raise ValueError("Title is empty.")
		elif "\n" in value:
			ex = ValueError("Title has more than one line.")
			ex.add_note(f"Got {value.count(chr(10)) + 1} lines: '{value}'.")
			ex.add_note("Put details into the description.")
			raise ex
		elif len(value) > MAXIMUM_TITLE_LENGTH:
			ex = ValueError(f"Title is longer than {MAXIMUM_TITLE_LENGTH} characters.")
			ex.add_note(f"Got {len(value)} characters.")
			ex.add_note("Put details into the description.")
			raise ex

		self._Set("title", value)


@export
class Proposal(TitledNode):
	"""
	A possible answer to a question, labelled ``A``, ``B``, ...

	A withdrawn proposal stays in the file, so its label isn't given to another proposal.
	"""

	_KEY_ORDER:     ClassVar[tuple[str, ...]] = ("title", "description", "withdrawn")  #: Order of the keys.
	_MARKDOWN_KEYS: ClassVar[frozenset[str]]  = frozenset({"description"})             #: Markdown keys.

	_label: str  #: The proposal's label, its key in the question's ``proposals``.

	def __init__(self, label: str, title: str, description: Nullable[str] = None, *, parent: Nullable["Question"] = None) -> None:
		"""
		Initializes a proposal.

		:param label:       The label, one upper-case letter.
		:param title:       One-line title.
		:param description: Optional, Markdown description: consequences, effort, risks.
		:param parent:      Optional, the question.
		:raises ValueError: If parameter 'label' is None.
		:raises TypeError:  If parameter 'label' is not of type :class:`str`.
		:raises ValueError: If parameter 'label' is not one upper-case letter.
		"""
		super().__init__(parent=parent)

		if label is None:
			raise ValueError("Parameter 'label' is None.")
		elif not isinstance(label, str):
			ex = TypeError("Parameter 'label' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(label)}'.")
			raise ex
		elif len(label) != 1 or not ("A" <= label <= "Z"):
			ex = ValueError("Parameter 'label' is not one upper-case letter.")
			ex.add_note(f"Got value '{label}'.")
			raise ex

		self._label =      label
		self.Title =       title
		self.Description = description

	@classmethod
	def ParseProposal(cls, label: str, node: CommentedMap, *, parent: Nullable["Question"] = None) -> Self:
		"""
		Wrap the mapping of a proposal loaded from a file.

		:param label:  The proposal's label.
		:param node:   The mapping.
		:param parent: Optional, the question.
		:returns:      The proposal.
		"""
		proposal = cls.Parse(node, parent=parent)
		proposal._label = label

		return proposal

	@readonly
	def Label(self) -> str:
		"""
		Read-only property to access the proposal's label (:attr:`_label`).

		:returns: The label.
		"""
		return self._label

	@property
	def Description(self) -> Nullable[str]:
		"""
		Property to access the Markdown description. Assigning ``None`` or a blank text removes it.

		:returns: The description, or ``None``.
		"""
		return self._GetString("description")

	@Description.setter
	def Description(self, value: Nullable[str]) -> None:
		self._Set("description", value)

	@readonly
	def IsWithdrawn(self) -> bool:
		"""
		Read-only property telling whether the proposal was withdrawn.

		:returns: ``True``, if it was withdrawn.
		"""
		return self._Get("withdrawn", False) is True

	def Withdraw(self) -> None:
		"""
		Withdraw the proposal. It can't be recommended or chosen any more.
		"""
		self._Set("withdrawn", True)


@export
class Pipeline(Node):
	"""
	A CI run investigated for a finding or todo: its URL, result, what to do next and a comment.
	"""

	_KEY_ORDER:     ClassVar[tuple[str, ...]] = ("url", "result", "next-action", "checked-at", "comment")  #: Order of the keys.
	_MARKDOWN_KEYS: ClassVar[frozenset[str]]  = frozenset({"comment"})                                     #: Markdown keys.

	def __init__(
		self,
		url:        str,
		result:     PipelineResult,
		nextAction: Nullable[NextAction] = None,
		comment:    Nullable[str] = None,
		*,
		parent:     Nullable["WorkItem | RolloutTarget"] = None
	) -> None:
		"""
		Initializes a pipeline run, checked now.

		:param url:         URL of the run or job; identifies the entry.
		:param result:      The run's result.
		:param nextAction:  Optional, what to do next.
		:param comment:     Optional, Markdown comment: what was found.
		:param parent:      Optional, the finding, todo or rollout target.
		:raises ValueError: If parameter 'url' is None.
		:raises TypeError:  If parameter 'url' is not of type :class:`str`.
		:raises ValueError: If parameter 'url' is empty.
		"""
		super().__init__(parent=parent)

		if url is None:
			raise ValueError("Parameter 'url' is None.")
		elif not isinstance(url, str):
			ex = TypeError("Parameter 'url' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(url)}'.")
			raise ex
		elif url == "":
			raise ValueError("Parameter 'url' is empty.")

		self._Set("url", url)
		self.Result =     result
		self.NextAction = nextAction
		self.Comment =    comment
		self.MarkChecked()

	@readonly
	def Url(self) -> str:
		"""
		Read-only property to access the run's URL.

		:returns: The URL.
		"""
		return str(self._node["url"])

	@property
	def Result(self) -> PipelineResult:
		"""
		Property to access the run's result.

		:returns: The result.
		"""
		return PipelineResult(str(self._node["result"]))

	@Result.setter
	def Result(self, value: PipelineResult) -> None:
		if value is None:
			raise ValueError("Parameter 'result' is None.")
		elif not isinstance(value, PipelineResult):
			ex = TypeError("Parameter 'result' is not of type 'PipelineResult'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("result", value.value)

	@property
	def NextAction(self) -> Nullable[NextAction]:
		"""
		Property to access what to do next. Assigning ``None`` removes it.

		:returns: The next action, or ``None``.
		"""
		value = self._GetString("next-action")

		return None if value is None else NextAction(value)

	@NextAction.setter
	def NextAction(self, value: Nullable[NextAction]) -> None:
		if value is not None and not isinstance(value, NextAction):
			ex = TypeError("Parameter 'nextAction' is not of type 'NextAction'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("next-action", None if value is None else value.value)

	@readonly
	def CheckedAt(self) -> str:
		"""
		Read-only property to access when the run was last looked at.

		:returns: The timestamp.
		"""
		return str(self._node["checked-at"])

	@property
	def Comment(self) -> Nullable[str]:
		"""
		Property to access the Markdown comment. Assigning ``None`` or a blank text removes it.

		:returns: The comment, or ``None``.
		"""
		return self._GetString("comment")

	@Comment.setter
	def Comment(self, value: Nullable[str]) -> None:
		self._Set("comment", value)

	def MarkChecked(self) -> None:
		"""
		Record that the run was looked at now (``checked-at``).
		"""
		self._Set("checked-at", Timestamp.Now())


@export
class Item(TitledNode):
	"""
	Base-class of findings, todos and questions: what every item has.
	"""

	KIND: ClassVar[Kind]  #: The kind of the item, set by each derived class.

	_KEY_ORDER:     ClassVar[tuple[str, ...]] = (
		"id", "title", "status", "priority", "effort", "labels", "description", "repositories",
		"proposals", "recommended", "recommendation", "chosen", "answer", "answered-at", "answered-by",
		"locations", "pipelines", "related-ids", "related-issues", "related-pullrequests",
		"created-at", "created-by", "last-updated-at", "last-asked-at", "ask-count",
	)                                                                                                      #: Order of the keys.
	_MARKDOWN_KEYS: ClassVar[frozenset[str]]  = frozenset({"description", "answer", "recommendation"})     #: Markdown keys.

	def __init__(
		self,
		itemId:       ItemId,
		title:        str,
		status:       Nullable[Status] = None,
		priority:     Nullable[Priority] = None,
		labels:       Nullable[Iterable[str]] = None,
		description:  Nullable[str] = None,
		locations:    Nullable[Iterable[str]] = None,
		relatedIds:   Nullable[Iterable[ItemId]] = None,
		issues:       Nullable[Iterable[str]] = None,
		pullRequests: Nullable[Iterable[str]] = None,
		createdBy:    str = "human",
		*,
		parent:       Nullable["YAMLFile"] = None
	) -> None:
		"""
		Initializes an item, created now.

		:param itemId:       The item's ID.
		:param title:        One-line title.
		:param status:       Optional, initial status. Default: the kind's :attr:`~pyFindings.Model.Kind.InitialStatus`.
		:param priority:     Optional, priority. Default: ``medium``.
		:param labels:       Optional, labels.
		:param description:  Optional, Markdown description.
		:param locations:    Optional, code locations ``path[:line[-line]]``.
		:param relatedIds:   Optional, related items, also of other repositories.
		:param issues:       Optional, related issues: ``#12``, ``owner/repo#12`` or a URL.
		:param pullRequests: Optional, related pull requests, written like issues.
		:param createdBy:    Optional, who created it. Default: ``human``.
		:param parent:       Optional, the database.
		"""
		super().__init__(parent=parent)
		now = Timestamp.Now()

		self.Id =           itemId
		self.Title =        title
		self.Status =       self.KIND.InitialStatus if status is None else status
		self.Priority =     Priority.Medium if priority is None else priority
		self.Labels =       [] if labels is None else labels
		self.Description =  description
		self.Locations =    [] if locations is None else locations
		self.RelatedIds =   [] if relatedIds is None else relatedIds
		self.Issues =       [] if issues is None else issues
		self.PullRequests = [] if pullRequests is None else pullRequests
		self._Set("created-at", now)
		self._Set("created-by", createdBy)
		self._Set("last-updated-at", now)

	@property
	def Id(self) -> ItemId:
		"""
		Property to access the item's ID. Only ``renumber`` assigns a new one.

		:returns: The ID.
		"""
		return ItemId.Parse(str(self._node["id"]))

	@Id.setter
	def Id(self, value: ItemId) -> None:
		if value is None:
			raise ValueError("Parameter 'itemId' is None.")
		elif not isinstance(value, ItemId):
			ex = TypeError("Parameter 'itemId' is not of type 'ItemId'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex
		elif value.Counter is not self.KIND.Counter:
			ex = ValueError(f"Parameter 'itemId' is not an ID of a {self.KIND}.")
			ex.add_note(f"Got value '{value}'.")
			raise ex

		self._Set("id", str(value))

	@property
	def Status(self) -> Status:
		"""
		Property to access the status. Assigning requires the status enumeration of the item's kind.

		:returns: The status.
		"""
		return self.KIND.StatusType(str(self._node["status"]))

	@Status.setter
	def Status(self, value: Status) -> None:
		if value is None:
			raise ValueError("Parameter 'status' is None.")
		elif not isinstance(value, self.KIND.StatusType):
			ex = TypeError(f"Parameter 'status' is not of type '{self.KIND.StatusType.__name__}'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("status", value.value)

	@readonly
	def IsClosed(self) -> bool:
		"""
		Read-only property telling whether the item is closed.

		:returns: ``True``, if its status is a closed one, e.g. ``resolved``, ``done`` or ``answered``.
		"""
		return self.Status.IsClosed

	@property
	def Priority(self) -> Priority:
		"""
		Property to access the priority.

		:returns: The priority.
		"""
		return Priority(str(self._node["priority"]))

	@Priority.setter
	def Priority(self, value: Priority) -> None:
		if value is None:
			raise ValueError("Parameter 'priority' is None.")
		elif not isinstance(value, Priority):
			ex = TypeError("Parameter 'priority' is not of type 'Priority'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("priority", value.value)

	@property
	def Description(self) -> Nullable[str]:
		"""
		Property to access the Markdown description. Assigning ``None`` or a blank text removes it.

		:returns: The description, or ``None``.
		"""
		return self._GetString("description")

	@Description.setter
	def Description(self, value: Nullable[str]) -> None:
		if value is not None and not isinstance(value, str):
			ex = TypeError("Parameter 'description' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("description", value)

	@property
	def Labels(self) -> list[str]:
		"""
		Property to access the labels. Reading returns a copy; assign a new list to change them.

		Assigning drops duplicates and raises :exc:`ValueError` for ``None`` and :exc:`TypeError` for a value that isn't
		an iterable of :class:`str`. The same holds for :attr:`Locations`, :attr:`Issues` and :attr:`PullRequests`.

		:returns: The labels.
		"""
		return self._GetStrings("labels")

	@Labels.setter
	def Labels(self, values: Iterable[str]) -> None:
		if values is None:
			raise ValueError("Parameter 'labels' is None.")
		elif isinstance(values, str) or not isinstance(values, Iterable):
			ex = TypeError("Parameter 'labels' is not an iterable of 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(values)}'.")
			raise ex

		valueList: list[str] = []
		for value in values:
			if not isinstance(value, str):
				ex = TypeError("Parameter 'labels' contains a value not of type 'str'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex
			elif value not in valueList:
				valueList.append(value)

		self._Set("labels", valueList)

	@property
	def Locations(self) -> list[str]:
		"""
		Property to access the code locations ``path[:line[-line]][@commit]``. Reading returns a copy.

		Assigning raises :exc:`ValueError` for a value that isn't a :class:`~pyFindings.Model.Location`.

		:returns: The locations.
		"""
		return self._GetStrings("locations")

	@Locations.setter
	def Locations(self, values: Iterable[str]) -> None:
		if values is None:
			raise ValueError("Parameter 'locations' is None.")
		elif isinstance(values, str) or not isinstance(values, Iterable):
			ex = TypeError("Parameter 'locations' is not an iterable of 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(values)}'.")
			raise ex

		valueList: list[str] = []
		for value in values:
			if not isinstance(value, str):
				ex = TypeError("Parameter 'locations' contains a value not of type 'str'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex

			Location.Parse(value)
			if value not in valueList:
				valueList.append(value)

		self._Set("locations", valueList)

	@property
	def Issues(self) -> list[str]:
		"""
		Property to access the related issues. Reading returns a copy.

		:returns: The issue references.
		"""
		return self._GetStrings("related-issues")

	@Issues.setter
	def Issues(self, values: Iterable[str]) -> None:
		if values is None:
			raise ValueError("Parameter 'issues' is None.")
		elif isinstance(values, str) or not isinstance(values, Iterable):
			ex = TypeError("Parameter 'issues' is not an iterable of 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(values)}'.")
			raise ex

		valueList: list[str] = []
		for value in values:
			if not isinstance(value, str):
				ex = TypeError("Parameter 'issues' contains a value not of type 'str'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex
			elif value not in valueList:
				valueList.append(value)

		self._Set("related-issues", valueList)

	@property
	def PullRequests(self) -> list[str]:
		"""
		Property to access the related pull requests. Reading returns a copy.

		:returns: The pull request references.
		"""
		return self._GetStrings("related-pullrequests")

	@PullRequests.setter
	def PullRequests(self, values: Iterable[str]) -> None:
		if values is None:
			raise ValueError("Parameter 'pullRequests' is None.")
		elif isinstance(values, str) or not isinstance(values, Iterable):
			ex = TypeError("Parameter 'pullRequests' is not an iterable of 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(values)}'.")
			raise ex

		valueList: list[str] = []
		for value in values:
			if not isinstance(value, str):
				ex = TypeError("Parameter 'pullRequests' contains a value not of type 'str'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex
			elif value not in valueList:
				valueList.append(value)

		self._Set("related-pullrequests", valueList)

	@property
	def RelatedIds(self) -> list[ItemId]:
		"""
		Property to access the related items, also of other repositories. Reading returns a copy.

		Relations are kept both ways by :class:`~pyFindings.Workspace.Workspace`.

		:returns: The related IDs.
		"""
		return [ItemId.Parse(value) for value in self._GetStrings("related-ids")]

	@RelatedIds.setter
	def RelatedIds(self, values: Iterable[ItemId]) -> None:
		if values is None:
			raise ValueError("Parameter 'relatedIds' is None.")
		elif not isinstance(values, Iterable):
			ex = TypeError("Parameter 'relatedIds' is not an iterable of 'ItemId'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(values)}'.")
			raise ex

		idList: list[str] = []
		for value in values:
			if not isinstance(value, ItemId):
				ex = TypeError("Parameter 'relatedIds' contains a value not of type 'ItemId'.")
				ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
				raise ex
			elif str(value) not in idList:
				idList.append(str(value))

		self._Set("related-ids", idList)

	@readonly
	def CreatedAt(self) -> str:
		"""
		Read-only property to access when the item was created.

		:returns: The timestamp.
		"""
		return str(self._node["created-at"])

	@readonly
	def CreatedBy(self) -> str:
		"""
		Read-only property to access who created the item.

		:returns: ``claude``, a user name or ``human``.
		"""
		return str(self._node["created-by"])

	@readonly
	def LastUpdatedAt(self) -> str:
		"""
		Read-only property to access when the item's content last changed.

		:returns: The timestamp.
		"""
		return str(self._node["last-updated-at"])

	def Touch(self) -> None:
		"""
		Record that the content changed now (``last-updated-at``).
		"""
		self._Set("last-updated-at", Timestamp.Now())

	def SearchTexts(self) -> Iterable[str]:
		"""
		Return the texts ``list --text`` searches.

		:returns: Title, description and the texts of derived classes.
		"""
		yield self.Title
		if (description := self.Description) is not None:
			yield description

	def RewriteIds(self, rewriter: "IdRewriter", dryRun: bool) -> bool:
		"""
		Rewrite related IDs and the IDs mentioned in the texts, during ``renumber``.

		:param rewriter: The rewriter.
		:param dryRun:   If ``True``, only report whether something would change.
		:returns:        ``True``, if the item changes.
		"""
		changed = False
		related = self._GetStrings("related-ids")
		if (newRelated := rewriter.RewriteRelatedIds(related)) is not None:
			changed = True
			if not dryRun:
				self._Set("related-ids", newRelated)

		for key in ("title", "description"):
			changed |= self._RewriteText(key, rewriter, dryRun)

		return changed

	def ToMarkdown(self) -> str:
		"""
		Format the item as a Markdown section, ready to present.

		:returns: The Markdown text.
		"""
		return "\n\n".join(self._MarkdownParts())

	def _MarkdownFacts(self) -> list[str]:
		"""
		Return the facts shown below the heading.

		:returns: Status, priority, labels and the facts of derived classes.
		"""
		facts = [str(self.Status), f"priority {self.Priority}"]
		if labels := self.Labels:
			facts.append(f"labels: {', '.join(labels)}")

		return facts

	def _MarkdownParts(self) -> list[str]:
		"""
		Return the paragraphs of :meth:`ToMarkdown`.

		:returns: Heading, facts, description and references.
		"""
		parts = [f"### {self.Id}: {self.Title}", f"*{', '.join(self._MarkdownFacts())}*"]
		if (description := self.Description) is not None:
			parts.append(description.rstrip("\n"))

		return parts

	def _MarkdownReferences(self) -> Nullable[str]:
		"""
		Return the references paragraph: locations, related items, issues and pull requests.

		:returns: The paragraph, or ``None`` without references.
		"""
		references = []
		if locations := self.Locations:
			references.append("Locations: " + ", ".join(f"`{location}`" for location in locations))
		for title, values in (
			("Related", [str(relatedId) for relatedId in self.RelatedIds]),
			("Issues",  self.Issues),
			("PRs",     self.PullRequests)
		):
			if values:
				references.append(f"{title}: {', '.join(values)}")

		return "\n".join(references) if references else None


@export
class EstimatedItem(Item):
	"""
	Base-class of the items with an effort estimate: findings, todos and rollouts.
	"""

	@property
	def Effort(self) -> Nullable[Effort]:
		"""
		Property to access the estimated effort. Assigning ``None`` removes it.

		:returns: The effort, or ``None`` if it wasn't estimated.
		"""
		value = self._GetString("effort")

		return None if value is None else Effort(value)

	@Effort.setter
	def Effort(self, value: Nullable[Effort]) -> None:
		if value is not None and not isinstance(value, Effort):
			ex = TypeError("Parameter 'effort' is not of type 'Effort'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("effort", None if value is None else value.value)

	def _MarkdownFacts(self) -> list[str]:
		"""
		Return the facts shown below the heading, including the effort.

		:returns: The facts.
		"""
		facts = super()._MarkdownFacts()
		if (effort := self.Effort) is not None:
			facts.insert(2, f"effort {effort}")

		return facts


@export
class WorkItem(EstimatedItem):
	"""
	Base-class of findings and todos: items somebody works on, with the CI runs investigated for them.
	"""

	@readonly
	def Pipelines(self) -> list[Pipeline]:
		"""
		Read-only property returning the investigated CI runs.

		:returns: The pipeline runs, in the file's order.
		"""
		return [Pipeline.Parse(node, parent=self) for node in self._node.get("pipelines", ())]

	def GetPipeline(self, url: str) -> Nullable[Pipeline]:
		"""
		Return a pipeline run by its URL.

		:param url: The run's URL.
		:returns:   The pipeline run, or ``None``.
		"""
		return next((pipeline for pipeline in self.Pipelines if pipeline.Url == url), None)

	def AddPipeline(self, pipeline: Pipeline) -> None:
		"""
		Add a pipeline run.

		:param pipeline:       The pipeline run.
		:raises ValueError:    If parameter 'pipeline' is None.
		:raises TypeError:     If parameter 'pipeline' is not of type :class:`Pipeline`.
		:raises PipelineError: If the item lists a run with this URL already.
		"""
		if pipeline is None:
			raise ValueError("Parameter 'pipeline' is None.")
		elif not isinstance(pipeline, Pipeline):
			ex = TypeError("Parameter 'pipeline' is not of type 'Pipeline'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(pipeline)}'.")
			raise ex
		elif self.GetPipeline(pipeline.Url) is not None:
			ex = PipelineError(f"{self.Id} lists pipeline '{pipeline.Url}' already.", self.Id, pipeline.Url)
			ex.add_note("Use 'update-pipeline' to change it.")
			raise ex

		pipeline.Parent = self
		pipelines = list(self._node.get("pipelines", ()))
		pipelines.append(pipeline.YAMLNode)
		self._Set("pipelines", pipelines)

	def RemovePipeline(self, url: str) -> None:
		"""
		Remove a pipeline run.

		:param url:            The run's URL.
		:raises PipelineError: If the item doesn't list a run with this URL.
		"""
		pipelines = [node for node in self._node.get("pipelines", ()) if node["url"] != url]
		if len(pipelines) == len(self._node.get("pipelines", ())):
			raise PipelineError(f"{self.Id} doesn't list pipeline '{url}'.", self.Id, url)

		self._Set("pipelines", pipelines)

	def RewriteIds(self, rewriter: "IdRewriter", dryRun: bool) -> bool:
		"""
		Rewrite IDs as :meth:`Item.RewriteIds` does, and in the pipeline comments.

		:param rewriter: The rewriter.
		:param dryRun:   If ``True``, only report whether something would change.
		:returns:        ``True``, if the item changes.
		"""
		changed = super().RewriteIds(rewriter, dryRun)
		for pipeline in self.Pipelines:
			changed |= pipeline._RewriteText("comment", rewriter, dryRun)

		return changed

	def _MarkdownParts(self) -> list[str]:
		"""
		Return the paragraphs of :meth:`ToMarkdown`, including the pipeline runs.

		:returns: The paragraphs.
		"""
		parts = super()._MarkdownParts()
		if pipelines := self.Pipelines:
			lines = ["**Pipelines**", ""]
			for pipeline in pipelines:
				action = "" if (nextAction := pipeline.NextAction) is None else f" -> {nextAction}"
				lines.append(f"- {pipeline.Result}{action}: {pipeline.Url} (checked {pipeline.CheckedAt})")
				if (comment := pipeline.Comment) is not None:
					lines.append(f"  {_IndentMarkdown(comment)}")
			parts.append("\n".join(lines))
		if (references := self._MarkdownReferences()) is not None:
			parts.append(references)

		return parts


@export
class Finding(WorkItem):
	"""Something observed: a bug, a risk, a smell, an inconsistency, a missing test."""

	KIND: ClassVar[Kind] = Kind.Finding  #: Kind of the item.


@export
class Todo(WorkItem):
	"""Work somebody committed to do later."""

	KIND: ClassVar[Kind] = Kind.Todo  #: Kind of the item.


@export
class Question(Item):
	"""
	A decision or information needed from a human: proposals, a recommendation and the answer.
	"""

	KIND: ClassVar[Kind] = Kind.Question  #: Kind of the item.

	def __init__(
		self,
		itemId:       ItemId,
		title:        str,
		status:       Nullable[Status] = None,
		priority:     Nullable[Priority] = None,
		labels:       Nullable[Iterable[str]] = None,
		description:  Nullable[str] = None,
		locations:    Nullable[Iterable[str]] = None,
		relatedIds:   Nullable[Iterable[ItemId]] = None,
		issues:       Nullable[Iterable[str]] = None,
		pullRequests: Nullable[Iterable[str]] = None,
		createdBy:    str = "human",
		*,
		parent:       Nullable["YAMLFile"] = None
	) -> None:
		"""
		Initializes a question, never asked so far.

		:param itemId:       The question's ID.
		:param title:        One-line title.
		:param status:       Optional, initial status. Default: ``open``.
		:param priority:     Optional, priority. Default: ``medium``.
		:param labels:       Optional, labels.
		:param description:  Optional, Markdown description.
		:param locations:    Optional, code locations ``path[:line[-line]]``.
		:param relatedIds:   Optional, related items, also of other repositories.
		:param issues:       Optional, related issues.
		:param pullRequests: Optional, related pull requests.
		:param createdBy:    Optional, who created it. Default: ``human``.
		:param parent:       Optional, the database.
		"""
		super().__init__(
			itemId, title, status, priority, labels, description, locations, relatedIds, issues, pullRequests, createdBy,
			parent=parent
		)
		self._Set("ask-count", 0)

	@readonly
	def Proposals(self) -> dict[str, Proposal]:
		"""
		Read-only property returning the proposals by label, withdrawn ones included.

		:returns: The proposals.
		"""
		return {
			str(label): Proposal.ParseProposal(str(label), node, parent=self)
			for label, node in self._node.get("proposals", {}).items()
		}

	def GetProposal(self, label: str) -> Proposal:
		"""
		Return a proposal.

		:param label:          The label.
		:returns:              The proposal.
		:raises ProposalError: If the question has no proposal with this label.
		"""
		if (proposal := self.Proposals.get(label)) is None:
			ex = ProposalError(f"{self.Id} has no proposal '{label}'.", self.Id, label)
			proposals = ", ".join(self.Proposals) if len(self.Proposals) > 0 else "none"
			ex.add_note(f"Its proposals: {proposals}.")
			raise ex

		return proposal

	def _GetActiveProposal(self, label: str) -> Proposal:
		"""
		Return a proposal that wasn't withdrawn.

		:param label:          The label.
		:returns:              The proposal.
		:raises ProposalError: If there is no such proposal, or it was withdrawn.
		"""
		if (proposal := self.GetProposal(label)).IsWithdrawn:
			raise ProposalError(f"Proposal {label} of {self.Id} was withdrawn.", self.Id, label)

		return proposal

	def AddProposal(self, title: str, description: Nullable[str] = None) -> Proposal:
		"""
		Add a proposal with the next free label.

		:param title:          One-line title.
		:param description:    Optional, Markdown description.
		:returns:              The new proposal.
		:raises ProposalError: If the question has :data:`MAXIMUM_PROPOSALS` proposals already.
		"""
		proposals = self._node.get("proposals") or CommentedMap()
		if len(proposals) >= MAXIMUM_PROPOSALS:
			raise ProposalError(f"{self.Id} has {MAXIMUM_PROPOSALS} proposals already, one per label A to Z.", self.Id, "Z")

		proposal = Proposal(chr(ord("A") + len(proposals)), title, description, parent=self)
		proposals[proposal.Label] = proposal.YAMLNode
		self._Set("proposals", proposals)

		return proposal

	def WithdrawProposal(self, label: str) -> None:
		"""
		Withdraw a proposal. Its label isn't reused; a recommendation of it is removed.

		:param label:          The label.
		:raises ProposalError: If the question has no proposal with this label.
		"""
		self.GetProposal(label).Withdraw()
		if self._Get("recommended") == label:
			self._Set("recommended", None)
			self._Set("recommendation", None)

	@readonly
	def Recommended(self) -> Nullable[str]:
		"""
		Read-only property to access the label of the recommended proposal.

		:returns: The label, or ``None``.
		"""
		return self._GetString("recommended")

	@readonly
	def Recommendation(self) -> Nullable[str]:
		"""
		Read-only property to access why the recommended proposal is recommended (Markdown).

		:returns: The reason, or ``None``.
		"""
		return self._GetString("recommendation")

	def Recommend(self, label: str, reason: Nullable[str]) -> None:
		"""
		Recommend a proposal.

		:param label:          The label.
		:param reason:         Markdown text: why this proposal.
		:raises ProposalError: If there is no such proposal, or it was withdrawn.
		:raises ValueError:    If the reason is empty.
		"""
		self._GetActiveProposal(label)
		if reason is None or reason.strip() == "":
			raise ValueError("Recommendation without a reason.")

		self._Set("recommended", label)
		self._Set("recommendation", reason)

	@readonly
	def Chosen(self) -> Nullable[str]:
		"""
		Read-only property to access the label of the chosen proposal.

		:returns: The label, or ``None``.
		"""
		return self._GetString("chosen")

	@property
	def Answer(self) -> Nullable[str]:
		"""
		Property to access the Markdown answer. Assigning ``None`` or a blank text removes it.

		:returns: The answer, or ``None``.
		"""
		return self._GetString("answer")

	@Answer.setter
	def Answer(self, value: Nullable[str]) -> None:
		self._Set("answer", value)

	def SetAnswer(self, chosen: Nullable[str], answer: Nullable[str], answeredBy: str) -> None:
		"""
		Record the answer and close the question as ``answered``.

		:param chosen:         Optional, the label of the chosen proposal.
		:param answer:         Optional, the Markdown answer.
		:param answeredBy:     Who answered.
		:raises ValueError:    If neither a proposal is chosen nor an answer is given.
		:raises ProposalError: If the chosen proposal doesn't exist or was withdrawn.
		"""
		if chosen is None and (answer is None or answer.strip() == ""):
			ex = ValueError("Answer without a chosen proposal and without a text.")
			ex.add_note("Give --choose=LABEL, --answer=TEXT or both.")
			raise ex

		if chosen is not None:
			self._GetActiveProposal(chosen)
			self._Set("chosen", chosen)
		if answer is not None:
			self.Answer = answer

		self.Status = QuestionStatus.Answered
		self._Set("answered-at", Timestamp.Now())
		self._Set("answered-by", answeredBy)

	@readonly
	def AnsweredBy(self) -> Nullable[str]:
		"""
		Read-only property to access who answered.

		:returns: The name, or ``None``.
		"""
		return self._GetString("answered-by")

	@readonly
	def AnsweredAt(self) -> Nullable[str]:
		"""
		Read-only property to access when the question was answered.

		:returns: The timestamp, or ``None``.
		"""
		return self._GetString("answered-at")

	@readonly
	def LastAskedAt(self) -> Nullable[str]:
		"""
		Read-only property to access when the question was last presented.

		:returns: The timestamp, or ``None`` if it was never presented.
		"""
		return self._GetString("last-asked-at")

	@readonly
	def AskCount(self) -> int:
		"""
		Read-only property to access how often the question was presented.

		:returns: The count.
		"""
		return int(self._Get("ask-count", 0))

	def MarkAsked(self) -> None:
		"""
		Record that the question was presented now: ``last-asked-at`` and ``ask-count``. The content doesn't change, so
		``last-updated-at`` doesn't either.
		"""
		self._Set("last-asked-at", Timestamp.Now())
		self._Set("ask-count", self.AskCount + 1)

	def SearchTexts(self) -> Iterable[str]:
		"""
		Return the texts ``list --text`` searches.

		:returns: Title, description, answer, recommendation and the proposals' texts.
		"""
		yield from super().SearchTexts()
		for value in (self.Answer, self.Recommendation):
			if value is not None:
				yield value
		for proposal in self.Proposals.values():
			yield proposal.Title
			if (description := proposal.Description) is not None:
				yield description

	def RewriteIds(self, rewriter: "IdRewriter", dryRun: bool) -> bool:
		"""
		Rewrite IDs as :meth:`Item.RewriteIds` does, and in answer, recommendation and proposals.

		:param rewriter: The rewriter.
		:param dryRun:   If ``True``, only report whether something would change.
		:returns:        ``True``, if the question changes.
		"""
		changed = super().RewriteIds(rewriter, dryRun)
		for key in ("answer", "recommendation"):
			changed |= self._RewriteText(key, rewriter, dryRun)
		for proposal in self.Proposals.values():
			for key in ("title", "description"):
				changed |= proposal._RewriteText(key, rewriter, dryRun)

		return changed

	def _MarkdownFacts(self) -> list[str]:
		"""
		Return the facts shown below the heading, including how often the question was asked.

		:returns: The facts.
		"""
		facts = super()._MarkdownFacts()
		if (lastAskedAt := self.LastAskedAt) is not None:
			facts.append(f"asked {self.AskCount}x, last {lastAskedAt}")

		return facts

	def _MarkdownParts(self) -> list[str]:
		"""
		Return the paragraphs of :meth:`ToMarkdown`: proposals, recommendation and answer included.

		:returns: The paragraphs.
		"""
		parts = super()._MarkdownParts()
		if proposals := self.Proposals:
			lines = ["**Proposals**", ""]
			for label, proposal in proposals.items():
				note = " *(withdrawn)*" if proposal.IsWithdrawn else " *(recommended)*" if label == self.Recommended else ""
				lines.append(f"- **{label}**: {proposal.Title}{note}")
				if (description := proposal.Description) is not None:
					lines.append(f"  {_IndentMarkdown(description)}")
			parts.append("\n".join(lines))
		if (recommendation := self.Recommendation) is not None:
			parts.append(f"**Recommendation ({self.Recommended}):** {recommendation.rstrip()}")
		if self.Answer is not None or self.Chosen is not None:
			chosen = "" if self.Chosen is None else f": proposal {self.Chosen}"
			answer = f"**Answer** ({self.AnsweredBy}, {self.AnsweredAt}){chosen}"
			if self.Answer is not None:
				answer += f"\n\n{self.Answer.rstrip()}"
			parts.append(answer)
		if (references := self._MarkdownReferences()) is not None:
			parts.append(references)

		return parts


@export
class RolloutTarget(Node):
	"""
	A repository a rollout applies to: its state, branch, pull request and the CI runs investigated for it.
	"""

	_KEY_ORDER:     ClassVar[tuple[str, ...]] = ("state", "branch", "pull-request", "pipelines", "comment", "updated-at")  #: Order of the keys.
	_MARKDOWN_KEYS: ClassVar[frozenset[str]]  = frozenset({"comment"})                                                     #: Markdown keys.

	_prefix: str  #: The repository's prefix, the target's key in the rollout's ``repositories``.

	def __init__(self, prefix: str, *, parent: Nullable["Rollout"] = None) -> None:
		"""
		Initializes a target in state ``pending``.

		:param prefix:      The repository's prefix.
		:param parent:      Optional, the rollout.
		:raises ValueError: If parameter 'prefix' is None.
		:raises TypeError:  If parameter 'prefix' is not of type :class:`str`.
		"""
		super().__init__(parent=parent)

		if prefix is None:
			raise ValueError("Parameter 'prefix' is None.")
		elif not isinstance(prefix, str):
			ex = TypeError("Parameter 'prefix' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(prefix)}'.")
			raise ex

		self._prefix = prefix
		self.State =   RolloutState.Pending

	@classmethod
	def ParseTarget(cls, prefix: str, node: CommentedMap, *, parent: Nullable["Rollout"] = None) -> Self:
		"""
		Wrap the mapping of a rollout target loaded from a file.

		:param prefix: The repository's prefix.
		:param node:   The mapping.
		:param parent: Optional, the rollout.
		:returns:      The target.
		"""
		target = cls.Parse(node, parent=parent)
		target._prefix = prefix

		return target

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the repository's prefix (:attr:`_prefix`).

		:returns: The prefix.
		"""
		return self._prefix

	@property
	def State(self) -> RolloutState:
		"""
		Property to access the rollout's state in this repository. Assigning records when it changed (``updated-at``).

		:returns: The state.
		"""
		return RolloutState(str(self._node["state"]))

	@State.setter
	def State(self, value: RolloutState) -> None:
		if value is None:
			raise ValueError("Parameter 'state' is None.")
		elif not isinstance(value, RolloutState):
			ex = TypeError("Parameter 'state' is not of type 'RolloutState'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex

		self._Set("state", value.value)
		self._Set("updated-at", Timestamp.Now())

	@property
	def Branch(self) -> Nullable[str]:
		"""
		Property to access the branch the change is made on. Assigning ``None`` removes it.

		:returns: The branch name, or ``None``.
		"""
		return self._GetString("branch")

	@Branch.setter
	def Branch(self, value: Nullable[str]) -> None:
		self._Set("branch", value)

	@property
	def PullRequest(self) -> Nullable[str]:
		"""
		Property to access the pull request: ``#12``, ``owner/repo#12`` or a URL. Assigning ``None`` removes it.

		:returns: The pull request, or ``None``.
		"""
		return self._GetString("pull-request")

	@PullRequest.setter
	def PullRequest(self, value: Nullable[str]) -> None:
		self._Set("pull-request", value)

	@property
	def Comment(self) -> Nullable[str]:
		"""
		Property to access the Markdown comment. Assigning ``None`` or a blank text removes it.

		:returns: The comment, or ``None``.
		"""
		return self._GetString("comment")

	@Comment.setter
	def Comment(self, value: Nullable[str]) -> None:
		self._Set("comment", value)

	@readonly
	def UpdatedAt(self) -> str:
		"""
		Read-only property to access when the state last changed.

		:returns: The timestamp.
		"""
		return str(self._node["updated-at"])

	@readonly
	def Pipelines(self) -> list[Pipeline]:
		"""
		Read-only property returning the CI runs investigated in this repository.

		:returns: The pipeline runs, in the file's order.
		"""
		return [Pipeline.Parse(node, parent=self) for node in self._node.get("pipelines", ())]

	def SetPipeline(self, url: str, result: Nullable[PipelineResult], nextAction: Nullable[NextAction] = None) -> None:
		"""
		Add a CI run, or update the one with this URL; ``checked-at`` is set to now.

		:param url:         The run's URL.
		:param result:      The run's result; required for a new run.
		:param nextAction:  Optional, what to do next.
		:raises ValueError: If a new run has no result.
		"""
		if (pipeline := next((pipeline for pipeline in self.Pipelines if pipeline.Url == url), None)) is None:
			if result is None:
				ex = ValueError(f"Pipeline '{url}' is new and has no result.")
				ex.add_note("Give --result=RESULT.")
				raise ex

			pipeline = Pipeline(url, result, nextAction, parent=self)
			self._Set("pipelines", [*(self._node.get("pipelines", ())), pipeline.YAMLNode])
		else:
			if result is not None:
				pipeline.Result = result
			if nextAction is not None:
				pipeline.NextAction = nextAction
			pipeline.MarkChecked()


@export
class Rollout(EstimatedItem):
	"""
	A change applied to several repositories, e.g. a new pipeline version or a renamed API, tracked per repository.

	The rollout's status follows its repositories: it becomes ``ongoing`` when the first repository leaves ``pending``,
	and ``finished`` when the change is merged everywhere. ``paused`` is set by hand.
	"""

	KIND: ClassVar[Kind] = Kind.Rollout  #: Kind of the item.

	@readonly
	def Targets(self) -> dict[str, RolloutTarget]:
		"""
		Read-only property returning the repositories the rollout applies to.

		:returns: The targets by repository prefix, in the file's order.
		"""
		return {
			str(prefix): RolloutTarget.ParseTarget(str(prefix), node, parent=self)
			for prefix, node in self._node.get("repositories", {}).items()
		}

	def GetTarget(self, prefix: str) -> RolloutTarget:
		"""
		Return the target of a repository.

		:param prefix:       The repository's prefix.
		:returns:            The target.
		:raises TargetError: If the rollout doesn't apply to the repository.
		"""
		if (target := self.Targets.get(prefix)) is None:
			ex = TargetError(f"{self.Id} doesn't apply to repository '{prefix}'.", self.Id, prefix)
			targets = ", ".join(self.Targets) if len(self.Targets) > 0 else "none"
			ex.add_note(f"It applies to: {targets}. Add it with: findings add-target {self.Id} {prefix}")
			raise ex

		return target

	def AddTarget(self, prefix: str) -> RolloutTarget:
		"""
		Add a repository in state ``pending``.

		:param prefix:       The repository's prefix.
		:returns:            The new target.
		:raises TargetError: If the rollout applies to the repository already.
		"""
		repositories = self._node.get("repositories") or CommentedMap()
		if prefix in repositories:
			raise TargetError(f"{self.Id} applies to repository '{prefix}' already.", self.Id, prefix)

		target = RolloutTarget(prefix, parent=self)
		repositories[prefix] = target.YAMLNode
		self._Set("repositories", repositories)
		self.UpdateStatus()

		return target

	def RemoveTarget(self, prefix: str) -> None:
		"""
		Remove a repository.

		:param prefix:       The repository's prefix.
		:raises TargetError: If the rollout doesn't apply to the repository.
		"""
		self.GetTarget(prefix)
		repositories = self._node["repositories"]
		del repositories[prefix]
		self._Set("repositories", repositories)
		self.UpdateStatus()

	@readonly
	def Progress(self) -> tuple[int, int]:
		"""
		Read-only property returning how far the rollout is.

		:returns: Number of repositories in state ``pr-merged``, and number of repositories.
		"""
		targets = self.Targets.values()

		return sum(1 for target in targets if target.State is RolloutState.PullRequestMerged), len(targets)

	def UpdateStatus(self) -> None:
		"""
		Derive the rollout's status from its repositories.

		* ``not-started`` becomes ``ongoing`` when a repository leaves ``pending``,
		* ``not-started``, ``ongoing`` and ``paused`` become ``finished`` when every repository is merged,
		* ``finished`` becomes ``ongoing`` again when a repository isn't merged any more, or one is added.
		"""
		merged, total = self.Progress
		states = {target.State for target in self.Targets.values()}
		status: Status = self.Status
		newStatus: Status
		if total > 0 and merged == total:
			newStatus = RolloutStatus.Finished
		elif status is RolloutStatus.Finished or (status is RolloutStatus.NotStarted and states - {RolloutState.Pending}):
			newStatus = RolloutStatus.Ongoing
		else:
			newStatus = status

		if newStatus is not status:
			self.Status = newStatus

	def RewriteIds(self, rewriter: "IdRewriter", dryRun: bool) -> bool:
		"""
		Rewrite IDs as :meth:`Item.RewriteIds` does, and in the targets' comments.

		:param rewriter: The rewriter.
		:param dryRun:   If ``True``, only report whether something would change.
		:returns:        ``True``, if the rollout changes.
		"""
		changed = super().RewriteIds(rewriter, dryRun)
		for target in self.Targets.values():
			changed |= target._RewriteText("comment", rewriter, dryRun)

		return changed

	def _MarkdownFacts(self) -> list[str]:
		"""
		Return the facts shown below the heading, including the progress.

		:returns: The facts.
		"""
		merged, total = self.Progress

		return [*super()._MarkdownFacts(), f"{merged}/{total} merged"]

	def _MarkdownParts(self) -> list[str]:
		"""
		Return the paragraphs of :meth:`ToMarkdown`, including a table of the repositories.

		:returns: The paragraphs.
		"""
		parts = super()._MarkdownParts()
		if targets := self.Targets:
			lines = ["| Repository | State | Branch | Pull request | Pipelines |", "|---|---|---|---|---|"]
			for prefix, target in targets.items():
				pipelines = ", ".join(f"{pipeline.Result}: {pipeline.Url}" for pipeline in target.Pipelines)
				branch =      "" if target.Branch is None else target.Branch
				pullRequest = "" if target.PullRequest is None else target.PullRequest
				lines.append(f"| {prefix} | {target.State} | {branch} | {pullRequest} | {pipelines} |")
			parts.append("\n".join(lines))
		if (references := self._MarkdownReferences()) is not None:
			parts.append(references)

		return parts


ITEM_CLASSES: dict[Kind, type[Item]] = {
	Kind.Finding:  Finding,
	Kind.Todo:     Todo,
	Kind.Question: Question,
	Kind.Rollout:  Rollout,
}
"""Item class per kind."""


def _IndentMarkdown(text: str) -> str:
	"""
	Indent the continuation lines of a text for a Markdown list item.

	:param text: The text.
	:returns:    The text with every line after the first indented by two spaces.
	"""
	return text.rstrip("\n").replace("\n", "\n  ")


@export
class IdRewriter(metaclass=ExtendedType, slots=True):
	"""
	Rewrites IDs in related IDs and texts during :meth:`~pyFindings.Workspace.Workspace.Renumber`.

	A mention is rewritten only as a whole word: ``T4`` in ``after T4.``, but not in ``XT4`` or ``T45``.
	"""

	_mapping:      dict[str, str]          #: Old ID to new ID.
	_archived:     frozenset[str]          #: IDs of archived items; references to them are removed.
	_replacements: dict[str, str]          #: Text replacing a mention, by ID.
	_pattern:      Nullable[Pattern[str]]  #: Matches every mention, or ``None`` if nothing is replaced.

	def __init__(self, mapping: dict[str, str], archivedText: dict[str, str]) -> None:
		"""
		Initializes the rewriter.

		:param mapping:      Old ID to new ID.
		:param archivedText: Archived ID to the text replacing its mentions, e.g. ``T4 (archived 2026-12-01)``.
		"""
		self._mapping =      mapping
		self._archived =     frozenset(archivedText)
		self._replacements = {**archivedText, **mapping}

		keys = sorted(self._replacements, key=len, reverse=True)
		self._pattern = re_compile(r"(?<![\w-])(" + "|".join(escape(key) for key in keys) + r")(?![\w-])") if keys else None

	def RewriteText(self, text: str) -> Nullable[str]:
		"""
		Rewrite the IDs mentioned in a text.

		:param text: The text.
		:returns:    The new text, or ``None`` if nothing changes.
		"""
		if self._pattern is None:
			return None

		result = self._pattern.sub(lambda match: self._replacements[match[1]], text)

		return None if result == text else result

	def RewriteRelatedIds(self, relatedIds: list[str]) -> Nullable[list[str]]:
		"""
		Map related IDs to their new IDs and drop references to archived items.

		:param relatedIds: The related IDs.
		:returns:          The new list, or ``None`` if nothing changes.
		"""
		result = [self._mapping.get(relatedId, relatedId) for relatedId in relatedIds if relatedId not in self._archived]

		return None if result == relatedIds else result
