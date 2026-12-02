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
"""Application tests: rollouts - a change applied to several repositories, tracked per repository."""
from tests.app import FindingsTestcase


URL = "https://github.com/pyTooling/pyTooling/actions/runs/1"
"""A pipeline run of a rollout target."""


class Rollouts(FindingsTestcase):
	"""``add-rollout``, ``add-target``, ``remove-target``, ``update-target`` and ``rollouts``."""

	def setUp(self) -> None:
		"""Register the three test repositories and create a rollout for pyTooling and pyVHDLModel."""
		super().setUp()
		self.InitRepositories()
		self.assertEqual("X-R1", self.Ok("add-rollout", "--repo=X", "--title=Use Actions r10", "--target=T", "--target=VM", "--effort=m"))

	def Rollout(self) -> dict:
		"""
		Return the rollout as written to the file.

		:returns: The rollout's mapping.
		"""
		return self.Data("CrossRepo")["rollouts"][0]

	def test_Created(self) -> None:
		"""A new rollout hasn't started; its repositories are pending; it has its own counter."""
		rollout = self.Rollout()
		self.assertEqual(("not-started", "m"), (rollout["status"], rollout["effort"]))
		self.assertEqual({"T": "pending", "VM": "pending"}, {prefix: target["state"] for prefix, target in rollout["repositories"].items()})
		self.assertEqual(2, self.Data("CrossRepo")["next-number"]["rollout"])
		self.assertEqual("X1", self.Ok("add-todo", "--repo=X", "--title=Unrelated"))

	def test_Progress(self) -> None:
		"""A pull request starts the rollout; merging everywhere finishes it; a new repository reopens it."""
		self.assertEqual("X-R1 ongoing 0/2", self.Ok("update-target", "X-R1", "T", "--branch=claude/actions-r10", "--pr=#41"))
		target = self.Rollout()["repositories"]["T"]
		self.assertEqual(("pr-created", "claude/actions-r10", "#41"), (target["state"], target["branch"], target["pull-request"]))

		self.assertEqual("X-R1 ongoing 1/2", self.Ok("update-target", "X-R1", "T", "--state=pr-merged"))
		self.assertEqual("X-R1 finished 2/2", self.Ok("update-target", "X-R1", "VM", "--state=pr-merged"))
		self.assertEqual("(no rollouts)", self.Ok("rollouts", "--repo=X"))
		self.assertIn("finished  2/2", self.Ok("rollouts", "--repo=X", "--all"))

		self.Ok("add-target", "X-R1", "X")
		self.assertEqual("ongoing", self.Rollout()["status"])

	def test_ListByStatus(self) -> None:
		"""``list --status`` accepts the statuses of rollouts."""
		self.Ok("update-target", "X-R1", "T", "--pr=#41")
		self.assertEqual("X-R1", self.Ok("list", "--repo=X", "--status=ongoing", "--format=ids"))

	def test_Pipeline(self) -> None:
		"""A target records its CI runs; a new run needs a result."""
		self.Ok("update-target", "X-R1", "T", f"--pipeline={URL}", "--result=failure", "--next-action=retry")
		self.Ok("update-target", "X-R1", "T", f"--pipeline={URL}", "--result=success")
		pipeline = self.Rollout()["repositories"]["T"]["pipelines"][0]
		self.assertEqual(("success", "retry"), (pipeline["result"], pipeline["next-action"]))
		self.assertIn("has no result", self.Fails("update-target", "X-R1", "T", f"--pipeline={URL}/2"))
		self.assertIn("needs the pipeline's URL", self.Fails("update-target", "X-R1", "T", "--result=success"))

	def test_Refused(self) -> None:
		"""Unknown repositories, repositories added twice, and rollout commands on other kinds are refused."""
		self.assertIn("Repository prefix 'ZZ' isn't registered.", self.Fails("add-target", "X-R1", "ZZ"))
		self.assertIn("X-R1 applies to repository 'T' already.", self.Fails("add-target", "X-R1", "T"))
		self.assertIn("X-R1 doesn't apply to repository 'X'.", self.Fails("update-target", "X-R1", "X", "--state=on-hold"))
		self.Ok("add-todo", "--repo=X", "--title=A todo")
		self.assertIn("X1 is a todo, not a rollout.", self.Fails("update-target", "X1", "T", "--state=on-hold"))
		self.Fails("add-todo", "--repo=X", "--title=x", "--target=T", expected=2)

	def test_RemoveTarget(self) -> None:
		"""A repository is removed from a rollout."""
		self.Ok("remove-target", "X-R1", "VM")
		self.assertEqual(["T"], list(self.Rollout()["repositories"]))

	def test_Markdown(self) -> None:
		"""``show --format=md`` presents the repositories as a table."""
		self.Ok("update-target", "X-R1", "T", "--pr=#41")
		output = self.Ok("show", "X-R1", "--format=md")
		self.assertIn("*ongoing, priority medium, effort m, 0/2 merged*", output)
		self.assertIn("| T | pr-created |  | #41 |  |", output)

	def test_Archived(self) -> None:
		"""``renumber`` moves a finished rollout to the archive."""
		self.Ok("update-target", "X-R1", "T", "--state=pr-merged")
		self.Ok("update-target", "X-R1", "VM", "--state=pr-merged")
		self.Ok("renumber", "X")
		self.assertEqual("X-R1", self.Data("CrossRepo", "archive")["renumberings"][0]["archived"]["rollouts"][0]["id"])
		self.assertNotIn("X-R1", self.Ok("list", "--repo=X", "--all", "--format=ids"))
		self.Ok("validate", "--all-repos")
