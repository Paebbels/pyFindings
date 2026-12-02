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
Vocabulary of the database: kinds, statuses, priorities, pipeline values and IDs.

Every value written into a data file or given on the command line is a member of a :class:`Vocabulary`
enumeration. A member *is* its value - it goes into a file or a message without being unwrapped - and
:meth:`Vocabulary.Parse` converts user input, reporting the allowed values if it can't.
"""
from datetime              import datetime, timezone
from re                    import compile as re_compile
from typing                import Any, ClassVar, Optional as Nullable, Self, overload

from pyTooling.Common      import StringEnum, getFullyQualifiedName
from pyTooling.Decorators  import export, readonly
from pyTooling.MetaClasses import ExtendedType



__all__ = ["PREFIX_PATTERN", "REPOSITORY_NAME_PATTERN"]

PREFIX_PATTERN = re_compile(r"[A-Z]{1,6}")
"""A repository prefix: 1 to 6 upper-case letters."""

REPOSITORY_NAME_PATTERN = re_compile(r"[A-Za-z0-9._-]+")
"""A repository name; it becomes part of file names."""

_ID_PATTERN = re_compile(r"(?P<prefix>[A-Z]{1,6})(?:-(?P<tag>[QR]))?(?P<number>[1-9][0-9]*)")
"""An item ID: prefix, an optional sequence tag, and a number without leading zeros."""

_LOCATION_PATTERN = re_compile(r"(?P<path>[^:@\s][^:@]*)(?::(?P<first>[1-9][0-9]*)(?:-(?P<last>[1-9][0-9]*))?)?(?:@(?P<commit>[0-9a-f]{7,40}))?")
"""A code location: path, optional line or line range, optional commit."""

_WORD_BOUNDARY_PATTERN = re_compile(r"(?<=[a-z])(?=[A-Z])")
"""Position between a lower-case and an upper-case letter of a class name."""


@export
class Vocabulary(StringEnum):
	"""
	Base-class of the enumerations whose values appear in data files and on the command line.

	:meth:`Parse` reports a value no member carries as :exc:`ValueError` naming what the enumeration is, e.g.
	``'whenever' is not a priority.``, with a note listing the allowed values.
	"""

	@overload
	@classmethod
	def Parse(cls, value: str) -> Self: ...

	@overload
	@classmethod
	def Parse(cls, value: None) -> Nullable[Self]: ...

	@overload
	@classmethod
	def Parse(cls, value: Nullable[str]) -> Nullable[Self]: ...

	@classmethod
	def Parse(cls, value: Nullable[str]) -> Nullable[Self]:
		"""
		Convert a string to the member carrying that value.

		A missing value is ``None``: an option that wasn't given leaves a value unchanged. Only an enumeration whose
		missing value has a meaning - an output format - declares a ``DEFAULT`` alias, which is returned instead. Initial
		values of new items are set by their constructors (see :attr:`Kind.InitialStatus`).

		:param value:       The string to convert. ``None`` and the empty string mean *no value was given*.
		:returns:           The member carrying that value. If no value was given: ``DEFAULT``, if the
		                    enumeration declares one, otherwise ``None``.
		:raises TypeError:  If parameter 'value' is not of type :class:`str`.
		:raises ValueError: If no member of this enumeration carries that value. |br|
		                    The note lists the values it accepts.
		"""
		try:
			return super().Parse(value)
		except ValueError as cause:
			description = cls.Description()
			article = "an" if description[0] in "aeiou" else "a"
			ex = ValueError(f"'{value}' is not {article} {description}.")
			ex.add_note(f"Allowed values: {', '.join(cls)}.")
			raise ex from cause

	@classmethod
	def Description(cls) -> str:
		"""
		Return what a member of this enumeration is, for messages.

		The class name split into lower-case words: ``FindingStatus`` is described as ``finding status``.

		:returns: The description.
		"""
		return _WORD_BOUNDARY_PATTERN.sub(" ", cls.__name__).lower()


@export
class Status(Vocabulary):
	"""
	Base-class of the status enumerations of the item kinds.

	A status is either open or closed. Closed items are hidden by default, and ``renumber`` archives them.
	"""

	@property
	def IsClosed(self) -> bool:
		"""
		Property telling whether this status closes an item.

		:returns: ``True`` for ``resolved``, ``wont-fix``, ``invalid``, ``done``, ``cancelled``, ``answered`` and
		          ``obsolete``.
		"""
		return self.value in _CLOSED_STATUSES


@export
class FindingStatus(Status):
	"""Status of a finding."""

	Open =       "open"         #: Recorded, not yet looked at.
	Confirmed =  "confirmed"    #: Reproduced or verified.
	InProgress = "in-progress"  #: Somebody works on it.
	OnHold =     "on-hold"      #: Parked on purpose.
	Resolved =   "resolved"     #: Fixed (closed).
	WontFix =    "wont-fix"     #: Not going to be fixed (closed).
	Invalid =    "invalid"      #: Not a problem after all (closed).


@export
class TodoStatus(Status):
	"""Status of a todo."""

	Open =       "open"         #: Not started.
	InProgress = "in-progress"  #: Somebody works on it.
	Blocked =    "blocked"      #: Waits for something else.
	OnHold =     "on-hold"      #: Parked on purpose.
	Done =       "done"         #: Finished (closed).
	Cancelled =  "cancelled"    #: Not going to be done (closed).


@export
class QuestionStatus(Status):
	"""Status of a question."""

	Open =     "open"      #: Waits for an answer.
	OnHold =   "on-hold"   #: Not to be asked for now.
	Answered = "answered"  #: Answered (closed).
	Obsolete = "obsolete"  #: No longer needs an answer (closed).


@export
class RolloutStatus(Status):
	"""Status of a rollout: a change applied to several repositories."""

	NotStarted = "not-started"  #: No repository was worked on yet.
	Ongoing =    "ongoing"      #: Some repositories are worked on.
	Paused =     "paused"       #: Parked on purpose.
	Finished =   "finished"     #: Merged everywhere (closed).


@export
class RolloutState(Vocabulary):
	"""State of a rollout in one of its repositories."""

	Pending =            "pending"     #: Not worked on yet.
	OnHold =             "on-hold"     #: Parked on purpose, e.g. waiting for a release.
	PullRequestCreated = "pr-created"  #: A pull request waits for its merge.
	PullRequestMerged =  "pr-merged"   #: Merged; done in this repository.


_CLOSED_STATUSES = frozenset({
	FindingStatus.Resolved, FindingStatus.WontFix, FindingStatus.Invalid,
	TodoStatus.Done, TodoStatus.Cancelled,
	QuestionStatus.Answered, QuestionStatus.Obsolete,
	RolloutStatus.Finished,
})
"""Values of the statuses closing an item."""


@export
class Counter(Vocabulary):
	"""
	The number sequences of a repository, the keys below ``next-number``.

	Findings and todos share one sequence (``VM23``), questions (``VM-Q15``) and rollouts (``X-R3``) have their own.
	"""

	Finding =  "finding"   #: Sequence of findings and todos.
	Question = "question"  #: Sequence of questions.
	Rollout =  "rollout"   #: Sequence of rollouts.

	@property
	def Tag(self) -> str:
		"""
		Property returning the tag written between prefix and number.

		:returns: ``""`` for findings and todos, ``"-Q"`` for questions, ``"-R"`` for rollouts.
		"""
		return _COUNTER_TAGS[self]

	@classmethod
	def FromTag(cls, tag: Nullable[str]) -> "Counter":
		"""
		Return the sequence of a tag.

		:param tag: ``Q``, ``R`` or ``None``.
		:returns:   The sequence.
		"""
		return Counter.Question if tag == "Q" else Counter.Rollout if tag == "R" else Counter.Finding


_COUNTER_TAGS: dict[Counter, str] = {
	Counter.Finding:  "",
	Counter.Question: "-Q",
	Counter.Rollout:  "-R",
}
"""Tag written between prefix and number, per sequence."""


@export
class Kind(Vocabulary):
	"""Kind of an item."""

	Finding =  "finding"   #: Something observed: a bug, a risk, a smell.
	Todo =     "todo"      #: Work somebody committed to do.
	Question = "question"  #: A decision or information needed from a human.
	Rollout =  "rollout"   #: A change applied to several repositories.

	@property
	def Section(self) -> str:
		"""
		Property returning the name of the list holding items of this kind in a database file.

		:returns: ``findings``, ``todos``, ``questions`` or ``rollouts``.
		"""
		return f"{self.value}s"

	@property
	def StatusType(self) -> type[Status]:
		"""
		Property returning the status enumeration of this kind.

		:returns: :class:`FindingStatus`, :class:`TodoStatus`, :class:`QuestionStatus` or :class:`RolloutStatus`.
		"""
		return _STATUS_TYPES[self]

	@property
	def InitialStatus(self) -> Status:
		"""
		Property returning the status of a new item of this kind.

		:returns: ``open`` or, for a rollout, ``not-started``.
		"""
		return _INITIAL_STATUSES[self]

	@property
	def CloseStatus(self) -> Status:
		"""
		Property returning the status ``close`` sets when no status is given.

		:returns: ``resolved``, ``done``, ``obsolete`` or ``finished``.
		"""
		return _CLOSE_STATUSES[self]

	@property
	def Counter(self) -> Counter:
		"""
		Property returning the number sequence of this kind.

		:returns: :attr:`Counter.Question` for questions, :attr:`Counter.Rollout` for rollouts, else
		          :attr:`Counter.Finding`.
		"""
		return _KIND_COUNTERS[self]

	@classmethod
	def FromSection(cls, section: str) -> "Kind":
		"""
		Return the kind stored in a list of a database file.

		:param section: ``findings``, ``todos``, ``questions`` or ``rollouts``.
		:returns:       The kind.
		"""
		return cls(section[:-1])


_STATUS_TYPES: dict[Kind, type[Status]] = {
	Kind.Finding:  FindingStatus,
	Kind.Todo:     TodoStatus,
	Kind.Question: QuestionStatus,
	Kind.Rollout:  RolloutStatus,
}
"""Status enumeration per kind."""

_INITIAL_STATUSES: dict[Kind, Status] = {
	Kind.Finding:  FindingStatus.Open,
	Kind.Todo:     TodoStatus.Open,
	Kind.Question: QuestionStatus.Open,
	Kind.Rollout:  RolloutStatus.NotStarted,
}
"""Status of a new item."""

_CLOSE_STATUSES: dict[Kind, Status] = {
	Kind.Finding:  FindingStatus.Resolved,
	Kind.Todo:     TodoStatus.Done,
	Kind.Question: QuestionStatus.Obsolete,
	Kind.Rollout:  RolloutStatus.Finished,
}
"""Status set by ``close`` when no status is given."""

_KIND_COUNTERS: dict[Kind, Counter] = {
	Kind.Finding:  Counter.Finding,
	Kind.Todo:     Counter.Finding,
	Kind.Question: Counter.Question,
	Kind.Rollout:  Counter.Rollout,
}
"""Number sequence per kind."""


@export
class Priority(Vocabulary):
	"""Priority of an item."""

	Low =     "low"     #: Whenever there is time.
	Medium =  "medium"  #: The normal case.
	High =    "high"    #: Before the normal work.
	Urgent =  "urgent"  #: Before anything else.

	@property
	def Rank(self) -> int:
		"""
		Property returning the rank of this priority for sorting and comparing.

		:returns: 1 (low) to 4 (urgent).
		"""
		return _PRIORITY_RANKS[self]


_PRIORITY_RANKS: dict[Priority, int] = {priority: rank for rank, priority in enumerate(Priority, start=1)}
"""Rank per priority."""


@export
class Effort(Vocabulary):
	"""
	Estimated effort of a finding's fix, a todo or a rollout, as a T-shirt size.

	A size is a rough class, not a promise: it tells which items fit into the time at hand.
	"""

	ExtraSmall = "xs"  #: Up to an hour.
	Small =      "s"   #: Up to half a day.
	Medium =     "m"   #: Up to two days.
	Large =      "l"   #: Up to a week.
	ExtraLarge = "xl"  #: More than a week; consider splitting it.


@export
class PipelineResult(Vocabulary):
	"""Result of an investigated CI run."""

	Pending =   "pending"    #: Queued.
	Running =   "running"    #: Still running.
	Success =   "success"    #: Passed.
	Failure =   "failure"    #: Failed.
	Cancelled = "cancelled"  #: Cancelled.
	Skipped =   "skipped"    #: Skipped.
	TimedOut =  "timed-out"  #: Ran into a timeout.


@export
class NextAction(Vocabulary):
	"""What to do next about an investigated CI run."""

	Retry =          "retry"             #: Run it again; the failure looks transient.
	Fix =            "fix"               #: Change code or configuration.
	WaitForRelease = "wait-for-release"  #: A dependency has to release first.
	Nothing =        "none"              #: Nothing to do.


@export
class ItemId(metaclass=ExtendedType, slots=True):
	"""
	The ID of an item: repository prefix, number sequence and number.

	``VM23`` is a finding or todo of the repository with prefix ``VM``, ``VM-Q15`` a question, ``X-R3`` a rollout.
	"""

	_prefix:  str      #: Repository prefix, 1 to 6 upper-case letters.
	_counter: Counter  #: The number sequence.
	_number:  int      #: Number within the sequence.

	def __init__(self, prefix: str, counter: Counter, number: int) -> None:
		"""
		Initializes an ID from its parts.

		:param prefix:      Repository prefix.
		:param counter:     The number sequence.
		:param number:      Number within the sequence.
		:raises ValueError: If parameter 'prefix' is None.
		:raises TypeError:  If parameter 'prefix' is not of type :class:`str`.
		:raises ValueError: If parameter 'prefix' is not 1 to 6 upper-case letters.
		:raises ValueError: If parameter 'counter' is None.
		:raises TypeError:  If parameter 'counter' is not of type :class:`Counter`.
		:raises ValueError: If parameter 'number' is None.
		:raises TypeError:  If parameter 'number' is not of type :class:`int`.
		:raises ValueError: If parameter 'number' isn't positive.
		"""
		if prefix is None:
			raise ValueError("Parameter 'prefix' is None.")
		elif not isinstance(prefix, str):
			ex = TypeError("Parameter 'prefix' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(prefix)}'.")
			raise ex
		elif PREFIX_PATTERN.fullmatch(prefix) is None:
			ex = ValueError("Parameter 'prefix' is not 1 to 6 upper-case letters.")
			ex.add_note(f"Got value '{prefix}'.")
			raise ex

		if counter is None:
			raise ValueError("Parameter 'counter' is None.")
		elif not isinstance(counter, Counter):
			ex = TypeError("Parameter 'counter' is not of type 'Counter'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(counter)}'.")
			raise ex

		if number is None:
			raise ValueError("Parameter 'number' is None.")
		elif not isinstance(number, int):
			ex = TypeError("Parameter 'number' is not of type 'int'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(number)}'.")
			raise ex
		elif number <= 0:
			ex = ValueError("Parameter 'number' isn't positive.")
			ex.add_note(f"Got value '{number}'.")
			raise ex

		self._prefix =  prefix
		self._counter = counter
		self._number =  number

	@classmethod
	def Parse(cls, value: str) -> Self:
		"""
		Parse an ID.

		An ID is the prefix, the sequence's tag and the number: ``VM23`` (finding or todo), ``VM-Q15`` (question) or
		``X-R3`` (rollout).

		:param value:       The ID as written.
		:returns:           The parsed ID.
		:raises ValueError: If parameter 'value' is None.
		:raises TypeError:  If parameter 'value' is not of type :class:`str`.
		:raises ValueError: If the value is not an ID. |br|
		                    The note shows the two forms of an ID.
		"""
		if value is None:
			raise ValueError("Parameter 'value' is None.")
		elif not isinstance(value, str):
			ex = TypeError("Parameter 'value' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(value)}'.")
			raise ex
		elif (match := _ID_PATTERN.fullmatch(value)) is None:
			ex = ValueError(f"'{value}' is not an ID.")
			ex.add_note("An ID reads like VM23 (finding or todo), VM-Q15 (question) or X-R3 (rollout).")
			raise ex

		return cls(match["prefix"], Counter.FromTag(match["tag"]), int(match["number"]))

	@classmethod
	def IsValid(cls, value: str) -> bool:
		"""
		Check whether a string is an ID.

		:param value: The string to check.
		:returns:     ``True``, if the string is an ID.
		"""
		return isinstance(value, str) and _ID_PATTERN.fullmatch(value) is not None

	@readonly
	def Prefix(self) -> str:
		"""
		Read-only property to access the repository prefix (:attr:`_prefix`).

		:returns: The prefix.
		"""
		return self._prefix

	@readonly
	def Counter(self) -> Counter:
		"""
		Read-only property to access the number sequence (:attr:`_counter`).

		:returns: The number sequence.
		"""
		return self._counter

	@readonly
	def Number(self) -> int:
		"""
		Read-only property to access the number within the sequence (:attr:`_number`).

		:returns: The number.
		"""
		return self._number

	@readonly
	def SortKey(self) -> tuple[str, int, int]:
		"""
		Read-only property returning the sort key: by prefix, findings and todos before questions, then by number.

		:returns: The sort key.
		"""
		return self._prefix, list(Counter).index(self._counter), self._number

	def __eq__(self, other: Any) -> bool:
		"""
		Compare two IDs.

		:param other:      The second operand.
		:returns:          ``True``, if both IDs are equal.
		:raises TypeError: If the second operand is not of type :class:`ItemId`.
		"""
		if not isinstance(other, ItemId):
			ex = TypeError("Second operand is not supported by == operator.")
			ex.add_note(f"Got type '{getFullyQualifiedName(other)}'.")
			ex.add_note("Supported types for second operand: ItemId")
			raise ex

		return self.SortKey == other.SortKey

	def __hash__(self) -> int:
		"""
		Return a hash, so IDs can be used in sets and as dictionary keys.

		:returns: The hash of the ID's string.
		"""
		return hash(str(self))

	def __str__(self) -> str:
		"""
		Return the ID as written.

		:returns: E.g. ``VM23`` or ``VM-Q15``.
		"""
		return f"{self._prefix}{self._counter.Tag}{self._number}"

	def __repr__(self) -> str:
		"""
		Return a representation for debugging.

		:returns: E.g. ``ItemId('VM-Q15')``.
		"""
		return f"ItemId('{self}')"


@export
class Location(metaclass=ExtendedType, slots=True):
	"""
	A code location: a path relative to the repository root, optionally a line or line range, and optionally the commit
	the lines refer to.

	Written as ``path[:line[-line]][@commit]``, e.g. ``pyVHDLModel/__init__.py:1840-1875@3f2a9c1d0e4b``. Lines move
	when code is merged; the commit tells which version of the file the lines belong to.
	"""

	_path:      str                #: Path relative to the repository root.
	_firstLine: Nullable[int]      #: First line, or ``None`` for the whole file.
	_lastLine:  Nullable[int]      #: Last line of a range, or ``None`` for a single line.
	_commit:    Nullable[str]      #: Commit hash (7 to 40 hex digits), or ``None``.

	def __init__(
		self,
		path:      str,
		firstLine: Nullable[int] = None,
		lastLine:  Nullable[int] = None,
		commit:    Nullable[str] = None
	) -> None:
		"""
		Initializes a code location.

		:param path:        Path relative to the repository root.
		:param firstLine:   Optional, first line.
		:param lastLine:    Optional, last line of a range.
		:param commit:      Optional, commit hash the lines refer to.
		:raises ValueError: If parameter 'path' is None.
		:raises TypeError:  If parameter 'path' is not of type :class:`str`.
		:raises ValueError: If parameter 'path' is empty.
		:raises ValueError: If parameter 'lastLine' is given without 'firstLine', or is before it.
		"""
		if path is None:
			raise ValueError("Parameter 'path' is None.")
		elif not isinstance(path, str):
			ex = TypeError("Parameter 'path' is not of type 'str'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(path)}'.")
			raise ex
		elif path == "":
			raise ValueError("Parameter 'path' is empty.")

		if lastLine is not None and (firstLine is None or lastLine < firstLine):
			ex = ValueError("Parameter 'lastLine' is not after 'firstLine'.")
			ex.add_note(f"Got lines '{firstLine}' and '{lastLine}'.")
			raise ex

		self._path =      path
		self._firstLine = firstLine
		self._lastLine =  lastLine
		self._commit =    commit

	@classmethod
	def Parse(cls, value: str) -> Self:
		"""
		Parse a code location.

		:param value:       The location as written, e.g. ``src/uart.py:12-30@3f2a9c1``.
		:returns:           The location.
		:raises ValueError: If the value isn't a location. |br|
		                    The note shows the form of a location.
		"""
		if not isinstance(value, str) or (match := _LOCATION_PATTERN.fullmatch(value)) is None:
			ex = ValueError(f"'{value}' is not a code location.")
			ex.add_note("A location reads like path, path:12, path:12-30 or path:12-30@3f2a9c1 (commit).")
			raise ex
		elif match["last"] is not None and int(match["last"]) < int(match["first"]):
			ex = ValueError(f"'{value}' is not a code location.")
			ex.add_note("The last line of a range comes after the first one.")
			raise ex

		return cls(
			match["path"],
			None if match["first"] is None else int(match["first"]),
			None if match["last"] is None else int(match["last"]),
			match["commit"]
		)

	@readonly
	def Path(self) -> str:
		"""
		Read-only property to access the path (:attr:`_path`).

		:returns: The path relative to the repository root.
		"""
		return self._path

	@readonly
	def Commit(self) -> Nullable[str]:
		"""
		Read-only property to access the commit hash (:attr:`_commit`).

		:returns: The commit hash, or ``None``.
		"""
		return self._commit

	def WithCommit(self, commit: str) -> "Location":
		"""
		Return this location pinned to a commit.

		:param commit: The commit hash.
		:returns:      A new location.
		"""
		return Location(self._path, self._firstLine, self._lastLine, commit)

	def WithoutCommit(self) -> "Location":
		"""
		Return this location without a commit.

		:returns: A new location.
		"""
		return Location(self._path, self._firstLine, self._lastLine)

	def __str__(self) -> str:
		"""
		Return the location as written.

		:returns: ``path[:line[-line]][@commit]``.
		"""
		lines = "" if self._firstLine is None else f":{self._firstLine}" + ("" if self._lastLine is None else f"-{self._lastLine}")
		commit = "" if self._commit is None else f"@{self._commit}"

		return f"{self._path}{lines}{commit}"


@export
class Timestamp(metaclass=ExtendedType, slots=True):
	"""
	The timestamps written into the data files: UTC, to the second, like ``2026-11-30T14:03:00Z``.
	"""

	FORMAT: ClassVar[str] = "%Y-%m-%dT%H:%M:%SZ"  #: :meth:`~datetime.datetime.strftime` format of a timestamp.

	@classmethod
	def Now(cls) -> str:
		"""
		Return the current time as written into the files.

		:returns: The UTC timestamp.
		"""
		return datetime.now(timezone.utc).strftime(cls.FORMAT)
