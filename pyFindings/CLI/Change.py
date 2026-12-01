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
Commands of the ``findings`` program changing items.
"""
from argparse                                     import Namespace

from pyTooling.Attributes.ArgParse                import CommandHandler
from pyTooling.Attributes.ArgParse.Argument       import StringArgument, StringListArgument
from pyTooling.Attributes.ArgParse.Flag           import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag     import LongValuedFlag
from pyTooling.Attributes.ArgParse.ValuedFlagList import LongValuedFlagList
from pyTooling.Decorators                         import export
from pyTooling.MetaClasses                        import ExtendedType

from pyFindings                                   import InvalidValueError
from pyFindings.CLI.Common                        import ApplicationProtocol, DirOption, OpenWorkspace, ReadText, \
                                                         TextOptions
from pyFindings.Model                             import Effort, ItemId, Priority


@export
class ChangeCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands changing items: ``update``, ``set-status``, ``close``, ``link``, ``unlink``, ``delete`` and
	``renumber``.
	"""

	@CommandHandler("update", help="Change an item; only given values change.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	@TextOptions("answer", "New answer (questions)")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="New priority.")
	@LongValuedFlag("--effort", dest="effort", metaName="|".join(Effort), optional=True, help="New effort estimate.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="New status.")
	@LongValuedFlagList("--add-label", dest="add_labels", metaName="LABEL", optional=True, help="Add a label.")
	@LongValuedFlagList("--remove-label", dest="remove_labels", metaName="LABEL", optional=True, help="Remove a label.")
	@LongValuedFlagList("--add-location", dest="add_locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", optional=True, help="Add a code location; pinned to the checked-out commit.")
	@LongValuedFlagList("--remove-location", dest="remove_locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", optional=True, help="Remove a code location; without a commit, with any commit.")
	@LongValuedFlagList("--add-related-id", dest="add_related_ids", metaName="ID", optional=True, help="Relate to an item (both ways).")
	@LongValuedFlagList("--remove-related-id", dest="remove_related_ids", metaName="ID", optional=True, help="Remove a relation (both ways).")
	@LongValuedFlagList("--add-issue", dest="add_issues", metaName="REF", optional=True, help="Add an issue reference.")
	@LongValuedFlagList("--remove-issue", dest="remove_issues", metaName="REF", optional=True, help="Remove an issue reference.")
	@LongValuedFlagList("--add-pr", dest="add_prs", metaName="REF", optional=True, help="Add a pull request reference.")
	@LongValuedFlagList("--remove-pr", dest="remove_prs", metaName="REF", optional=True, help="Remove a pull request reference.")
	def HandleUpdate(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``update``.

		:param args: Parsed arguments.
		"""
		keys = {"labels": "labels", "locations": "locations", "related_ids": "related-ids", "issues": "related-issues", "prs": "related-pullrequests"}
		add = {key: getattr(args, f"add_{dest}") for dest, key in keys.items() if len(getattr(args, f"add_{dest}")) > 0}
		remove = {key: getattr(args, f"remove_{dest}") for dest, key in keys.items() if len(getattr(args, f"remove_{dest}")) > 0}
		for relatedId in (*add.get("related-ids", ()), *remove.get("related-ids", ())):
			ItemId.Parse(relatedId)

		itemId = ItemId.Parse(args.id)
		description = ReadText(args, "description")
		answer = ReadText(args, "answer")
		priority = Priority.Parse(args.priority)
		workspace = OpenWorkspace(args)

		workspace.Change(lambda: workspace.Update(
			itemId, title=args.title, description=description, priority=priority,
			status=workspace.Locate(itemId).KIND.StatusType.Parse(args.status), answer=answer, effort=Effort.Parse(args.effort),
			add=add, remove=remove,
		))
		self.WriteResult(str(itemId))

	@CommandHandler("set-status", help="Set an item's status.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@StringArgument("status", "STATUS", help="The new status.")
	def HandleSetStatus(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``set-status``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Update(itemId, status=workspace.Locate(itemId).KIND.StatusType.Parse(args.status)))
		self.WriteResult(f"{itemId} {args.status}")

	@CommandHandler("close", help="Close items: findings -> resolved, todos -> done, questions -> obsolete.")
	@DirOption
	@StringListArgument("ids", "ID", help="The items.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="A different closed status, e.g. wont-fix.")
	def HandleClose(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``close``: close one or more items.

		:param args: Parsed arguments.
		"""
		itemIds = [ItemId.Parse(value) for value in args.ids]
		workspace = OpenWorkspace(args)
		statuses = workspace.Change(lambda: [
			workspace.Close(itemId, workspace.Locate(itemId).KIND.StatusType.Parse(args.status)) for itemId in itemIds
		])
		self.WriteResult("\n".join(f"{itemId} {status}" for itemId, status in zip(itemIds, statuses)))

	@CommandHandler("link", help="Relate two items (both ways, also across repositories).")
	@DirOption
	@StringArgument("first", "ID1", help="An item.")
	@StringArgument("second", "ID2", help="Another item.")
	def HandleLink(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``link``.

		:param args: Parsed arguments.
		"""
		first = ItemId.Parse(args.first)
		second = ItemId.Parse(args.second)
		if first == second:
			raise InvalidValueError("An item can't relate to itself.")

		workspace = OpenWorkspace(args)

		def link() -> None:
			"""Nested function relating both items; the second must exist."""
			workspace.Locate(second)
			workspace.Update(first, add={"related-ids": [str(second)]})

		workspace.Change(link)
		self.WriteNormal(f"Linked {first} <-> {second}")

	@CommandHandler("unlink", help="Remove the relation of two items.")
	@DirOption
	@StringArgument("first", "ID1", help="An item.")
	@StringArgument("second", "ID2", help="Another item.")
	def HandleUnlink(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``unlink``.

		:param args: Parsed arguments.
		"""
		first = ItemId.Parse(args.first)
		second = ItemId.Parse(args.second)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Update(first, remove={"related-ids": [str(second)]}))
		self.WriteNormal(f"Unlinked {first} <-> {second}")

	@CommandHandler("delete", help="Delete an item and references to it; prefer 'close'.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	def HandleDelete(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``delete``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Delete(itemId))
		self.WriteNormal(f"Deleted {itemId}; its number isn't given out again.")

	@CommandHandler("renumber", help="Archive closed items and renumber the open ones of a repository from 1.")
	@DirOption
	@StringArgument("prefix", "PREFIX", help="The repository's prefix.")
	@LongFlag("--dry-run", dest="dry_run", help="Only show the mapping and the files that would change.")
	def HandleRenumber(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``renumber``: write the mapping, the archived IDs and the changed files.

		:param args: Parsed arguments.
		"""
		workspace = OpenWorkspace(args)
		if args.dry_run:
			result = workspace.Renumber(args.prefix, dryRun=True)
		else:
			result = workspace.Change(lambda: workspace.Renumber(args.prefix))

		would = "would " if args.dry_run else ""
		archived = ", ".join(result.Archived) if len(result.Archived) > 0 else "-"
		self.WriteNormal(f"{would}archive {len(result.Archived)} closed items: {archived}")
		self.WriteNormal(f"{would}renumber {len(result.Mapping)} items:")
		for oldId, newId in result.Mapping.items():
			self.WriteNormal(f"{oldId} -> {newId}", indent=1)
		self.WriteNormal(f"{would}change {len(result.Files)} files:")
		for path in result.Files:
			self.WriteNormal(str(path), indent=1)
