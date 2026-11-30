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
"""Application tests: proposals, recommendation, presenting and answering questions."""
from tests.app import FindingsTestcase


class Questions(FindingsTestcase):
	"""The question workflow."""

	def setUp(self) -> None:
		super().setUp()
		self.InitRepositories()
		self.Ok("add-question", "--repo=VM", "--title=Merge or warn?", "--proposal=Merge", "--proposal=Warn")

	def test_Proposals(self) -> None:
		self.assertEqual("VM-Q1 C", self.Ok("add-proposal", "VM-Q1", "--title=Ask", "--description=Interactive."))
		self.Ok("update-proposal", "VM-Q1", "C", "--title=Ask the user")
		self.Ok("withdraw-proposal", "VM-Q1", "C")
		self.assertEqual("VM-Q1 D", self.Ok("add-proposal", "VM-Q1", "--title=Other"))
		proposals = self.Data("pyVHDLModel")["questions"][0]["proposals"]
		self.assertEqual(["A", "B", "C", "D"], list(proposals))
		self.assertTrue(proposals["C"]["withdrawn"])

	def test_Recommend(self) -> None:
		self.Ok("recommend", "VM-Q1", "B", "--reason-file=-", stdInput="Keeps the information.\n")
		self.Fails("recommend", "VM-Q1", "Z", "--reason=x")
		output = self.Ok("open-questions", "--repo=VM")
		self.assertIn("**B**: Warn *(recommended)*", output)
		self.assertIn("**Recommendation (B):** Keeps the information.", output)

	def test_WithdrawRemovesRecommendation(self) -> None:
		self.Ok("recommend", "VM-Q1", "B", "--reason=Why not.")
		self.Ok("withdraw-proposal", "VM-Q1", "B")
		self.assertNotIn("recommended", self.Data("pyVHDLModel")["questions"][0])

	def test_MarkAsked(self) -> None:
		self.Ok("mark-asked", "VM-Q1")
		question = self.Data("pyVHDLModel")["questions"][0]
		self.assertEqual(1, question["ask-count"])
		self.assertEqual(question["created-at"], question["last-updated-at"])   # content unchanged
		self.assertEqual("", self.Ok("open-questions", "--repo=VM", "--not-asked-since=1h", "--format=ids"))
		self.assertEqual("VM-Q1", self.Ok("open-questions", "--all-repos", "--format=ids"))

	def test_Answer(self) -> None:
		self.Ok("withdraw-proposal", "VM-Q1", "A")
		self.Fails("answer", "VM-Q1", "--choose=A")    # withdrawn
		self.Fails("answer", "VM-Q1")                  # nothing given
		self.Ok("answer", "VM-Q1", "--choose=B", "--answer=Warn, but only once.")
		question = self.Data("pyVHDLModel")["questions"][0]
		self.assertEqual(("answered", "B", "human"), (question["status"], question["chosen"], question["answered-by"]))
		self.assertEqual("", self.Ok("open-questions", "--repo=VM", "--format=ids"))

	def test_ProposalsOnlyForQuestions(self) -> None:
		self.Fails("add-todo", "--repo=VM", "--title=x", "--proposal=A", expected=2)   # no such option
		self.Ok("add-todo", "--repo=VM", "--title=x")
		self.Fails("add-proposal", "VM1", "--title=y")
