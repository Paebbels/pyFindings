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
Commands of the ``findings`` program creating items.
"""
from argparse                                     import Namespace
from typing                                       import Optional as Nullable, Sequence

from pyTooling.Attributes.ArgParse                import CommandHandler
from pyTooling.Attributes.ArgParse.Argument       import StringArgument
from pyTooling.Attributes.ArgParse.ValuedFlag     import LongValuedFlag
from pyTooling.Attributes.ArgParse.ValuedFlagList import LongValuedFlagList
from pyTooling.Decorators                         import export
from pyTooling.MetaClasses                        import ExtendedType

from pyFindings.CLI.Common                        import ApplicationProtocol, DirOption, ItemOptions, OpenWorkspace, \
                                                         ReadText, SelectedRepository
from pyFindings.Model                             import Effort, ItemId, Kind, Priority


def _AddItem(app: ApplicationProtocol, args: Namespace, kind: Kind, proposals: Nullable[Sequence[str]] = None, targets: Nullable[Sequence[str]] = None) -> None:
	"""
	Create an item from the ``add-*`` options and write its ID.

	:param app:       The application.
	:param args:      Parsed arguments.
	:param kind:      Kind of the new item.
	:param proposals: Optional, proposal titles (questions only).
	:param targets:   Optional, repositories a rollout applies to (rollouts only).
	"""
	workspace = OpenWorkspace(args)
	description = ReadText(args, "description")
	status = kind.StatusType.Parse(args.status)
	priority = Priority.Parse(args.priority)
	relatedIds = [ItemId.Parse(relatedId) for relatedId in args.related_ids]

	item = workspace.Change(lambda: workspace.AddItem(
		workspace.ResolveRepository(SelectedRepository(args)), kind, args.title,
		status=status,
		priority=priority,
		labels=args.labels,
		description=description,
		locations=args.locations,
		relatedIds=relatedIds,
		issues=args.issues,
		pullRequests=args.pull_requests,
		proposals=proposals,
		author=args.by,
		effort=Effort.Parse(args.effort),
		targets=targets,
	))
	app.WriteResult(str(item.Id))

@export
class CreateCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands creating items: ``add-finding``, ``add-todo``, ``add-question``, ``add-rollout`` and ``promote``.
	"""

	@CommandHandler("add-finding", help="Record a finding: a bug, risk or smell you observed.")
	@ItemOptions
	def HandleAddFinding(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-finding``.

		:param args: Parsed arguments.
		"""
		_AddItem(self, args, Kind.Finding)

	@CommandHandler("add-todo", help="Record a todo: work somebody committed to do.")
	@ItemOptions
	def HandleAddTodo(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-todo``.

		:param args: Parsed arguments.
		"""
		_AddItem(self, args, Kind.Todo)

	@CommandHandler("add-question", help="Record a question for a human.")
	@ItemOptions
	@LongValuedFlagList("--proposal", dest="proposals", metaName="TITLE", optional=True, help="Proposal title (labels A, B, ...); repeat for more.")
	def HandleAddQuestion(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-question``, optionally with proposals.

		:param args: Parsed arguments.
		"""
		_AddItem(self, args, Kind.Question, args.proposals)

	@CommandHandler("add-rollout", help="Record a rollout: a change applied to several repositories.")
	@ItemOptions
	@LongValuedFlagList("--target", dest="targets", metaName="PREFIX", optional=True, help="Repository the rollout applies to; repeat for more.")
	def HandleAddRollout(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-rollout``, optionally with its repositories.

		:param args: Parsed arguments.
		"""
		_AddItem(self, args, Kind.Rollout, targets=args.targets)

	@CommandHandler("promote", help="Create a todo for a finding; both get linked.")
	@DirOption
	@StringArgument("id", "ID", help="The finding.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="Title of the todo (default: the finding's).")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="Priority of the todo (default: the finding's).")
	def HandlePromote(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``promote``: create a linked todo and write its ID.

		:param args: Parsed arguments.
		"""
		findingId = ItemId.Parse(args.id)
		priority = Priority.Parse(args.priority)
		workspace = OpenWorkspace(args)
		todo = workspace.Change(lambda: workspace.Promote(findingId, args.title, priority))
		self.WriteResult(str(todo.Id))
