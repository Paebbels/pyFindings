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
Vocabulary of the database: kinds, statuses, priorities, pipeline values, IDs and the key order of items.
"""
from datetime   import datetime, timezone
from enum       import Enum
from re         import compile as re_compile
from typing     import Any, Mapping, NamedTuple

from pyTooling.Decorators import export

from pyFindings import FindingsError


@export
class Kind(Enum):
	"""Kind of an item. Findings and todos share one number sequence, questions have their own."""

	Finding =  "finding"
	Todo =     "todo"
	Question = "question"

	@property
	def Section(self) -> str:
		"""
		Name of the list holding items of this kind in a database file.

		:returns: ``findings``, ``todos`` or ``questions``.
		"""
		return f"{self.value}s"

	@classmethod
	def FromSection(cls, section: str) -> "Kind":
		"""
		Return the kind stored in a database list.

		:param section: ``findings``, ``todos`` or ``questions``.
		:returns:       The kind.
		"""
		return cls(section[:-1])


SECTIONS = tuple(kind.Section for kind in Kind)   #: The three item lists of a database, in file order.

STATUSES: dict[Kind, tuple[str, ...]] = {
	Kind.Finding:  ("open", "confirmed", "in-progress", "on-hold", "resolved", "wont-fix", "invalid"),
	Kind.Todo:     ("open", "in-progress", "blocked", "on-hold", "done", "cancelled"),
	Kind.Question: ("open", "on-hold", "answered", "obsolete"),
}   #: Allowed statuses per kind.

CLOSED_STATUSES = frozenset({"resolved", "wont-fix", "invalid", "done", "cancelled", "answered", "obsolete"})

CLOSE_STATUS: dict[Kind, str] = {
	Kind.Finding:  "resolved",
	Kind.Todo:     "done",
	Kind.Question: "obsolete",
}   #: Status set by ``close`` when no status is given.

PRIORITIES = ("low", "medium", "high", "urgent")
PIPELINE_RESULTS = ("pending", "running", "success", "failure", "cancelled", "skipped", "timed-out")
NEXT_ACTIONS = ("retry", "fix", "wait-for-release", "none")

PREFIX_PATTERN =          re_compile(r"[A-Z]{1,6}")
REPOSITORY_NAME_PATTERN = re_compile(r"[A-Za-z0-9._-]+")
_ITEM_ID_PATTERN =        re_compile(r"(?P<prefix>[A-Z]{1,6})(?P<number>[1-9][0-9]*)")
_QUESTION_ID_PATTERN =    re_compile(r"(?P<prefix>[A-Z]{1,6})-Q(?P<number>[1-9][0-9]*)")

ITEM_KEYS = (
	"id", "title", "status", "priority", "labels", "description",
	"proposals", "recommended", "recommendation", "chosen", "answer", "answered-at", "answered-by",
	"locations", "pipelines", "related-ids", "related-issues", "related-pullrequests",
	"created-at", "created-by", "last-updated-at", "last-asked-at", "ask-count",
)   #: Key order of an item in a database file.
PROPOSAL_KEYS = ("title", "description", "withdrawn")
PIPELINE_KEYS = ("url", "result", "next-action", "checked-at", "comment")
MARKDOWN_KEYS = frozenset({"description", "answer", "recommendation", "comment"})   #: Written as literal blocks.


@export
class ItemId(NamedTuple):
	"""
	A parsed item ID: ``VM23`` (finding or todo) or ``VM-Q15`` (question).
	"""

	Prefix:     str   #: Repository prefix, 1 to 6 upper-case letters.
	Number:     int   #: Number within the repository's sequence.
	IsQuestion: bool  #: ``True`` for a question ID.

	@classmethod
	def Parse(cls, value: str) -> "ItemId":
		"""
		Parse an ID.

		:param value:         The ID as written, e.g. ``VM23`` or ``VM-Q15``.
		:returns:             The parsed ID.
		:raises FindingsError: If the value is not an ID.
		"""
		if (match := _QUESTION_ID_PATTERN.fullmatch(value)) is not None:
			return cls(match["prefix"], int(match["number"]), True)
		if (match := _ITEM_ID_PATTERN.fullmatch(value)) is not None:
			return cls(match["prefix"], int(match["number"]), False)

		ex = FindingsError(f"Invalid ID '{value}'.")
		ex.add_note("Expected e.g. VM23 for a finding or todo, or VM-Q15 for a question.")
		raise ex

	@classmethod
	def IsValid(cls, value: str) -> bool:
		"""
		Check whether a string is an ID.

		:param value: The string to check.
		:returns:     ``True``, if the string is an ID.
		"""
		return _QUESTION_ID_PATTERN.fullmatch(value) is not None or _ITEM_ID_PATTERN.fullmatch(value) is not None

	@classmethod
	def Format(cls, prefix: str, number: int, isQuestion: bool) -> str:
		"""
		Format an ID from its parts.

		:param prefix:     Repository prefix.
		:param number:     Number within the sequence.
		:param isQuestion: ``True`` for a question ID.
		:returns:          The ID as written.
		"""
		return f"{prefix}-Q{number}" if isQuestion else f"{prefix}{number}"

	@property
	def CounterKey(self) -> str:
		"""
		Key of this ID's counter below ``next-number``.

		:returns: ``question`` for questions, ``finding`` for findings and todos.
		"""
		return "question" if self.IsQuestion else "finding"

	@property
	def SortKey(self) -> tuple[str, bool, int]:
		"""
		Sort key: by prefix, findings/todos before questions, then by number.

		:returns: The sort key.
		"""
		return self.Prefix, self.IsQuestion, self.Number

	def __str__(self) -> str:
		return self.Format(self.Prefix, self.Number, self.IsQuestion)


@export
def UtcNow() -> str:
	"""
	Return the current time as written into the files.

	:returns: UTC timestamp, e.g. ``2026-11-30T14:03:00Z``.
	"""
	return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@export
def IsClosed(item: Mapping[str, Any]) -> bool:
	"""
	Check whether an item is closed.

	:param item: The item.
	:returns:    ``True``, if its status is a closed status (e.g. ``resolved``, ``done``, ``answered``).
	"""
	return item.get("status") in CLOSED_STATUSES


@export
def PriorityRank(priority: str) -> int:
	"""
	Return the rank of a priority for sorting.

	:param priority: ``low``, ``medium``, ``high`` or ``urgent``.
	:returns:        1 to 4, or 0 for an unknown value.
	"""
	try:
		return PRIORITIES.index(priority) + 1
	except ValueError:
		return 0


@export
def CheckChoice(name: str, value: str, choices: tuple[str, ...]) -> str:
	"""
	Check a value against its allowed values.

	:param name:           Name of the value for the error message, e.g. ``priority``.
	:param value:          The value.
	:param choices:        The allowed values.
	:returns:              The value.
	:raises FindingsError: If the value is not allowed.
	"""
	if value not in choices:
		ex = FindingsError(f"Invalid {name} '{value}'.")
		ex.add_note(f"Expected one of: {', '.join(choices)}.")
		raise ex
	return value


@export
def CheckTitle(title: str) -> str:
	"""
	Check a title: one non-empty line of at most 200 characters.

	:param title:          The title.
	:returns:              The title.
	:raises FindingsError: If the title is empty, has more than one line or is too long.
	"""
	if title is None or title.strip() == "" or "\n" in title or len(title) > 200:
		raise FindingsError("A title must be one non-empty line of at most 200 characters.")
	return title
