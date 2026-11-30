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
"""Application tests: creating, changing and reading findings and todos."""
from tests.app import FindingsTestcase


class Create(FindingsTestcase):
	"""The ``add-*`` commands and ``promote``."""

	def setUp(self) -> None:
		super().setUp()
		self.InitRepositories()

	def test_SharedCounter(self) -> None:
		self.assertEqual("VM1", self.Ok("add-finding", "--repo=VM", "--title=A finding"))
		self.assertEqual("VM2", self.Ok("add-todo", "--repo=VM", "--title=A todo"))
		self.assertEqual("VM-Q1", self.Ok("add-question", "--repo=VM", "--title=A question?"))
		self.assertEqual({"finding": 3, "question": 2}, dict(self.Data("pyVHDLModel")["next-number"]))

	def test_Fields(self) -> None:
		self.Ok(
			"add-finding", "--repo=T", "--title=Bug", "--priority=high", "--label=bug", "--label=ci", "--location=a.py:12",
			"--issue=#17", "--pr=#18", "--description-file=-", stdInput="line 1\n\n- item\n"
		)
		item = self.Data("pyTooling")["findings"][0]
		self.assertEqual(["bug", "ci"], list(item["labels"]))
		self.assertEqual(["a.py:12"], list(item["locations"]))
		self.assertEqual("line 1\n\n- item\n", item["description"])
		self.assertEqual("test", item["created-by"])
		self.assertIn("description: |", self.File("pyTooling.findings.yaml").read_text())

	def test_CrossRepositoryRelation(self) -> None:
		self.Ok("add-todo", "--repo=T", "--title=Release")
		self.Ok("add-todo", "--repo=X", "--title=Apply the release everywhere", "--related-id=T1")
		self.assertEqual(["X1"], list(self.Data("pyTooling")["todos"][0]["related-ids"]))

	def test_Refused(self) -> None:
		"""Invalid values: an error, and nothing is written."""
		for arguments in (
			("--related-id=VM99",),     # missing item
			("--related-id=ZZ1",),      # unknown prefix
			("--priority=on-hold",),    # a status, no longer a priority
			("--status=resolved",),     # a finding's status
		):
			with self.subTest(arguments=arguments):
				self.Fails("add-todo", "--repo=VM", "--title=x", *arguments)
				self.assertEqual(1, self.Data("pyVHDLModel")["next-number"]["finding"])

	def test_MultiLineTitle(self) -> None:
		self.Fails("add-todo", "--repo=VM", "--title=a\nb")

	def test_UsageError(self) -> None:
		"""A missing required option is a usage error with exit code 2."""
		self.Fails("add-todo", "--repo=VM", expected=2)

	def test_Promote(self) -> None:
		self.Ok("add-finding", "--repo=VM", "--title=Bug", "--label=bug", "--priority=high")
		self.assertEqual("VM2", self.Ok("promote", "VM1"))
		todo = self.Data("pyVHDLModel")["todos"][0]
		self.assertEqual(("high", ["bug"], ["VM1"]), (todo["priority"], list(todo["labels"]), list(todo["related-ids"])))
		self.Fails("promote", "VM2")


class Change(FindingsTestcase):
	"""``update``, ``set-status``, ``close``, ``link``, ``unlink`` and ``delete``."""

	def setUp(self) -> None:
		super().setUp()
		self.InitRepositories()
		self.Ok("add-finding", "--repo=VM", "--title=Bug", "--label=bug")
		self.Ok("add-todo", "--repo=VM", "--title=Fix CI")
		self.Ok("add-question", "--repo=VM", "--title=Merge or warn?")

	def test_Update(self) -> None:
		self.Ok("update", "VM1", "--status=in-progress", "--add-label=analysis", "--remove-label=bug")
		item = self.Data("pyVHDLModel")["findings"][0]
		self.assertEqual(("in-progress", ["analysis"]), (item["status"], list(item["labels"])))

	def test_StatusOfOtherKind(self) -> None:
		self.Fails("update", "VM1", "--status=done")

	def test_OnHoldIsAStatus(self) -> None:
		for itemId in ("VM1", "VM2", "VM-Q1"):
			with self.subTest(itemId=itemId):
				self.Ok("set-status", itemId, "on-hold")

	def test_CloseHidesItems(self) -> None:
		self.assertEqual("VM1 resolved\nVM-Q1 obsolete", self.Ok("close", "VM1", "VM-Q1"))
		self.assertEqual("VM2", self.Ok("list", "--repo=VM", "--format=ids"))
		self.assertEqual("VM1\nVM2\nVM-Q1", self.Ok("list", "--repo=VM", "--all", "--sort=id", "--format=ids"))

	def test_LinkUnlink(self) -> None:
		self.Ok("link", "VM1", "VM-Q1")
		self.assertEqual(["VM1"], list(self.Data("pyVHDLModel")["questions"][0]["related-ids"]))
		self.Ok("unlink", "VM1", "VM-Q1")
		self.assertNotIn("related-ids", self.Data("pyVHDLModel")["questions"][0])

	def test_DeleteKeepsNumber(self) -> None:
		self.Ok("link", "VM1", "VM2")
		self.Ok("delete", "VM2")
		self.assertNotIn("related-ids", self.Data("pyVHDLModel")["findings"][0])
		self.assertEqual("VM3", self.Ok("add-todo", "--repo=VM", "--title=Next"))


class Read(FindingsTestcase):
	"""``list``, ``show`` and ``stats`` with their formats and filters."""

	def setUp(self) -> None:
		super().setUp()
		self.InitRepositories()

	def test_Formats(self) -> None:
		self.Ok("add-todo", "--repo=T", "--title=Release", "--description=Needs *care*.")
		self.assertIn("title: Release", self.Ok("show", "T1"))
		self.assertIn('"id": "T1"', self.Ok("list", "--repo=T", "--format=json"))
		self.assertIn("- id: T1", self.Ok("list", "--repo=T", "--format=yaml"))
		self.assertStartsWith(self.Ok("show", "T1", "--format=md"), "### T1: Release")
		self.assertIn("todos:", self.Ok("stats", "--all-repos"))

	def test_Filters(self) -> None:
		self.Ok("add-todo", "--repo=T", "--title=Low", "--priority=low")
		self.Ok("add-todo", "--repo=VM", "--title=Urgent thing", "--priority=urgent", "--label=ci")
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--min-priority=high", "--format=ids"))
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--text=URGENT", "--format=ids"))
		self.assertEqual("VM1", self.Ok("list", "--all-repos", "--label=ci", "--format=ids"))

	def test_UnknownItem(self) -> None:
		for itemId in ("VM9", "ZZ1", "nonsense"):
			with self.subTest(itemId=itemId):
				self.Fails("show", itemId)
