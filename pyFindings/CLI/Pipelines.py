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
Commands of the ``findings`` program recording investigated CI runs.
"""
from argparse                                 import Namespace

from pyTooling.Attributes.ArgParse            import CommandHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Decorators                     import export
from pyTooling.MetaClasses                    import ExtendedType

from pyFindings                               import InvalidValueError
from pyFindings.CLI.Common                    import ApplicationProtocol, DirOption, OpenWorkspace, PipelineOptions, \
                                                     ReadText
from pyFindings.Model                         import ItemId, NextAction, PipelineResult


@export
class PipelineCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands recording investigated CI runs: ``add-pipeline``, ``update-pipeline`` and ``remove-pipeline``.
	"""

	@CommandHandler("add-pipeline", help="Record an investigated CI run for a finding or todo.")
	@PipelineOptions
	def HandleAddPipeline(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-pipeline``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		if (result := PipelineResult.Parse(args.result)) is None:
			ex = InvalidValueError("Pipeline without a result.")
			ex.add_note("Give --result=RESULT.")
			raise ex

		nextAction = NextAction.Parse(args.next_action)
		comment = ReadText(args, "comment")
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.AddPipeline(itemId, args.url, result, nextAction, comment))
		self.WriteResult(str(itemId))

	@CommandHandler("update-pipeline", help="Update a recorded CI run.")
	@PipelineOptions
	def HandleUpdatePipeline(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-pipeline``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		result = PipelineResult.Parse(args.result)
		nextAction = NextAction.Parse(args.next_action)
		comment = ReadText(args, "comment")
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.UpdatePipeline(itemId, args.url, result, nextAction, comment))
		self.WriteResult(str(itemId))

	@CommandHandler("remove-pipeline", help="Remove a recorded CI run.")
	@DirOption
	@StringArgument("id", "ID", help="The finding or todo.")
	@LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run.")
	def HandleRemovePipeline(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-pipeline``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.RemovePipeline(itemId, args.url))
		self.WriteResult(str(itemId))
