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
Building blocks of the command line interface: the reusable option groups of the commands, the protocol the command
mixin-classes expect from the application, and helper functions shared by the commands.
"""
from argparse                                     import Namespace
from datetime                                     import datetime, timedelta, timezone
from json                                         import dumps as json_dumps
from pathlib                                      import Path
from sys                                          import stdin
from typing                                       import Iterable, Optional as Nullable, Protocol, Sequence

from ruamel.yaml.comments                         import CommentedSeq

from pyTooling.Attributes.ArgParse                import ComposeArguments
from pyTooling.Attributes.ArgParse.Argument       import StringArgument
from pyTooling.Attributes.ArgParse.Flag           import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag     import LongValuedFlag
from pyTooling.Attributes.ArgParse.ValuedFlagList import LongValuedFlagList
from pyTooling.Decorators                         import export
from pyTooling.Table                              import Cell, Column, ColumnGroup, GroupKind, Row, RowGroup, Table
from pyTooling.Table.Text                         import TextRenderer
from pyTooling.TerminalUI                         import TerminalApplicationProtocol

from pyFindings                                   import InvalidValueError
from pyFindings.Database                          import Database, YAMLFile
from pyFindings.Formatting                        import ItemListFormat, OutputFormat
from pyFindings.Item                              import Item
from pyFindings.Model                             import Effort, NextAction, PipelineResult, Priority, Timestamp, \
                                                         Vocabulary
from pyFindings.Workspace                         import Workspace


__all__ = ["DirOption", "RepoOptions", "ItemOptions", "ListOptions", "PipelineOptions"]


# --- reusable option groups ------------------------------------------------------------------------------------------
# A composition creates new attribute instances for every handler method it decorates.

DirOption = ComposeArguments(
	lambda: LongValuedFlag("--dir", dest="dir", metaName="DIR", optional=True, help="Data directory (default: $FINDINGS_DIR or the nearest .findings folder)."),
)
"""Option ``--dir``: the data directory."""

RepoOptions = ComposeArguments(
	lambda: LongValuedFlag("--repo", dest="repo", metaName="NAME|PREFIX", optional=True, help="Repository (default: $FINDINGS_REPO or the git working copy around the current directory)."),
	DirOption,
)
"""Options ``--repo`` and ``--dir``."""


@export
def TextOptions(name: str, help: str) -> ComposeArguments:
	"""
	Create a composition of ``--<name>=TEXT`` and ``--<name>-file=FILE``.

	:param name: Option name, e.g. ``description``.
	:param help: What the text is.
	:returns:    Composition adding both options.
	"""
	dest = name.replace("-", "_")

	return ComposeArguments(
		lambda: LongValuedFlag(f"--{name}", dest=dest, metaName="MARKDOWN", optional=True, help=f"{help} (Markdown)."),
		lambda: LongValuedFlag(f"--{name}-file", dest=f"{dest}_file", metaName="FILE", optional=True, help=f"Read the {name} from a file; '-' reads stdin."),
	)


@export
def FormatOption(formats: type[Vocabulary]) -> ComposeArguments:
	"""
	Create a composition of ``--format``.

	:param formats: The enumeration of the formats the command offers; its ``DEFAULT`` is used if none is given.
	:returns:       Composition adding the option.
	"""
	return ComposeArguments(
		lambda: LongValuedFlag("--format", dest="format", metaName="|".join(formats), optional=True, help=f"Output format (default: {formats['DEFAULT']})."),
	)


ItemOptions = ComposeArguments(
	RepoOptions,
	lambda: LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title."),
	TextOptions("description", "Description"),
	lambda: LongValuedFlag("--priority", dest="priority", metaName="|".join(Priority), optional=True, help="Priority (default: medium)."),
	lambda: LongValuedFlag("--effort", dest="effort", metaName="|".join(Effort), optional=True, help="Estimated effort: up to 1 hour, half a day, 2 days, a week, more (not for questions)."),
	lambda: LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="Initial status (default: open)."),
	lambda: LongValuedFlagList("--label", dest="labels", metaName="LABEL", optional=True, help="Label declared in repositories.yaml (see 'findings labels'); repeat for more."),
	lambda: LongValuedFlagList("--location", dest="locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", optional=True, help="Code location; without a commit, the repository's checked-out commit is added; repeat for more."),
	lambda: LongValuedFlagList("--related-id", dest="related_ids", metaName="ID", optional=True, help="Related item, also of another repository; repeat for more."),
	lambda: LongValuedFlagList("--issue", dest="issues", metaName="REF", optional=True, help="Related issue ('#12', 'owner/repo#12' or URL); repeat for more."),
	lambda: LongValuedFlagList("--pr", dest="pull_requests", metaName="REF", optional=True, help="Related pull request; repeat for more."),
	lambda: LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="created-by (default: claude inside Claude Code, else $USER)."),
)
"""Options of the ``add-*`` commands."""

ListOptions = ComposeArguments(
	RepoOptions,
	lambda: LongFlag("--all-repos", dest="all_repos", help="All registered repositories."),
	lambda: LongFlag("--all", dest="all", help="Include closed items."),
	lambda: LongValuedFlagList("--status", dest="statuses", metaName="STATUS", optional=True, help="Only this status; repeat for more."),
	lambda: LongValuedFlagList("--priority", dest="priorities", metaName="PRIORITY", optional=True, help="Only this priority; repeat for more."),
	lambda: LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher."),
	lambda: LongValuedFlagList("--label", dest="labels", metaName="LABEL", optional=True, help="Only items with this label; repeat: all must match."),
	lambda: LongValuedFlag("--created-by", dest="created_by", metaName="WHO", optional=True, help="Only items created by WHO."),
	lambda: LongValuedFlag("--text", dest="text", metaName="TEXT", optional=True, help="Only items whose texts contain TEXT (case-insensitive)."),
	lambda: LongValuedFlagList("--pipeline-result", dest="pipeline_results", metaName="RESULT", optional=True, help="Only items with a pipeline of this result."),
	lambda: LongValuedFlagList("--pipeline-action", dest="pipeline_actions", metaName="ACTION", optional=True, help="Only items with a pipeline of this next action."),
	lambda: LongValuedFlag("--sort", dest="sort", metaName="priority|id|updated", optional=True, help="Sort order (default: priority)."),
	FormatOption(ItemListFormat),
)
"""Filters and output format of the ``list*`` commands."""

PipelineOptions = ComposeArguments(
	DirOption,
	lambda: StringArgument("id", "ID", help="The finding or todo."),
	lambda: LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run or job; identifies the entry."),
	lambda: LongValuedFlag("--result", dest="result", metaName="RESULT", optional=True, help=f"{', '.join(PipelineResult)}."),
	lambda: LongValuedFlag("--next-action", dest="next_action", metaName="ACTION", optional=True, help=f"{', '.join(NextAction)}."),
	TextOptions("comment", "What was found"),
)
"""Options of ``add-pipeline`` and ``update-pipeline``."""


@export
class ApplicationProtocol(TerminalApplicationProtocol, Protocol):
	"""
	The members the command mixin-classes expect from the application they are mixed into.

	Each mixin-class names this protocol as its ``expects`` class keyword argument, and its handler methods annotate
	``self`` with it, so a type-checker checks their calls.
	"""

	def WriteResult(self, text: str) -> None:
		"""
		Write a command's result to *STDOUT* as it is: no color, no prefix, so other programs can read it.

		:param text: The result.
		"""
		...


@export
def OpenWorkspace(args: Namespace) -> Workspace:
	"""
	Open the data directory selected by the arguments.

	:param args: Parsed arguments.
	:returns:    The workspace.
	"""
	if (directory := getattr(args, "dir", None)) is None:
		directory = getattr(args, "global_dir", None)

	return Workspace(Workspace.FindDataDirectory(None if directory is None else Path(directory)))


@export
def SelectedRepository(args: Namespace) -> Nullable[str]:
	"""
	Return the repository selected by the arguments.

	:param args: Parsed arguments.
	:returns:    Name or prefix, or ``None`` for the default.
	"""
	if (repository := getattr(args, "repo", None)) is None:
		repository = getattr(args, "global_repo", None)

	return repository


@export
def ReadText(args: Namespace, name: str) -> Nullable[str]:
	"""
	Read a text option: ``--<name>=TEXT`` or ``--<name>-file=FILE`` (``-`` reads stdin).

	:param args: Parsed arguments.
	:param name: Option name, e.g. ``description``.
	:returns:    The text, or ``None`` if neither option is given.
	"""
	dest = name.replace("-", "_")
	if (file := getattr(args, f"{dest}_file", None)) is None:
		return getattr(args, dest, None)
	elif file == "-":
		return stdin.read()

	return Path(file).read_text(encoding="utf-8")


@export
def SelectFormat(args: Namespace, formats: type[Vocabulary]) -> OutputFormat:
	"""
	Return the output format selected with ``--format``.

	:param args:        Parsed arguments.
	:param formats:     The enumeration of the formats the command offers.
	:returns:           The format; the enumeration's ``DEFAULT`` if none is given.
	:raises ValueError: If the command doesn't offer the format. |br|
	                    The note lists the formats it offers.
	"""
	if args.format is None:
		return OutputFormat(formats["DEFAULT"])

	return OutputFormat(formats.Parse(args.format))


@export
def SelectDatabases(workspace: Workspace, args: Namespace) -> list[Database]:
	"""
	Return the databases a read command works on: one, or all with ``--all-repos``.

	:param workspace: The workspace.
	:param args:      Parsed arguments.
	:returns:         The databases.
	"""
	if getattr(args, "all_repos", False):
		return workspace.AllDatabases()

	return [workspace.ResolveRepository(SelectedRepository(args))]


@export
def WriteTextTable(app: ApplicationProtocol, header: Sequence[str], rows: Iterable[Sequence[str]], emptyText: str) -> None:
	"""
	Write rows of text as a table with aligned columns, or a text saying there are none.

	The table is a :class:`pyTooling.Table.Table` with a header row, rendered by a
	:class:`~pyTooling.Table.Text.TextRenderer` without a rule below the header. Lines have no trailing blanks.

	:param app:       The application writing the result.
	:param header:    The column titles.
	:param rows:      The rows, one text per column.
	:param emptyText: Text written instead of the table, if there are no rows.
	"""
	bodyRows = [Row(tuple(Cell(text) for text in row)) for row in rows]
	if len(bodyRows) == 0:
		app.WriteResult(emptyText)
		return

	table = Table(
		columnGroups=(ColumnGroup(GroupKind.Body, tuple(Column() for _ in header)), ),
		rowGroups=(
			RowGroup(GroupKind.Header, (Row(tuple(Cell(title) for title in header)), )),
			RowGroup(GroupKind.Body, bodyRows),
		)
	)
	app.WriteResult(TextRenderer(headerRule=None).Render(table).rstrip("\n"))


@export
def WriteItems(app: ApplicationProtocol, items: Sequence[Item], outputFormat: OutputFormat) -> None:
	"""
	Write a list of items in an output format.

	:param app:          The application.
	:param items:        The items.
	:param outputFormat: The format.
	"""
	if outputFormat is OutputFormat.Table:
		WriteTextTable(
			app,
			("ID", "PRIORITY", "STATUS", "TITLE"),
			(
				(str(item.Id), str(item.Priority), str(item.Status), item.Title + (f"  [{', '.join(item.Labels)}]" if item.Labels else ""))
				for item in items
			),
			"(no items)"
		)
	elif outputFormat is OutputFormat.Ids:
		app.WriteResult("\n".join(str(item.Id) for item in items))
	elif outputFormat is OutputFormat.JSON:
		app.WriteResult(json_dumps([item.ToDict() for item in items], indent=2, ensure_ascii=False))
	elif outputFormat is OutputFormat.YAML:
		sequence = CommentedSeq(item.YAMLNode for item in items)
		sequence.fa.set_block_style()
		app.WriteResult(YAMLFile.Dump(sequence).rstrip("\n") if items else "[]")
	else:
		app.WriteResult("\n\n".join(item.ToMarkdown() for item in items))

@export
def ParseCutoff(value: str) -> str:
	"""
	Convert ``--not-asked-since`` into a timestamp.

	:param value:              ``30m``, ``12h``, ``2d`` or a timestamp ``YYYY-MM-DDTHH:MM:SSZ``.
	:returns:                  The timestamp.
	:raises InvalidValueError: For any other value.
	"""
	units = {"m": "minutes", "h": "hours", "d": "days"}
	if len(value) >= 2 and value[:-1].isdigit() and value[-1] in units:
		moment = datetime.now(timezone.utc) - timedelta(**{units[value[-1]]: int(value[:-1])})
		return moment.strftime(Timestamp.FORMAT)

	try:
		datetime.strptime(value, Timestamp.FORMAT)
	except ValueError as cause:
		ex = InvalidValueError(f"'{value}' is neither a duration nor a timestamp.")
		ex.add_note("Use e.g. 30m, 12h, 2d or 2026-11-30T10:00:00Z.")
		raise ex from cause

	return value
