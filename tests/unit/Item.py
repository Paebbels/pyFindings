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
"""Unit tests of :mod:`pyFindings.Item` and :mod:`pyFindings.Database`."""
from pathlib                  import Path

from ruamel.yaml.scalarstring import LiteralScalarString

from pyTooling.Testing        import Testcase

from pyFindings               import FindingsException, ProposalError
from pyFindings.Database      import Database, YAMLFile
from pyFindings.Item          import Finding, Question, Todo, WorkItem
from pyFindings.Model         import ItemId, Kind, Priority, TodoStatus


class Items(Testcase):
	"""Items built by their constructors."""

	def test_KeyOrder(self) -> None:
		"""A key set later is inserted at its place in the key order, not appended."""
		todo = Todo(ItemId.Parse("VM1"), "Title", labels=["ci"])
		todo.Description = "Text."
		self.assertEqual(
			["id", "title", "status", "priority", "labels", "description", "created-at", "created-by", "last-updated-at"],
			list(todo.YAMLNode)
		)

	def test_Defaults(self) -> None:
		"""A new item is open, of medium priority, with empty lists left out."""
		todo = Todo(ItemId.Parse("VM1"), "Title")
		self.assertIs(TodoStatus.Open, todo.Status)
		self.assertIs(Priority.Medium, todo.Priority)
		self.assertNotIn("labels", todo.YAMLNode)

	def test_Markdown(self) -> None:
		"""Markdown is written as a ``|`` block ending with one newline; a blank text removes it."""
		todo = Todo(ItemId.Parse("VM1"), "Title", description="a\nb\n\n\n")
		self.assertIsInstance(todo.YAMLNode["description"], LiteralScalarString)
		self.assertEqual("a\nb\n", todo.Description)
		self.assertIn("description: |", YAMLFile.Dump(todo.YAMLNode))
		todo.Description = "  \n"
		self.assertIsNone(todo.Description)

	def test_Title(self) -> None:
		"""A title of several lines or more than 200 characters is refused, with a note on what was given."""
		todo = Todo(ItemId.Parse("VM1"), "Title")
		with self.assertRaises(ValueError) as context:
			todo.Title = "x" * 201

		self.assertNotIsInstance(context.exception, FindingsException, "The data model raises a plain ValueError.")
		self.assertEqual("Title is longer than 200 characters.", str(context.exception))
		self.assertIn("Got 201 characters.", context.exception.__notes__)

	def test_IdOfOtherKind(self) -> None:
		"""A question ID isn't accepted for a todo."""
		with self.assertRaises(ValueError) as context:
			Todo(ItemId.Parse("VM-Q1"), "Title")

		self.assertEqual("Parameter 'itemId' is not an ID of a todo.", str(context.exception))


class Questions(Testcase):
	"""Proposals, recommendation and answer of a question."""

	def test_Proposals(self) -> None:
		"""Labels are given in order; a withdrawn proposal keeps its label and loses the recommendation."""
		question = Question(ItemId.Parse("VM-Q1"), "Which?")
		self.assertEqual("A", question.AddProposal("First").Label)
		self.assertEqual("B", question.AddProposal("Second").Label)
		question.Recommend("B", "Better.")
		question.WithdrawProposal("B")
		self.assertIsNone(question.Recommended)
		self.assertEqual("C", question.AddProposal("Third").Label)

	def test_AnswerNeedsSomething(self) -> None:
		"""An answer without a choice and without a text is refused."""
		question = Question(ItemId.Parse("VM-Q1"), "Which?")
		with self.assertRaises(ValueError):
			question.SetAnswer(None, " ", "human")

	def test_UnknownProposal(self) -> None:
		"""An unknown proposal is an error listing the existing ones."""
		question = Question(ItemId.Parse("VM-Q1"), "Which?")
		question.AddProposal("First")
		with self.assertRaises(ProposalError) as context:
			question.Recommend("Z", "Why not.")

		self.assertEqual((ItemId.Parse("VM-Q1"), "Z"), (context.exception.Id, context.exception.Label))
		self.assertEqual(["Its proposals: A."], context.exception.__notes__)


class Files(Testcase):
	"""Databases built in code and loaded from text."""

	def test_NewDatabase(self) -> None:
		"""A new database names its schema in the first line and starts both counters at 1."""
		database = Database(Path("pyVHDLModel.findings.yaml"), "pyVHDLModel", "VM")
		text = database.Text()
		self.assertStartsWith(text, "# yaml-language-server: $schema=https://Paebbels.GitHub.io/pyFindings/Schemas/Findings-v0.1.schema.json\n")
		self.assertIn('format-version: "0.1"\n', text)
		self.assertEqual("VM1", str(database.AllocateId(Todo.KIND)))

	def test_ItemsOfType(self) -> None:
		"""Items are selected by class: a base class selects the kinds deriving from it."""
		database = Database(Path("pyVHDLModel.findings.yaml"), "pyVHDLModel", "VM")
		database.AddItem(Todo(database.AllocateId(Kind.Todo), "A todo"))
		database.AddItem(Question(database.AllocateId(Kind.Question), "A question?"))
		database.AddItem(Finding(database.AllocateId(Kind.Finding), "A finding"))

		self.assertEqual(["VM-Q1"], [str(item.Id) for item in database.ItemsOfType(Question)])
		self.assertEqual(["VM2", "VM1"], [str(item.Id) for item in database.ItemsOfType(WorkItem)])

	def test_RoundTripKeepsComments(self) -> None:
		"""Loading and writing a file keeps its comments, also after a change."""
		path = Path(__file__).parent / "_roundtrip.findings.yaml"
		database = Database(path, "roundtrip", "RT")
		database.AddItem(Todo(database.AllocateId(Todo.KIND), "Title"))
		path.write_text(database.Text().replace("title: Title\n", "title: Title  # keep me\n"))
		try:
			loaded = Database.Load(path)
			todo = next(iter(loaded.Items()))
			todo.Priority = Priority.High
			self.assertIn("title: Title  # keep me\n", loaded.Text())
			self.assertTrue(loaded.IsDirty)
		finally:
			path.unlink()
