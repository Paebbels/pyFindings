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
"""Application tests: CI pipeline runs of findings and todos."""
from tests.app import FindingsTestcase

URL = "https://github.com/VHDL/pyVHDLModel/actions/runs/1"


class Pipelines(FindingsTestcase):
	"""``add-pipeline``, ``update-pipeline``, ``remove-pipeline`` and ``pipelines``."""

	def setUp(self) -> None:
		super().setUp()
		self.InitRepositories()
		self.Ok("add-todo", "--repo=VM", "--title=Fix CI")
		self.Ok("add-question", "--repo=VM", "--title=Why?")
		self.Ok("add-pipeline", "VM1", f"--url={URL}", "--result=failure", "--next-action=retry", "--comment=No runner.")

	def test_Added(self) -> None:
		pipeline = self.Data("pyVHDLModel")["todos"][0]["pipelines"][0]
		self.assertEqual(("failure", "retry", "No runner.\n"), (pipeline["result"], pipeline["next-action"], pipeline["comment"]))
		self.assertIn("checked-at", pipeline)

	def test_Refused(self) -> None:
		for arguments in (
			("VM1", f"--url={URL}", "--result=failure"),       # listed already
			("VM1", f"--url={URL}/2", "--result=broken"),      # unknown result
			("VM1", f"--url={URL}/2"),                         # result missing
			("VM-Q1", f"--url={URL}", "--result=failure"),     # a question
		):
			with self.subTest(arguments=arguments):
				self.Fails("add-pipeline", *arguments)

	def test_Filters(self) -> None:
		self.assertIn("retry", self.Ok("pipelines", "--all-repos", "--next-action=retry"))
		self.assertEqual("(no pipelines)", self.Ok("pipelines", "--all-repos", "--result=success"))
		self.assertEqual("VM1", self.Ok("list", "--repo=VM", "--pipeline-action=retry", "--format=ids"))

	def test_UpdateAndRemove(self) -> None:
		self.Ok("update-pipeline", "VM1", f"--url={URL}", "--result=success", "--next-action=none")
		self.assertEqual("success", self.Data("pyVHDLModel")["todos"][0]["pipelines"][0]["result"])
		self.Fails("update-pipeline", "VM1", f"--url={URL}/other", "--result=success")
		self.Ok("remove-pipeline", "VM1", f"--url={URL}")
		self.assertNotIn("pipelines", self.Data("pyVHDLModel")["todos"][0])
