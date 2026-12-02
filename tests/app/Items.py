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
"""Application tests: creating, changing and reading findings and todos."""
from tests.app import FindingsTestcase


class Create(FindingsTestcase):
	"""The ``add-*`` commands and ``promote``."""

	def setUp(self) -> None:
		"""Register the three test repositories."""
		super().setUp()
		self.InitRepositories()

	def test_SharedCounter(self) -> None:
		"""Findings and todos share one counter, questions have their own."""
		self.assertEqual("VM1", self.Ok("add-finding", "--repo=VM", "--title=A finding"))
		self.assertEqual("VM2", self.Ok("add-todo", "--repo=VM", "--title=A todo"))
		self.assertEqual("VM-Q1", self.Ok("add-question", "--repo=VM", "--title=A question?"))
		self.assertEqual({"finding": 3, "question": 2, "rollout": 1}, dict(self.Data("pyVHDLModel")["next-number"]))

	def test_Fields(self) -> None:
		"""Every option ends up in the file; a description from stdin is written as a ``|`` block."""
		self.Ok(
			"add-finding", "--repo=T", "--title=Bug", "--priority=high", "--label=bug-fix", "--label=ci", "--location=a.py:12",
			"--issue=#17", "--pr=#18", "--description-file=-", stdInput="line 1\n\n- item\n"
		)
		item = self.Data("pyTooling")["findings"][0]
		self.assertEqual(["bug-fix", "ci"], list(item["labels"]))
		self.assertEqual(["a.py:12"], list(item["locations"]))
		self.assertEqual("line 1\n\n- item\n", item["description"])
		self.assertEqual("test", item["created-by"])
		self.assertIn("description: |", self.File("pyTooling.findings.yaml").read_text())

	def test_KeyOrder(self) -> None:
		"""A new item's keys are written in the documented order."""
		self.Ok("add-todo", "--repo=T", "--title=Order", "--label=ci", "--description=Text.")
		self.assertEqual(
			["id", "title", "status", "priority", "labels", "description", "created-at", "created-by", "last-updated-at"],
			list(self.Data("pyTooling")["todos"][0])
		)

	def test_CrossRepositoryRelation(self) -> None:
		"""A relation to another repository's item is added both ways."""
		self.Ok("add-todo", "--repo=T", "--title=Release")
		self.Ok("add-todo", "--repo=X", "--title=Apply the release everywhere", "--related-id=T1")
		self.assertEqual(["X1"], list(self.Data("pyTooling")["todos"][0]["related-ids"]))

	def test_Refused(self) -> None:
		"""Invalid values: an error, and nothing is written."""
		for arguments, message in (
			(("--related-id=VM99", ), "No item VM99 in 'pyVHDLModel.findings.yaml'."),
			(("--related-id=ZZ1", ),  "prefix 'ZZ' isn't registered"),
			(("--priority=on-hold", ), "'on-hold' is not a priority."),
			(("--status=resolved", ), "'resolved' is not a todo status."),
		):
			with self.subTest(arguments=arguments):
				self.assertIn(message, self.Fails("add-todo", "--repo=VM", "--title=x", *arguments))
				self.assertEqual(1, self.Data("pyVHDLModel")["next-number"]["finding"])

	def test_MultiLineTitle(self) -> None:
		"""A title of several lines is refused; the note says what was given."""
		stderr = self.Fails("add-todo", "--repo=VM", "--title=a\nb")
		self.assertIn("Title has more than one line.", stderr)
		self.assertIn("Got 2 lines", stderr)

	def test_Effort(self) -> None:
		"""Findings and todos take an effort estimate, questions don't; ``promote`` copies it."""
		self.Ok("add-finding", "--repo=VM", "--title=Bug", "--effort=s")
		self.assertEqual("s", self.Data("pyVHDLModel")["findings"][0]["effort"])
		self.Ok("promote", "VM1")
		self.assertEqual("s", self.Data("pyVHDLModel")["todos"][0]["effort"])
		self.Ok("update", "VM2", "--effort=xl")
		self.assertEqual("xl", self.Data("pyVHDLModel")["todos"][0]["effort"])
		self.assertIn("A question has no effort estimate.", self.Fails("add-question", "--repo=VM", "--title=Why?", "--effort=m"))
		self.assertIn("'huge' is not an effort.", self.Fails("update", "VM2", "--effort=huge"))

	def test_LocationCommit(self) -> None:
		"""A location without a commit is pinned to the working copy's checked-out commit; an explicit one is kept."""
		gitDirectory = self._workspace / "pyFindings" / ".git"
		(gitDirectory / "refs" / "heads").mkdir(parents=True)
		(gitDirectory / "HEAD").write_text("ref: refs/heads/main\n")
		(gitDirectory / "refs" / "heads" / "main").write_text("3f2a9c1d0e4b5a6978877665544332211aabbccd\n")
		self.Ok("init", "--repo=pyFindings", "--prefix=F")

		self.Ok("add-finding", "--repo=F", "--title=Bug", "--location=a.py:12-30", "--location=b.py@1234567")
		self.assertEqual(["a.py:12-30@3f2a9c1d0e4b", "b.py@1234567"], list(self.Data("pyFindings")["findings"][0]["locations"]))
		self.Ok("update", "F1", "--remove-location=a.py:12-30")
		self.assertEqual(["b.py@1234567"], list(self.Data("pyFindings")["findings"][0]["locations"]))

	def test_LocationRefused(self) -> None:
		"""A malformed location is refused, showing the form of a location."""
		stderr = self.Fails("add-finding", "--repo=VM", "--title=Bug", "--location=a.py:0")
		self.assertIn("'a.py:0' is not a code location.", stderr)
		self.assertIn("path:12-30@3f2a9c1 (commit)", stderr)

	def test_UsageError(self) -> None:
		"""A missing required option or value of a command is a usage error with exit code 2, written as an error."""
		stderr = self.Fails("add-todo", "--repo=VM", expected=2)
		self.assertIn("the following arguments are required: --title", stderr)
		self.assertIn("See: findings help", stderr)
		self.assertNotIn("usage:", stderr)

		stderr = self.Fails("add-todo", "--repo=VM", "--title", expected=2)
		self.assertIn("argument --title: expected one argument", stderr)
		self.assertNotIn("usage:", stderr)

	def test_Promote(self) -> None:
		"""``promote`` creates a linked todo with the finding's priority and labels; a todo can't be promoted."""
		self.Ok("add-finding", "--repo=VM", "--title=Bug", "--label=bug-fix", "--priority=high")
		self.assertEqual("VM2", self.Ok("promote", "VM1"))
		todo = self.Data("pyVHDLModel")["todos"][0]
		self.assertEqual(("high", ["bug-fix"], ["VM1"]), (todo["priority"], list(todo["labels"]), list(todo["related-ids"])))
		self.assertIn("VM2 is a todo, not a finding.", self.Fails("promote", "VM2"))


class Change(FindingsTestcase):
	"""``update``, ``set-status``, ``close``, ``link``, ``unlink`` and ``delete``."""

	def setUp(self) -> None:
		"""Register the test repositories and create a finding, a todo and a question."""
		super().setUp()
		self.InitRepositories()
		self.Ok("add-finding", "--repo=VM", "--title=Bug", "--label=bug-fix")
		self.Ok("add-todo", "--repo=VM", "--title=Fix CI")
		self.Ok("add-question", "--repo=VM", "--title=Merge or warn?")

	def test_Update(self) -> None:
		"""``update`` changes the status and the labels."""
		self.Ok("update", "VM1", "--status=in-progress", "--add-label=performance", "--remove-label=bug-fix")
		item = self.Data("pyVHDLModel")["findings"][0]
		self.assertEqual(("in-progress", ["performance"]), (item["status"], list(item["labels"])))

	def test_UpdateKeepsComments(self) -> None:
		"""A comment written by hand into the file survives a change."""
		path = self.File("pyVHDLModel.findings.yaml")
		path.write_text(path.read_text().replace("title: Bug\n", "title: Bug  # found in the UART tests\n"))
		self.Ok("update", "VM1", "--priority=high")
		self.assertIn("title: Bug  # found in the UART tests\n", path.read_text())

	def test_StatusOfOtherKind(self) -> None:
		"""A todo's status isn't a finding's status."""
		self.assertIn("'done' is not a finding status.", self.Fails("update", "VM1", "--status=done"))

	def test_OnHold(self) -> None:
		"""Every kind can be put on hold."""
		for itemId in ("VM1", "VM2", "VM-Q1"):
			with self.subTest(itemId=itemId):
				self.Ok("set-status", itemId, "on-hold")

	def test_CloseHidesItems(self) -> None:
		"""Closed items are hidden unless ``--all`` is given."""
		self.assertEqual("VM1 resolved\nVM-Q1 obsolete", self.Ok("close", "VM1", "VM-Q1"))
		self.assertEqual("VM2", self.Ok("list", "--repo=VM", "--format=ids"))
		self.assertEqual("VM1\nVM2\nVM-Q1", self.Ok("list", "--repo=VM", "--all", "--sort=id", "--format=ids"))

	def test_CloseWithOpenStatus(self) -> None:
		"""``close --status`` accepts only a closed status."""
		self.assertIn("'in-progress' doesn't close an item.", self.Fails("close", "VM1", "--status=in-progress"))

	def test_LinkUnlink(self) -> None:
		"""``link`` and ``unlink`` work both ways."""
		self.Ok("link", "VM1", "VM-Q1")
		self.assertEqual(["VM1"], list(self.Data("pyVHDLModel")["questions"][0]["related-ids"]))
		self.Ok("unlink", "VM1", "VM-Q1")
		self.assertNotIn("related-ids", self.Data("pyVHDLModel")["questions"][0])

	def test_DeleteKeepsNumber(self) -> None:
		"""``delete`` removes the item and references to it; its number isn't given out again."""
		self.Ok("link", "VM1", "VM2")
		self.Ok("delete", "VM2")
		self.assertNotIn("related-ids", self.Data("pyVHDLModel")["findings"][0])
		self.assertEqual("VM3", self.Ok("add-todo", "--repo=VM", "--title=Next"))


class Read(FindingsTestcase):
	"""``list``, ``show`` and ``stats`` with their formats and filters."""

	def setUp(self) -> None:
		"""Register the three test repositories."""
		super().setUp()
		self.InitRepositories()

	def test_Formats(self) -> None:
		"""Every output format of ``list``, ``show`` and ``stats``."""
		self.Ok("add-todo", "--repo=T", "--title=Release", "--description=Needs *care*.")
		self.assertIn("title: Release", self.Ok("show", "T1"))
		self.assertIn('"id": "T1"', self.Ok("list", "--repo=T", "--format=json"))
		self.assertIn("- id: T1", self.Ok("list", "--repo=T", "--format=yaml"))
		self.assertStartsWith(self.Ok("show", "T1", "--format=md"), "### T1: Release")
		self.assertIn("todos:", self.Ok("stats", "--all-repos"))
		self.assertIn('"open": 1', self.Ok("stats", "--repo=T", "--format=json"))

	def test_FormatNotOffered(self) -> None:
		"""A format a command doesn't offer is refused, listing the offered ones."""
		self.Ok("add-todo", "--repo=T", "--title=Release")
		self.assertIn("Allowed values: yaml, json, md.", self.Fails("show", "T1", "--format=table"))

	def test_Filters(self) -> None:
		"""Priority, text and label filters, across repositories."""
		self.Ok("add-todo", "--repo=T", "--title=Low", "--priority=low")
		self.Ok("add-todo", "--repo=VM", "--title=Urgent thing", "--priority=urgent", "--label=ci")
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--min-priority=high", "--format=ids"))
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--text=URGENT", "--format=ids"))
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--label=ci", "--format=ids"))

	def test_UnknownItem(self) -> None:
		"""An unknown ID, an unknown prefix and a malformed ID are errors."""
		for itemId, message in (
			("VM9",      "No item VM9 in 'pyVHDLModel.findings.yaml'."),
			("ZZ1",      "Repository prefix 'ZZ' isn't registered."),
			("nonsense", "'nonsense' is not an ID."),
		):
			with self.subTest(itemId=itemId):
				self.assertIn(message, self.Fails("show", itemId))
