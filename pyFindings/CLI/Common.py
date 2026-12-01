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
from typing                                       import Any, Callable, Optional as Nullable, Protocol, Sequence

from ruamel.yaml.comments                         import CommentedSeq

from pyTooling.Attributes.ArgParse.Argument       import StringArgument
from pyTooling.Attributes.ArgParse.Flag           import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag     import LongValuedFlag
from pyTooling.Attributes.ArgParse.ValuedFlagList import LongValuedFlagList
from pyTooling.Decorators                         import export
from pyTooling.TerminalUI                         import TerminalApplicationProtocol

from pyFindings                                   import InvalidValueError
from pyFindings.Database                          import Database, YAMLFile
from pyFindings.Formatting                        import ItemListFormat, OutputFormat, TextTable
from pyFindings.Item                              import Item
from pyFindings.Model                             import Effort, NextAction, PipelineResult, Priority, Timestamp, \
                                                         Vocabulary
from pyFindings.Workspace                         import Workspace

Handler = Callable[..., Any]
"""A command handler method."""

Decorator = Callable[[Handler], Handler]
"""A decorator of command handler methods."""


# --- reusable option groups ------------------------------------------------------------------------------------------
# Each helper creates new attribute instances, so every handler method gets its own.

@export
def ComposeDecorators(*decorators: Decorator) -> Decorator:
	"""
	Combine several decorators into one.

	:param decorators: The decorators, outermost first.
	:returns:          Decorator function that applies all of them.
	"""
	def decorate(func: Handler) -> Handler:
		"""
		Decorator function, which applies the decorators, innermost first.

		:param func: The handler method.
		:returns:    The decorated handler method.
		"""
		for decorator in reversed(decorators):
			func = decorator(func)

		return func

	return decorate


@export
def DirOption(func: Handler) -> Handler:
	"""
	Add ``--dir``: the data directory.

	:param func: The handler method.
	:returns:    The decorated handler method.
	"""
	return LongValuedFlag("--dir", dest="dir", metaName="DIR", optional=True, help="Data directory (default: $FINDINGS_DIR or the nearest .findings folder).")(func)


@export
def RepoOptions(func: Handler) -> Handler:
	"""
	Add ``--repo`` and ``--dir``.

	:param func: The handler method.
	:returns:    The decorated handler method.
	"""
	return ComposeDecorators(
		LongValuedFlag("--repo", dest="repo", metaName="NAME|PREFIX", optional=True, help="Repository (default: $FINDINGS_REPO or the git working copy around the current directory)."),
		DirOption,
	)(func)


@export
def TextOptions(name: str, help: str) -> Decorator:
	"""
	Create a decorator adding ``--<name>=TEXT`` and ``--<name>-file=FILE``.

	:param name: Option name, e.g. ``description``.
	:param help: What the text is.
	:returns:    Decorator function adding both options.
	"""
	dest = name.replace("-", "_")

	return ComposeDecorators(
		LongValuedFlag(f"--{name}", dest=dest, metaName="MARKDOWN", optional=True, help=f"{help} (Markdown)."),
		LongValuedFlag(f"--{name}-file", dest=f"{dest}_file", metaName="FILE", optional=True, help=f"Read the {name} from a file; '-' reads stdin."),
	)


@export
def FormatOption(formats: type[Vocabulary]) -> Decorator:
	"""
	Create a decorator adding ``--format``.

	:param formats: The enumeration of the formats the command offers; its ``DEFAULT`` is used if none is given.
	:returns:       Decorator function adding the option.
	"""
	return LongValuedFlag("--format", dest="format", metaName="|".join(formats), optional=True, help=f"Output format (default: {formats['DEFAULT']}).")


@export
def ItemOptions(func: Handler) -> Handler:
	"""
	Add the options of the ``add-*`` commands.

	:param func: The handler method.
	:returns:    The decorated handler method.
	"""
	return ComposeDecorators(
		RepoOptions,
		LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title."),
		TextOptions("description", "Description"),
		LongValuedFlag("--priority", dest="priority", metaName="|".join(Priority), optional=True, help="Priority (default: medium)."),
		LongValuedFlag("--effort", dest="effort", metaName="|".join(Effort), optional=True, help="Estimated effort: up to 1 hour, half a day, 2 days, a week, more (not for questions)."),
		LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="Initial status (default: open)."),
		LongValuedFlagList("--label", dest="labels", metaName="LABEL", optional=True, help="Label declared in repositories.yaml (see 'findings labels'); repeat for more."),
		LongValuedFlagList("--location", dest="locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", optional=True, help="Code location; without a commit, the repository's checked-out commit is added; repeat for more."),
		LongValuedFlagList("--related-id", dest="related_ids", metaName="ID", optional=True, help="Related item, also of another repository; repeat for more."),
		LongValuedFlagList("--issue", dest="issues", metaName="REF", optional=True, help="Related issue ('#12', 'owner/repo#12' or URL); repeat for more."),
		LongValuedFlagList("--pr", dest="pull_requests", metaName="REF", optional=True, help="Related pull request; repeat for more."),
		LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="created-by (default: claude inside Claude Code, else $USER)."),
	)(func)


@export
def ListOptions(func: Handler) -> Handler:
	"""
	Add the filters of the ``list*`` commands.

	:param func: The handler method.
	:returns:    The decorated handler method.
	"""
	return ComposeDecorators(
		RepoOptions,
		LongFlag("--all-repos", dest="all_repos", help="All registered repositories."),
		LongFlag("--all", dest="all", help="Include closed items."),
		LongValuedFlagList("--status", dest="statuses", metaName="STATUS", optional=True, help="Only this status; repeat for more."),
		LongValuedFlagList("--priority", dest="priorities", metaName="PRIORITY", optional=True, help="Only this priority; repeat for more."),
		LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher."),
		LongValuedFlagList("--label", dest="labels", metaName="LABEL", optional=True, help="Only items with this label; repeat: all must match."),
		LongValuedFlag("--created-by", dest="created_by", metaName="WHO", optional=True, help="Only items created by WHO."),
		LongValuedFlag("--text", dest="text", metaName="TEXT", optional=True, help="Only items whose texts contain TEXT (case-insensitive)."),
		LongValuedFlagList("--pipeline-result", dest="pipeline_results", metaName="RESULT", optional=True, help="Only items with a pipeline of this result."),
		LongValuedFlagList("--pipeline-action", dest="pipeline_actions", metaName="ACTION", optional=True, help="Only items with a pipeline of this next action."),
		LongValuedFlag("--sort", dest="sort", metaName="priority|id|updated", optional=True, help="Sort order (default: priority)."),
		FormatOption(ItemListFormat),
	)(func)


@export
def PipelineOptions(func: Handler) -> Handler:
	"""
	Add the options of ``add-pipeline`` and ``update-pipeline``.

	:param func: The handler method.
	:returns:    The decorated handler method.
	"""
	return ComposeDecorators(
		DirOption,
		StringArgument("id", "ID", help="The finding or todo."),
		LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run or job; identifies the entry."),
		LongValuedFlag("--result", dest="result", metaName="RESULT", optional=True, help=f"{', '.join(PipelineResult)}."),
		LongValuedFlag("--next-action", dest="next_action", metaName="ACTION", optional=True, help=f"{', '.join(NextAction)}."),
		TextOptions("comment", "What was found"),
	)(func)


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
def WriteItems(app: ApplicationProtocol, items: Sequence[Item], outputFormat: OutputFormat) -> None:
	"""
	Write a list of items in an output format.

	:param app:          The application.
	:param items:        The items.
	:param outputFormat: The format.
	"""
	if outputFormat is OutputFormat.Table:
		table = TextTable("ID", "PRIORITY", "STATUS", "TITLE")
		for item in items:
			labels = f"  [{', '.join(item.Labels)}]" if item.Labels else ""
			table.AddRow(str(item.Id), str(item.Priority), str(item.Status), item.Title + labels)
		app.WriteResult(str(table) if len(table) > 0 else "(no items)")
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
