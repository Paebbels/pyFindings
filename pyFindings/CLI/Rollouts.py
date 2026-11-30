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
Commands of the ``findings`` program tracking rollouts.
"""
from argparse                                 import Namespace

from pyTooling.Attributes.ArgParse            import CommandHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument, StringListArgument
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Decorators                     import export
from pyTooling.MetaClasses                    import ExtendedType

from pyFindings.CLI.Common                    import ApplicationProtocol, DirOption, OpenWorkspace, ReadText, \
                                                     TextOptions
from pyFindings.Model                         import ItemId, NextAction, PipelineResult, RolloutState


@export
class RolloutCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands tracking a rollout per repository: ``add-target``, ``remove-target`` and ``update-target``.
	"""

	@CommandHandler("add-target", help="Add repositories to a rollout.")
	@DirOption
	@StringArgument("id", "ROLLOUT-ID", help="The rollout.")
	@StringListArgument("prefixes", "PREFIX", help="Prefixes of the repositories.")
	def HandleAddTarget(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-target``.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.AddTargets(rolloutId, args.prefixes))
		self.WriteResult(f"{rolloutId} {' '.join(args.prefixes)}")

	@CommandHandler("remove-target", help="Remove a repository from a rollout.")
	@DirOption
	@StringArgument("id", "ROLLOUT-ID", help="The rollout.")
	@StringArgument("prefix", "PREFIX", help="Prefix of the repository.")
	def HandleRemoveTarget(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-target``.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.RemoveTarget(rolloutId, args.prefix))
		self.WriteResult(f"{rolloutId} {args.prefix}")

	@CommandHandler("update-target", help="Record a rollout's progress in one repository.")
	@DirOption
	@StringArgument("id", "ROLLOUT-ID", help="The rollout.")
	@StringArgument("prefix", "PREFIX", help="Prefix of the repository.")
	@LongValuedFlag("--state", dest="state", metaName="|".join(RolloutState), optional=True, help="New state; --pr implies pr-created.")
	@LongValuedFlag("--branch", dest="branch", metaName="BRANCH", optional=True, help="Branch the change is made on.")
	@LongValuedFlag("--pr", dest="pull_request", metaName="REF", optional=True, help="Pull request ('#12', 'owner/repo#12' or URL).")
	@LongValuedFlag("--pipeline", dest="pipeline", metaName="URL", optional=True, help="CI run to add or update.")
	@LongValuedFlag("--result", dest="result", metaName="RESULT", optional=True, help=f"Result of the CI run: {', '.join(PipelineResult)}.")
	@LongValuedFlag("--next-action", dest="next_action", metaName="ACTION", optional=True, help=f"Next action for the CI run: {', '.join(NextAction)}.")
	@TextOptions("comment", "Comment for this repository")
	def HandleUpdateTarget(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-target``; writes the rollout's status and progress.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		state = RolloutState.Parse(args.state)
		result = PipelineResult.Parse(args.result)
		nextAction = NextAction.Parse(args.next_action)
		comment = ReadText(args, "comment")
		workspace = OpenWorkspace(args)
		rollout = workspace.Change(lambda: workspace.UpdateTarget(
			rolloutId, args.prefix, state, args.branch, args.pull_request, comment, args.pipeline, result, nextAction
		))
		merged, total = rollout.Progress
		self.WriteResult(f"{rolloutId} {rollout.Status} {merged}/{total}")
