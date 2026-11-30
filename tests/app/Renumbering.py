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
"""Application tests: ``renumber``."""
from tests.app import FindingsTestcase


class Renumbering(FindingsTestcase):
	"""Archiving closed items and renumbering open ones, across repositories."""

	def setUp(self) -> None:
		"""Create items in pyTooling and CrossRepo referring to each other, then close T1, T3 and T4."""
		super().setUp()
		self.InitRepositories()
		self.Ok("add-finding", "--repo=T", "--title=Bug")                            # T1 -> archived
		self.Ok("add-todo", "--repo=T", "--title=Fix the bug", "--related-id=T1")     # T2 -> T1
		for number in (3, 4, 5):
			self.Ok("add-todo", "--repo=T", f"--title=Todo {number}")                 # T3, T4 archived; T5 -> T2
		self.Ok(
			"add-todo", "--repo=T", "--title=After T4 and T5", "--description=Needs T4, then T5. Not XT4 or T45.",
			"--related-id=T4", "--related-id=T5"
		)                                                                             # T6 -> T3
		self.Ok("add-todo", "--repo=X", "--title=Roll out", "--description=Wait for T2.", "--related-id=T2")
		self.Ok("close", "T1", "T3", "T4")

	def test_DryRun(self) -> None:
		"""``--dry-run`` reports and changes nothing."""
		before = self.File("pyTooling.findings.yaml").read_text()
		output = self.Ok("renumber", "T", "--dry-run")
		self.assertIn("would archive 3 closed items: T1, T3, T4", output)
		self.assertIn("T6 -> T3", output)
		self.assertEqual(before, self.File("pyTooling.findings.yaml").read_text())
		self.assertFalse(self.File("pyTooling.archive.yaml").exists())

	def test_Renumber(self) -> None:
		"""Closed items are archived, open ones renumbered; IDs are rewritten in every repository."""
		self.Ok("renumber", "T")
		database = self.Data("pyTooling")
		self.assertEqual(["T1", "T2", "T3"], [item["id"] for item in database["todos"]])
		self.assertEqual([], list(database["findings"]))
		self.assertEqual({"finding": 4, "question": 1, "rollout": 1}, dict(database["next-number"]))

		after = database["todos"][2]
		self.assertRegex(after["title"], r"^After T4 \(archived \d{4}-\d{2}-\d{2}\) and T2$")
		self.assertIn("then T2. Not XT4 or T45.", after["description"])
		self.assertEqual(["T2"], list(after["related-ids"]))

		crossRepo = self.Data("CrossRepo")["todos"][0]
		self.assertEqual(["T1"], list(crossRepo["related-ids"]))
		self.assertEqual("Wait for T1.\n", crossRepo["description"])

		self.Ok("validate", "--all-repos")
		self.assertEqual("T4", self.Ok("add-todo", "--repo=T", "--title=New"))

	def test_OldIds(self) -> None:
		"""An old ID is explained from the archive."""
		self.Ok("renumber", "T")
		self.assertIn("T6 was renumbered to T3", self.Fails("show", "T6"))
		output = self.Ok("show", "T4")
		self.assertIn("# T4 was archived", output)
		self.assertIn("status: done", output)
		archive = self.Data("pyTooling", "archive")
		self.assertEqual("T3", archive["renumberings"][0]["mapping"]["T6"])
