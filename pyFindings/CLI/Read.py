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
Commands of the ``findings`` program reading items. They write their result to *STDOUT*, in the format chosen with
``--format``.
"""
from argparse                                     import Namespace
from json                                         import dumps as json_dumps
from typing                                       import Any

from pyTooling.Attributes.ArgParse                import CommandHandler
from pyTooling.Attributes.ArgParse.Argument       import StringListArgument
from pyTooling.Attributes.ArgParse.Flag           import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag     import LongValuedFlag
from pyTooling.Attributes.ArgParse.ValuedFlagList import LongValuedFlagList
from pyTooling.Decorators                         import export
from pyTooling.MetaClasses                        import ExtendedType

from pyFindings                                   import InvalidValueError, ItemError
from pyFindings.CLI.Common                        import ApplicationProtocol, DirOption, FormatOption, ListOptions, \
                                                         OpenWorkspace, ParseCutoff, RepoOptions, SelectDatabases, \
                                                         SelectFormat, WriteItems
from pyFindings.Database                          import YAMLFile
from pyFindings.Formatting                        import ItemFormat, ItemListFormat, OutputFormat, \
                                                         PipelineListFormat, QuestionListFormat, SummaryFormat, \
                                                         TextTable
from pyFindings.Item                              import Item, Question, Rollout, WorkItem
from pyFindings.Model                             import ItemId, Kind, NextAction, PipelineResult, Priority, \
                                                         QuestionStatus, RolloutState


def _ListItems(app: ApplicationProtocol, args: Namespace, kinds: tuple[Kind, ...]) -> None:
	"""
	Write the items matching the list filters.

	:param app:   The application.
	:param args:  Parsed arguments.
	:param kinds: The kinds to list.
	"""
	knownStatuses = {str(status) for kind in Kind for status in kind.StatusType}
	for status in args.statuses:
		if status not in knownStatuses:
			ex = InvalidValueError(f"'{status}' is not a status.")
			ex.add_note(f"Allowed values: {', '.join(sorted(knownStatuses))}.")
			raise ex

	priorities = {Priority.Parse(priority) for priority in args.priorities}
	minimumPriority = Priority.Parse(args.min_priority)
	pipelineResults = {PipelineResult.Parse(result) for result in args.pipeline_results}
	pipelineActions = {NextAction.Parse(action) for action in args.pipeline_actions}
	outputFormat = SelectFormat(args, ItemListFormat)

	def matches(item: Item) -> bool:
		"""
		Nested function checking an item against the filters.

		:param item: The item.
		:returns:    ``True``, if the item passes every filter.
		"""
		if len(args.statuses) > 0:
			if str(item.Status) not in args.statuses:
				return False
		elif not args.all and item.IsClosed:
			return False

		if priorities and item.Priority not in priorities:
			return False
		elif minimumPriority is not None and item.Priority.Rank < minimumPriority.Rank:
			return False
		elif not set(args.labels) <= set(item.Labels):
			return False
		elif args.created_by and item.CreatedBy != args.created_by:
			return False
		elif args.text and args.text.lower() not in "\n".join(item.SearchTexts()).lower():
			return False

		pipelines = item.Pipelines if isinstance(item, WorkItem) else []
		if pipelineResults and not any(pipeline.Result in pipelineResults for pipeline in pipelines):
			return False
		elif pipelineActions and not any(pipeline.NextAction in pipelineActions for pipeline in pipelines):
			return False

		return True

	workspace = OpenWorkspace(args)
	items = [item for database in SelectDatabases(workspace, args) for item in database.Items(kinds) if matches(item)]

	sort = "priority" if args.sort is None else args.sort
	if sort == "id":
		items.sort(key=lambda item: item.Id.SortKey)
	elif sort == "updated":
		items.sort(key=lambda item: item.LastUpdatedAt, reverse=True)
	elif sort == "priority":
		items.sort(key=lambda item: (-item.Priority.Rank, item.Id.SortKey))
	else:
		ex = InvalidValueError(f"'{sort}' is not a sort order.")
		ex.add_note("Allowed values: priority, id, updated.")
		raise ex

	WriteItems(app, items, outputFormat)

@export
class ReadCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands reading items: ``list``, ``list-*``, ``show``, ``open-questions``, ``pipelines``, ``rollouts`` and
	``stats``.
	"""

	@CommandHandler("list", help="List open findings, todos and questions.")
	@ListOptions
	@LongValuedFlagList("--kind", dest="kinds", metaName="KIND", optional=True, help="finding, todo, question or rollout; repeat for more.")
	def HandleList(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``list``: items of all or the selected kinds.

		:param args: Parsed arguments.
		"""
		kinds = tuple(Kind.Parse(kind) for kind in args.kinds) if len(args.kinds) > 0 else tuple(Kind)
		_ListItems(self, args, kinds)

	@CommandHandler("list-findings", help="List open findings.")
	@ListOptions
	def HandleListFindings(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-findings``.

		:param args: Parsed arguments.
		"""
		_ListItems(self, args, (Kind.Finding, ))

	@CommandHandler("list-todos", help="List open todos.")
	@ListOptions
	def HandleListTodos(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-todos``.

		:param args: Parsed arguments.
		"""
		_ListItems(self, args, (Kind.Todo, ))

	@CommandHandler("list-questions", help="List open questions.")
	@ListOptions
	def HandleListQuestions(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-questions``.

		:param args: Parsed arguments.
		"""
		_ListItems(self, args, (Kind.Question, ))

	@CommandHandler("show", help="Show items; for an unknown ID, what renumbering did to it.")
	@DirOption
	@StringListArgument("ids", "ID", help="Item IDs.")
	@FormatOption(ItemFormat)
	def HandleShow(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``show``. An ID that renumbering archived is shown from the archive.

		:param args: Parsed arguments.
		"""
		outputFormat = SelectFormat(args, ItemFormat)
		workspace = OpenWorkspace(args)
		items = []
		for value in args.ids:
			itemId = ItemId.Parse(value)
			try:
				items.append(workspace.Locate(itemId))
			except ItemError:
				if (archived := workspace.FindArchived(itemId)) is None:
					raise

				for event in workspace.History(itemId):
					self.WriteNormal(f"# {event}")
				items.append(archived)

		WriteItems(self, items, outputFormat)

	@CommandHandler("open-questions", help="Open questions as Markdown, ready to present.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongValuedFlag("--not-asked-since", dest="not_asked_since", metaName="30m|12h|2d|ISO", optional=True, help="Only questions not presented since then.")
	@LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher.")
	@FormatOption(QuestionListFormat)
	def HandleOpenQuestions(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``open-questions``.

		Highest priority first; within a priority, never asked and longest unasked first.

		:param args: Parsed arguments.
		"""
		outputFormat = SelectFormat(args, QuestionListFormat)
		cutoff = None if args.not_asked_since is None else ParseCutoff(args.not_asked_since)
		minimumPriority = Priority.Parse(args.min_priority)
		workspace = OpenWorkspace(args)

		questions: list[Question] = []
		for database in SelectDatabases(workspace, args):
			for item in database.ItemsOfType(Question):
				if item.Status is not QuestionStatus.Open:
					continue
				elif cutoff is not None and item.LastAskedAt is not None and item.LastAskedAt >= cutoff:
					continue
				elif minimumPriority is not None and item.Priority.Rank < minimumPriority.Rank:
					continue

				questions.append(item)

		questions.sort(key=lambda question: (-question.Priority.Rank, "" if question.LastAskedAt is None else question.LastAskedAt, question.Id.SortKey))
		WriteItems(self, questions, outputFormat)

	@CommandHandler("pipelines", help="List investigated CI runs of open findings and todos.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongFlag("--all", dest="all", help="Include closed items.")
	@LongValuedFlagList("--result", dest="results", metaName="RESULT", optional=True, help="Only this result; repeat for more.")
	@LongValuedFlagList("--next-action", dest="next_actions", metaName="ACTION", optional=True, help="Only this next action; repeat for more.")
	@FormatOption(PipelineListFormat)
	def HandlePipelines(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``pipelines``: one row per pipeline run, most recently checked first.

		:param args: Parsed arguments.
		"""
		outputFormat = SelectFormat(args, PipelineListFormat)
		results = {PipelineResult.Parse(result) for result in args.results}
		nextActions = {NextAction.Parse(action) for action in args.next_actions}
		workspace = OpenWorkspace(args)

		rows: list[dict[str, Any]] = []
		for database in SelectDatabases(workspace, args):
			for item in database.ItemsOfType(WorkItem):
				if not args.all and item.IsClosed:
					continue

				for pipeline in item.Pipelines:
					if results and pipeline.Result not in results:
						continue
					elif nextActions and pipeline.NextAction not in nextActions:
						continue

					rows.append({"id": str(item.Id), "title": item.Title, **pipeline.ToDict()})
		rows.sort(key=lambda row: row["checked-at"], reverse=True)

		if outputFormat is OutputFormat.JSON:
			self.WriteResult(json_dumps(rows, indent=2, ensure_ascii=False))
		elif outputFormat is OutputFormat.YAML:
			self.WriteResult(YAMLFile.Dump(rows).rstrip("\n") if rows else "[]")
		else:
			table = TextTable("ID", "RESULT", "NEXT", "CHECKED", "URL")
			table.AddRows((row["id"], row["result"], row.get("next-action", "-"), row["checked-at"], row["url"]) for row in rows)
			self.WriteResult(str(table) if len(table) > 0 else "(no pipelines)")

	@CommandHandler("rollouts", help="List open rollouts with their progress.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongFlag("--all", dest="all", help="Include finished rollouts.")
	@FormatOption(ItemListFormat)
	def HandleRollouts(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``rollouts``: one row per rollout with its progress.

		:param args: Parsed arguments.
		"""
		outputFormat = SelectFormat(args, ItemListFormat)
		workspace = OpenWorkspace(args)
		rollouts: list[Rollout] = []
		for database in SelectDatabases(workspace, args):
			for item in database.ItemsOfType(Rollout):
				if args.all or not item.IsClosed:
					rollouts.append(item)
		rollouts.sort(key=lambda rollout: (-rollout.Priority.Rank, rollout.Id.SortKey))

		if outputFormat is not OutputFormat.Table:
			WriteItems(self, rollouts, outputFormat)
			return

		table = TextTable("ID", "STATUS", "MERGED", "PENDING", "TITLE")
		for rollout in rollouts:
			merged, total = rollout.Progress
			pending = ", ".join(prefix for prefix, target in rollout.Targets.items() if target.State is not RolloutState.PullRequestMerged)
			table.AddRow(str(rollout.Id), str(rollout.Status), f"{merged}/{total}", pending if pending != "" else "-", rollout.Title)
		self.WriteResult(str(table) if len(table) > 0 else "(no rollouts)")

	@CommandHandler("stats", help="Count items per kind and status.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@FormatOption(SummaryFormat)
	def HandleStats(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``stats``: a summary per repository.

		:param args: Parsed arguments.
		"""
		outputFormat = SelectFormat(args, SummaryFormat)
		statistics = [database.Statistics() for database in SelectDatabases(OpenWorkspace(args), args)]
		if outputFormat is OutputFormat.JSON:
			self.WriteResult(json_dumps(statistics, indent=2, ensure_ascii=False))
			return

		lines = []
		for summary in statistics:
			lines.append(f"{summary['prefix']} {summary['name']}  (next {', '.join(summary['next-ids'])})")
			for kind in Kind:
				counts = summary[kind.Section]
				detail = ", ".join(f"{status}={count}" for status, count in counts["statuses"].items())
				lines.append(f"  {(kind.Section + ':').ljust(11)} {counts['total']} total, {counts['open']} open" + (f"  ({detail})" if detail else ""))
		self.WriteResult("\n".join(lines))
