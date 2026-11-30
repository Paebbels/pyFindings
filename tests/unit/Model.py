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
"""Unit tests of :mod:`pyFindings.Model`."""
from unittest import TestCase

from pyFindings       import FindingsError
from pyFindings.Model import ItemId, Kind, PriorityRank, IsClosed


class Ids(TestCase):
	def test_Parse(self) -> None:
		self.assertEqual(ItemId("VM", 23, False), ItemId.Parse("VM23"))
		self.assertEqual(ItemId("VM", 15, True), ItemId.Parse("VM-Q15"))
		self.assertEqual("VM-Q15", str(ItemId.Parse("VM-Q15")))

	def test_Invalid(self) -> None:
		for value in ("vm23", "VM023", "VM", "VM-15", "ABCDEFG1", "VM-Q0", ""):
			with self.subTest(value=value):
				with self.assertRaises(FindingsError):
					ItemId.Parse(value)

	def test_SortKey(self) -> None:
		ids = ["VM-Q1", "VM10", "T2", "VM2"]
		self.assertEqual(["T2", "VM2", "VM10", "VM-Q1"], sorted(ids, key=lambda i: ItemId.Parse(i).SortKey))


class Vocabulary(TestCase):
	def test_Sections(self) -> None:
		self.assertEqual("todos", Kind.Todo.Section)
		self.assertIs(Kind.Question, Kind.FromSection("questions"))

	def test_Priority(self) -> None:
		self.assertLess(PriorityRank("low"), PriorityRank("urgent"))
		self.assertEqual(0, PriorityRank("on-hold"))

	def test_Closed(self) -> None:
		self.assertTrue(IsClosed({"status": "wont-fix"}))
		self.assertFalse(IsClosed({"status": "on-hold"}))
