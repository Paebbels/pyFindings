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
"""Unit tests of :mod:`pyFindings.Storage`."""
from unittest import TestCase

from ruamel.yaml.scalarstring import LiteralScalarString

from pyFindings.Storage import CanonicalItem, DumpYAMLString, LoadYAMLString, Markdown, ToPlain


class Canonical(TestCase):
	def test_KeyOrderAndEmptyValues(self) -> None:
		item = CanonicalItem({"title": "T", "labels": [], "id": "VM1", "status": "open", "custom": "kept", "description": ""})
		self.assertEqual(["id", "title", "status", "custom"], list(item))

	def test_MarkdownBlocks(self) -> None:
		item = CanonicalItem({"id": "VM1", "description": "a\nb", "pipelines": [{"comment": "c", "url": "u"}]})
		self.assertIsInstance(item["description"], LiteralScalarString)
		self.assertEqual("a\nb\n", item["description"])
		self.assertEqual(["url", "comment"], list(item["pipelines"][0]))
		self.assertIn("description: |", DumpYAMLString(item))

	def test_WithdrawnOnlyWhenTrue(self) -> None:
		item = CanonicalItem({"id": "VM-Q1", "proposals": {"A": {"withdrawn": False, "title": "x"}}})
		self.assertEqual({"title": "x"}, dict(item["proposals"]["A"]))


class Conversion(TestCase):
	def test_Markdown(self) -> None:
		self.assertIsNone(Markdown("  \n"))
		self.assertEqual("x\n", Markdown("x\n\n\n"))

	def test_RoundTripKeepsComments(self) -> None:
		text = "# comment\nkey: value  # trailing\nlist:\n  - a\n"
		self.assertEqual(text, DumpYAMLString(LoadYAMLString(text)))

	def test_ToPlainTimestamps(self) -> None:
		data = LoadYAMLString("a: 2026-11-30T14:03:00Z\nb: '2026-11-30T14:03:00Z'\n")
		self.assertEqual({"a": "2026-11-30T14:03:00Z", "b": "2026-11-30T14:03:00Z"}, ToPlain(data))
