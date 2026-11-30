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
"""
Commands of the ``findings`` program working on questions.
"""
from argparse                                 import Namespace

from pyTooling.Attributes.ArgParse            import CommandHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument, StringListArgument
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Decorators                     import export
from pyTooling.MetaClasses                    import ExtendedType

from pyFindings.CLI.Common                    import ApplicationProtocol, DirOption, OpenWorkspace, ReadText, \
                                                     TextOptions
from pyFindings.Model                         import ItemId


@export
class QuestionCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands working on questions: proposals, recommendations, answers and ``mark-asked``.
	"""

	@CommandHandler("add-proposal", help="Add a proposal to a question; prints its label.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title.")
	@TextOptions("description", "Consequences, effort, risks")
	def HandleAddProposal(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		description = ReadText(args, "description")
		workspace = OpenWorkspace(args)
		label = workspace.Change(lambda: workspace.AddProposal(questionId, args.title, description))
		self.WriteResult(f"{questionId} {label}")

	@CommandHandler("update-proposal", help="Change a proposal.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	def HandleUpdateProposal(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		description = ReadText(args, "description")
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.UpdateProposal(questionId, args.label, args.title, description))
		self.WriteResult(f"{questionId} {args.label}")

	@CommandHandler("withdraw-proposal", help="Withdraw a proposal; its label is not reused.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	def HandleWithdrawProposal(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``withdraw-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.WithdrawProposal(questionId, args.label))
		self.WriteNormal(f"Withdrew proposal {args.label} of {questionId}.")

	@CommandHandler("recommend", help="Recommend a proposal and say why.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The recommended proposal.")
	@TextOptions("reason", "Why this proposal")
	def HandleRecommend(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``recommend``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		reason = ReadText(args, "reason")
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Recommend(questionId, args.label, reason))
		self.WriteNormal(f"{questionId} recommends {args.label}.")

	@CommandHandler("answer", help="Record the answer to a question.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@LongValuedFlag("--choose", dest="choose", metaName="LABEL", optional=True, help="The chosen proposal.")
	@TextOptions("answer", "The answer")
	@LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="Who answered (default: human).")
	def HandleAnswer(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``answer``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		answer = ReadText(args, "answer")
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Answer(questionId, args.choose, answer, "human" if args.by is None else args.by))
		self.WriteNormal(f"{questionId} answered.")

	@CommandHandler("mark-asked", help="Record that questions were presented.")
	@DirOption
	@StringListArgument("ids", "QUESTION-ID", help="The questions.")
	def HandleMarkAsked(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``mark-asked``: set ``last-asked-at`` and increase ``ask-count``.

		:param args: Parsed arguments.
		"""
		questionIds = [ItemId.Parse(value) for value in args.ids]
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.MarkAsked(questionIds))
		self.WriteResult(" ".join(str(questionId) for questionId in questionIds))
