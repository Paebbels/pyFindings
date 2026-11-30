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
"""Unit tests of :mod:`pyFindings.Model`."""
from pyTooling.Testing     import Testcase

from pyFindings.Formatting import ItemFormat, OutputFormat, QuestionListFormat
from pyFindings.Model      import Counter, FindingStatus, ItemId, Kind, Location, Priority, QuestionStatus, RolloutStatus, \
                                  TodoStatus


class Ids(Testcase):
	"""Parsing, formatting and sorting of :class:`~pyFindings.Model.ItemId`."""

	def test_Parse(self) -> None:
		"""Both forms of an ID are parsed and written back unchanged."""
		self.assertEqual(ItemId("VM", Counter.Finding, 23), ItemId.Parse("VM23"))
		self.assertEqual(ItemId("VM", Counter.Question, 15), ItemId.Parse("VM-Q15"))
		self.assertEqual("VM-Q15", str(ItemId.Parse("VM-Q15")))

	def test_Invalid(self) -> None:
		"""Lower-case, leading zeros, missing numbers and too long prefixes aren't IDs."""
		for value in ("vm23", "VM023", "VM", "VM-15", "ABCDEFG1", "VM-Q0", ""):
			with self.subTest(value=value):
				with self.assertRaises(ValueError) as context:
					ItemId.Parse(value)

				self.assertEqual(f"'{value}' is not an ID.", str(context.exception))

	def test_Constructor(self) -> None:
		"""The constructor checks its parameters."""
		with self.assertRaises(ValueError) as context:
			ItemId("VM", Counter.Finding, 0)

		self.assertEqual("Parameter 'number' isn't positive.", str(context.exception))

	def test_SortKey(self) -> None:
		"""Sorted by prefix, findings and todos before questions, then numerically."""
		ids = ["VM-Q1", "VM10", "T2", "VM2"]
		self.assertEqual(["T2", "VM2", "VM10", "VM-Q1"], sorted(ids, key=lambda value: ItemId.Parse(value).SortKey))

	def test_Compare(self) -> None:
		"""An ID compares only with an ID."""
		with self.assertRaises(TypeError):
			_ = ItemId.Parse("VM1") == "VM1"


class Vocabulary(Testcase):
	"""The enumerations of kinds, statuses and priorities."""

	def test_Sections(self) -> None:
		"""A kind names its list in a database file."""
		self.assertEqual("todos", Kind.Todo.Section)
		self.assertIs(Kind.Question, Kind.FromSection("questions"))

	def test_Priority(self) -> None:
		"""Priorities rank from low to urgent; a missing priority stays missing."""
		self.assertLess(Priority.Low.Rank, Priority.Urgent.Rank)
		self.assertIsNone(Priority.Parse(None))

	def test_InitialStatus(self) -> None:
		"""A new item is open; a new rollout hasn't started."""
		self.assertIs(TodoStatus.Open, Kind.Todo.InitialStatus)
		self.assertIs(RolloutStatus.NotStarted, Kind.Rollout.InitialStatus)

	def test_FormatDefault(self) -> None:
		"""A command's format enumeration answers a missing format with its default, and refuses formats it doesn't offer."""
		self.assertIs(ItemFormat.YAML, ItemFormat.Parse(None))
		self.assertIs(OutputFormat.Markdown, OutputFormat(QuestionListFormat.Parse(None)))
		with self.assertRaises(ValueError) as context:
			ItemFormat.Parse("table")

		self.assertEqual("'table' is not an item format.", str(context.exception))

	def test_ParseUnknown(self) -> None:
		"""An unknown value is an error naming the enumeration and listing the allowed values."""
		with self.assertRaises(ValueError) as context:
			Priority.Parse("on-hold")

		self.assertEqual("'on-hold' is not a priority.", str(context.exception))
		self.assertEqual(["Allowed values: low, medium, high, urgent."], context.exception.__notes__)

	def test_StatusDescription(self) -> None:
		"""A status enumeration is described by its kind."""
		with self.assertRaises(ValueError) as context:
			TodoStatus.Parse("resolved")

		self.assertEqual("'resolved' is not a todo status.", str(context.exception))

	def test_Closed(self) -> None:
		"""Closed statuses close an item, on-hold doesn't."""
		self.assertTrue(FindingStatus.WontFix.IsClosed)
		self.assertTrue(QuestionStatus.Answered.IsClosed)
		self.assertFalse(TodoStatus.OnHold.IsClosed)

	def test_CloseStatus(self) -> None:
		"""``close`` sets a kind-specific status."""
		self.assertIs(TodoStatus.Done, Kind.Todo.CloseStatus)
		self.assertIs(Counter.Question, Kind.Question.Counter)


class Locations(Testcase):
	"""Parsing and writing of :class:`~pyFindings.Model.Location`."""

	def test_RoundTrip(self) -> None:
		"""Every form of a location is written back unchanged."""
		for value in ("a.py", "src/a.py:12", "src/a.py:12-30", "src/a.py:12-30@3f2a9c1", "a.py@0123456789abcdef0123456789abcdef01234567"):
			with self.subTest(value=value):
				self.assertEqual(value, str(Location.Parse(value)))

	def test_Invalid(self) -> None:
		"""Line 0, a reversed range, a short or upper-case hash and an empty path aren't locations."""
		for value in ("a.py:0", "a.py:30-12", "a.py@123456", "a.py@ABCDEF0", ":12", ""):
			with self.subTest(value=value):
				with self.assertRaises(ValueError):
					Location.Parse(value)

	def test_Commit(self) -> None:
		"""A location is pinned to a commit and unpinned again."""
		location = Location.Parse("a.py:12").WithCommit("3f2a9c1")
		self.assertEqual("a.py:12@3f2a9c1", str(location))
		self.assertEqual("a.py:12", str(location.WithoutCommit()))
