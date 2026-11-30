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
The ``findings`` command line interface, built with :mod:`pyTooling.Attributes.ArgParse` and
:class:`~pyTooling.TerminalUI.TerminalApplication`.

A command writes its **result** - an ID, a list of items, JSON - to *STDOUT* as it is, so it can be piped into
another program such as ``jq``. Messages for a human go through the terminal application's ``Write***`` methods;
errors and their notes go to *STDERR*.

.. rubric:: Exit codes

======  ===============================================================================================================
Code    Meaning
======  ===============================================================================================================
0       Success.
1       Error, e.g. an unknown ID or a value that isn't allowed. Nothing was written.
2       Usage error: an unknown option or a missing argument.
255     ``validate`` or ``doctor`` found problems.
======  ===============================================================================================================
"""
from argparse                                 import ArgumentError, Namespace, RawDescriptionHelpFormatter
from datetime                                 import datetime, timedelta, timezone
from importlib                                import import_module
from json                                     import dumps as json_dumps
from pathlib                                  import Path
from sys                                      import argv as sys_argv, stdin
from textwrap                                 import dedent
from types                                    import ModuleType
from typing                                   import Any, Callable, ClassVar, Iterable, NoReturn, \
                                                     Optional as Nullable, Sequence

from ruamel.yaml.comments                     import CommentedSeq

from pyTooling.Attributes.ArgParse            import ArgParseHelperMixin, CommandHandler, DefaultHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument, StringListArgument
from pyTooling.Attributes.ArgParse.Flag       import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Common                         import getResourceFile
from pyTooling.Decorators                     import export
from pyTooling.TerminalUI                     import Mode, TerminalApplication
from pyTooling.Warning                        import WarningCollector

from pyFindings                               import FindingsException, InvalidValueError, ItemError, Resources
from pyFindings.ArgParse                      import LongValuedFlagList
from pyFindings.Database                      import Archive, Database, Label, RepositoryIndex, YAMLFile
from pyFindings.Formatting                    import OutputFormat, TextTable
from pyFindings.Git                           import GitWorkingCopy
from pyFindings.Item                          import Item, Question, Rollout, WorkItem
from pyFindings.Model                         import Effort, FindingStatus, ItemId, Kind, NextAction, PipelineResult, \
                                                     Priority, QuestionStatus, RolloutState, RolloutStatus, Status, \
                                                     Timestamp, TodoStatus
from pyFindings.Workspace                     import Workspace


Handler = Callable[..., Any]
"""A command handler method."""

Decorator = Callable[[Handler], Handler]
"""A decorator of command handler methods."""

_EPILOG = dedent("""\
	IDs: VM23 is a finding or todo of the repository with prefix VM (one shared counter), VM-Q15 a question.
	Commands with an ID find the database from its prefix. Other commands use --repo=NAME|PREFIX, $FINDINGS_REPO,
	or the git working copy around the current directory.
	Data directory: --dir, $FINDINGS_DIR, or the nearest .findings folder in the current directory or its parents.
	Markdown text: --description-file=- (also --answer-file, --reason-file, --comment-file) reads stdin.
	'findings help COMMAND' shows a command's options.
	""")
"""Text below the program's help page."""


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
def FormatOption(formats: Sequence[OutputFormat]) -> Decorator:
	"""
	Create a decorator adding ``--format``.

	:param formats: The formats the command offers; the first is the default.
	:returns:       Decorator function adding the option.
	"""
	return LongValuedFlag("--format", dest="format", metaName="|".join(formats), optional=True, help=f"Output format (default: {formats[0]}).")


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
		LongValuedFlagList("--label", dest="labels", metaName="LABEL", help="Label declared in repositories.yaml (see 'findings labels'); repeat for more."),
		LongValuedFlagList("--location", dest="locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", help="Code location; without a commit, the repository's checked-out commit is added; repeat for more."),
		LongValuedFlagList("--related-id", dest="related_ids", metaName="ID", help="Related item, also of another repository; repeat for more."),
		LongValuedFlagList("--issue", dest="issues", metaName="REF", help="Related issue ('#12', 'owner/repo#12' or URL); repeat for more."),
		LongValuedFlagList("--pr", dest="pull_requests", metaName="REF", help="Related pull request; repeat for more."),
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
		LongValuedFlagList("--status", dest="statuses", metaName="STATUS", help="Only this status; repeat for more."),
		LongValuedFlagList("--priority", dest="priorities", metaName="PRIORITY", help="Only this priority; repeat for more."),
		LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher."),
		LongValuedFlagList("--label", dest="labels", metaName="LABEL", help="Only items with this label; repeat: all must match."),
		LongValuedFlag("--created-by", dest="created_by", metaName="WHO", optional=True, help="Only items created by WHO."),
		LongValuedFlag("--text", dest="text", metaName="TEXT", optional=True, help="Only items whose texts contain TEXT (case-insensitive)."),
		LongValuedFlagList("--pipeline-result", dest="pipeline_results", metaName="RESULT", help="Only items with a pipeline of this result."),
		LongValuedFlagList("--pipeline-action", dest="pipeline_actions", metaName="ACTION", help="Only items with a pipeline of this next action."),
		LongValuedFlag("--sort", dest="sort", metaName="priority|id|updated", optional=True, help="Sort order (default: priority)."),
		FormatOption(tuple(OutputFormat)),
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
class Application(TerminalApplication, ArgParseHelperMixin):
	"""
	The ``findings`` program: one handler method per command.

	A writing command runs its change through :meth:`~pyFindings.Workspace.Workspace.Change`: under the data
	directory's lock, validated before anything is written.
	"""

	HEADLINE:      ClassVar[str] =        "pyFindings - findings, todos and questions of AI agents"  #: Headline of the help and version pages.
	DUNDER_MODULE: ClassVar[ModuleType] = import_module("pyFindings")                                #: Package with the dunder variables, read by :meth:`_PrintVersion`.

	def __init__(self) -> None:
		"""
		Initializes the program and its argument parser.
		"""
		super().__init__(Mode.TextToStdOut_ErrorsToStdErr)

		# WORKAROUND: TerminalApplication writes ANSI color codes into pipes and files, too (issue draft "TerminalUI:
		# no colors when the output isn't a terminal"). Agents read the output as text, so colors stay off there.
		if not (self._stdout.isatty() and self._stderr.isatty()):
			Application.FOREGROUND = {color: "" for color in TerminalApplication.FOREGROUND}

		ArgParseHelperMixin.__init__(
			self,
			prog="findings",
			description="Per-repository database of findings, todos and questions.",
			epilog=_EPILOG,
			formatter_class=RawDescriptionHelpFormatter,
			add_help=False,
		)

	def _PrintHeadline(self, width: int = 80) -> None:
		"""
		Print the program headline, framed by lines.

		Same as :meth:`TerminalApplication._PrintHeadline <pyTooling.TerminalUI.TerminalApplication._PrintHeadline>`, but
		with the colors of this class - they are off when the output isn't a terminal - and the color reset at the end of
		each line (WORKAROUND, issue draft "TerminalUI: no colors when the output isn't a terminal").

		:param width: Optional, number of characters of the lines; ``0`` uses the terminal's width. Default: ``80``.
		"""
		if width == 0:
			width = self._width

		headline = self.FOREGROUND["HEADLINE"]
		reset =    self.FOREGROUND["NOCOLOR"]
		self.WriteNormal(f"{headline}{'=' * width}{reset}")
		self.WriteNormal(f"{headline}{self.HEADLINE:^{width}s}{reset}")
		self.WriteNormal(f"{headline}{'=' * width}{reset}")

	def Run(self, enableAutoComplete: bool = True) -> None:
		"""
		Parse the command line arguments and call the handler method the command selects.

		Unlike :meth:`ArgParseHelperMixin.Run <pyTooling.Attributes.ArgParse.ArgParseHelperMixin.Run>`, an unknown
		argument is a usage error instead of being ignored (see the issue draft "Attributes.ArgParse: Run ignores unknown
		arguments").

		The data model reports a value it doesn't accept - a title of several lines, an unknown status - as
		:exc:`ValueError`. Here, at the user interface, such an error becomes an :exc:`~pyFindings.InvalidValueError`
		with the same message and notes, so it's written as an error instead of a traceback.

		:param enableAutoComplete: Optional, if ``True``, register the parser with ``argcomplete``, if installed.
		:raises InvalidValueError: If a value given on the command line isn't accepted.
		"""
		if enableAutoComplete:
			self._EnabledAutoComplete()

		try:
			self._RouteToHandler(self.MainParser.parse_args())
		except FindingsException:
			raise
		except ValueError as cause:
			ex = InvalidValueError(str(cause))
			for note in getattr(cause, "__notes__", ()):
				ex.add_note(note)
			raise ex from cause

	# --- helpers -------------------------------------------------------------------------------------------------------

	def WriteResult(self, text: str) -> None:
		"""
		Write a command's result to *STDOUT* as it is: no color, no prefix, so other programs can read it.

		:param text: The result.
		"""
		self.WriteLineToStdOut(text)

	@staticmethod
	def _Workspace(args: Namespace) -> Workspace:
		"""
		Open the data directory selected by the arguments.

		:param args: Parsed arguments.
		:returns:    The workspace.
		"""
		if (directory := getattr(args, "dir", None)) is None:
			directory = getattr(args, "global_dir", None)

		return Workspace(Workspace.FindDataDirectory(None if directory is None else Path(directory)))

	@staticmethod
	def _Repository(args: Namespace) -> Nullable[str]:
		"""
		Return the repository selected by the arguments.

		:param args: Parsed arguments.
		:returns:    Name or prefix, or ``None`` for the default.
		"""
		if (repository := getattr(args, "repo", None)) is None:
			repository = getattr(args, "global_repo", None)

		return repository

	@staticmethod
	def _Text(args: Namespace, name: str) -> Nullable[str]:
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

	@staticmethod
	def _Format(args: Namespace, formats: Sequence[OutputFormat]) -> OutputFormat:
		"""
		Return the output format selected with ``--format``.

		:param args:               Parsed arguments.
		:param formats:            The formats the command offers; the first is the default.
		:returns:                  The format.
		:raises InvalidValueError: If the command doesn't offer the format.
		"""
		if args.format is None:
			return formats[0]
		elif (outputFormat := OutputFormat.Parse(args.format)) is None or outputFormat not in formats:
			ex = InvalidValueError(f"Format '{args.format}' isn't offered by this command.")
			ex.add_note(f"Allowed values: {', '.join(formats)}.")
			raise ex

		return outputFormat

	@staticmethod
	def _Selected(workspace: Workspace, args: Namespace) -> list[Database]:
		"""
		Return the databases a read command works on: one, or all with ``--all-repos``.

		:param workspace: The workspace.
		:param args:      Parsed arguments.
		:returns:         The databases.
		"""
		if getattr(args, "all_repos", False):
			return workspace.AllDatabases()

		return [workspace.ResolveRepository(Application._Repository(args))]

	@staticmethod
	def _Status(kind: Kind, value: Nullable[str]) -> Nullable[Status]:
		"""
		Convert a status given on the command line.

		:param kind:  The kind of the item.
		:param value: The status, or ``None``.
		:returns:     The status of the kind's enumeration, or ``None``.
		"""
		return None if value is None else kind.StatusType.Parse(value)

	@staticmethod
	def _Priority(value: Nullable[str]) -> Nullable[Priority]:
		"""
		Convert a priority given on the command line.

		Unlike :meth:`Priority.Parse <pyFindings.Model.Vocabulary.Parse>`, a missing value stays ``None`` - it means
		*unchanged* or *no filter*, not the default priority.

		:param value: The priority, or ``None``.
		:returns:     The priority, or ``None``.
		"""
		return None if value is None else Priority.Parse(value)

	def _WriteItems(self, items: Sequence[Item], outputFormat: OutputFormat) -> None:
		"""
		Write a list of items in an output format.

		:param items:        The items.
		:param outputFormat: The format.
		"""
		if outputFormat is OutputFormat.Table:
			table = TextTable("ID", "PRIORITY", "STATUS", "TITLE")
			for item in items:
				labels = f"  [{', '.join(item.Labels)}]" if item.Labels else ""
				table.AddRow(str(item.Id), str(item.Priority), str(item.Status), item.Title + labels)
			self.WriteResult(str(table) if len(table) > 0 else "(no items)")
		elif outputFormat is OutputFormat.Ids:
			self.WriteResult("\n".join(str(item.Id) for item in items))
		elif outputFormat is OutputFormat.JSON:
			self.WriteResult(json_dumps([item.ToDict() for item in items], indent=2, ensure_ascii=False))
		elif outputFormat is OutputFormat.YAML:
			sequence = CommentedSeq(item.YAMLNode for item in items)
			sequence.fa.set_block_style()
			self.WriteResult(YAMLFile.Dump(sequence).rstrip("\n") if items else "[]")
		else:
			self.WriteResult("\n\n".join(item.ToMarkdown() for item in items))

	# --- default, help and version -------------------------------------------------------------------------------------

	@DefaultHandler()
	@LongValuedFlag("--repo", dest="global_repo", metaName="NAME|PREFIX", optional=True, help="Repository for commands without an ID.")
	@LongValuedFlag("--dir", dest="global_dir", metaName="DIR", optional=True, help="Data directory.")
	@LongFlag("--version", dest="version", help="Print the version.")
	@LongFlag("--verbose", dest="verbose", help="Print what is written.")
	@LongFlag("--debug", dest="debug", help="Print debug messages.")
	@LongFlag("--quiet", dest="quiet", help="Print only errors and results.")
	def HandleDefault(self, args: Namespace) -> None:
		"""
		Handle program calls without a command: print the version, or the help page.

		:param args: Parsed arguments.
		"""
		if args.version:
			self.HandleVersion(args)
		else:
			self._PrintHeadline()
			self._PrintHelp()

	@CommandHandler("help", help="Show the help page of the program or of a command.")
	@StringArgument("command", "COMMAND", optional=True, help="A command.")
	def HandleHelp(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``help``: print the program's or a command's help page.

		:param args: Parsed arguments.
		"""
		if args.command is not None and args.command not in self.SubParsers:
			ex = InvalidValueError(f"Command '{args.command}' is unknown.")
			ex.add_note("See: findings help")
			raise ex

		self._PrintHelp(args.command)

	@CommandHandler("version", help="Show the version, the data format and the project's URLs.")
	def HandleVersion(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``version``.

		:param args: Parsed arguments.
		"""
		self._PrintHeadline()
		self._PrintVersion()
		self.WriteNormal(f"Data format:   v{Database.SCHEMA_VERSION_LATEST}")

	@CommandHandler("doctor", help="Check the schemas and the data directory.")
	@DirOption
	def HandleDoctor(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``doctor``: check the installation and the data directory.

		Python and the packages need no check: without them, the program doesn't start.

		:param args: Parsed arguments.
		"""
		for fileClass in (RepositoryIndex, Database, Archive):
			for fileName in fileClass.SCHEMA_FILES.values():
				if (path := getResourceFile(Resources, fileName)).is_file():
					self.WriteNormal(f"ok:     schema {path}")
				else:
					self.WriteError(f"Schema '{path}' is missing.")

		try:
			workspace = self._Workspace(args)
		except FindingsException as ex:
			self.WriteError(ex.Message)
			for note in ex.Notes:
				self.WriteErrorNote(note)
		else:
			self.WriteNormal(f"ok:     data directory {workspace.Directory}")
			self._WriteValidation(workspace, [workspace.Index])

		self.ExitOnPreviousErrors()

	# --- setup -----------------------------------------------------------------------------------------------------------

	@CommandHandler("init", help="Register a repository and create its database.")
	@RepoOptions
	@LongValuedFlag("--prefix", dest="prefix", metaName="PREFIX", help="ID prefix: 1 to 6 upper-case letters, e.g. VM.")
	@LongValuedFlag("--path", dest="path", metaName="PATH", optional=True, help="Local git working copy (default: <data dir>/../<repo>, if it exists).")
	@LongValuedFlag("--remote", dest="remote", metaName="URL", optional=True, help="Upstream URL (default: origin of the working copy).")
	def HandleInit(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``init``: register a repository.

		Without ``--repo``, the git working copy around the current directory is registered.

		:param args: Parsed arguments.
		"""
		workspace = self._Workspace(args)
		name = self._Repository(args)
		path = None if args.path is None else Path(args.path)
		if name is None:
			if (workingCopy := GitWorkingCopy.Find(Path.cwd())) is None:
				ex = InvalidValueError("No repository given: not inside a git working copy.")
				ex.add_note("Use --repo=NAME.")
				raise ex

			name = workingCopy.Name
			if path is None:
				path = workingCopy.Directory

		database = workspace.Change(lambda: workspace.Init(name, args.prefix, path, args.remote))
		self.WriteNormal(f"Registered {database.Name} as {database.Prefix}: {database.Path}")

	@CommandHandler("repos", help="List the registered repositories.")
	@DirOption
	@FormatOption((OutputFormat.Table, OutputFormat.JSON))
	def HandleRepos(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``repos``: list the repository index.

		:param args: Parsed arguments.
		"""
		repositories = self._Workspace(args).Index.Repositories
		if self._Format(args, (OutputFormat.Table, OutputFormat.JSON)) is OutputFormat.JSON:
			self.WriteResult(json_dumps({prefix: repository.ToDict() for prefix, repository in repositories.items()}, indent=2, ensure_ascii=False))
			return

		table = TextTable("PREFIX", "REPOSITORY", "PATH")
		for prefix, repository in sorted(repositories.items()):
			table.AddRow(prefix, repository.Name, "" if repository.WorkingCopy is None else str(repository.WorkingCopy))
		self.WriteResult(str(table) if len(table) > 0 else "(no repositories registered)")

	@CommandHandler("labels", help="List the declared labels and what they are for.")
	@DirOption
	@FormatOption((OutputFormat.Table, OutputFormat.JSON))
	def HandleLabels(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``labels``.

		:param args: Parsed arguments.
		"""
		labels = self._Workspace(args).Index.Labels
		if labels is None:
			labels = {}
		if self._Format(args, (OutputFormat.Table, OutputFormat.JSON)) is OutputFormat.JSON:
			self.WriteResult(json_dumps({name: label.ToDict() for name, label in labels.items()}, indent=2, ensure_ascii=False))
			return

		table = TextTable("LABEL", "DESCRIPTION")
		table.AddRows(sorted((name, label.Description) for name, label in labels.items()))
		self.WriteResult(str(table) if len(table) > 0 else "(no labels declared: any label is allowed)")

	@CommandHandler("add-label", help="Declare a label items may carry.")
	@DirOption
	@StringArgument("label", "LABEL", help="The label: lower-case words joined by '-'.")
	@LongValuedFlag("--description", dest="description", metaName="TEXT", help="What the label is for.")
	def HandleAddLabel(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-label``.

		:param args: Parsed arguments.
		"""
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Index.DeclareLabel(Label(args.label, args.description)))
		self.WriteResult(args.label)

	@CommandHandler("remove-label", help="Remove a label no item uses.")
	@DirOption
	@StringArgument("label", "LABEL", help="The label.")
	def HandleRemoveLabel(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-label``.

		:param args: Parsed arguments.
		"""
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.RemoveLabel(args.label))
		self.WriteResult(args.label)

	@CommandHandler("path", help="Print the database file of a repository.")
	@RepoOptions
	def HandlePath(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``path``: print the selected repository's database file.

		:param args: Parsed arguments.
		"""
		self.WriteResult(str(self._Workspace(args).ResolveRepository(self._Repository(args)).Path))

	def _WriteValidation(self, workspace: Workspace, files: Iterable[YAMLFile]) -> None:
		"""
		Validate files and write one line per valid file and one error per problem.

		:param workspace: The workspace.
		:param files:     The files to validate.
		"""
		for file in files:
			with WarningCollector() as problems:
				workspace.Validate(file)

			if len(problems) == 0:
				self.WriteNormal(f"ok:     {file.Path}")
			for problem in problems:
				self.WriteError(str(problem))
				for note in getattr(problem, "__notes__", ()):
					self.WriteErrorNote(note)

	@CommandHandler("validate", help="Check schemas and integrity.", aliases=["verify"])
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="Check every registered repository.")
	def HandleValidate(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``validate``: check the index and one or all databases and archives.

		:param args: Parsed arguments.
		"""
		workspace = self._Workspace(args)
		files: list[YAMLFile] = [workspace.Index] if workspace.Index.Path.exists() else []
		for database in self._Selected(workspace, args):
			files.append(database)
			if workspace.ArchivePath(database.Name).exists():
				files.append(workspace.GetArchive(database))

		self._WriteValidation(workspace, files)
		self.ExitOnPreviousErrors()

	# --- create ----------------------------------------------------------------------------------------------------------

	def _Add(self, args: Namespace, kind: Kind, proposals: Nullable[Sequence[str]] = None, targets: Nullable[Sequence[str]] = None) -> None:
		"""
		Create an item from the ``add-*`` options and write its ID.

		:param args:      Parsed arguments.
		:param kind:      Kind of the new item.
		:param proposals: Optional, proposal titles (questions only).
		:param targets:   Optional, repositories a rollout applies to (rollouts only).
		"""
		workspace = self._Workspace(args)
		description = self._Text(args, "description")
		status = self._Status(kind, args.status)
		priority = self._Priority(args.priority)
		relatedIds = [ItemId.Parse(relatedId) for relatedId in args.related_ids or ()]

		item = workspace.Change(lambda: workspace.AddItem(
			workspace.ResolveRepository(self._Repository(args)), kind, args.title,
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
		self.WriteResult(str(item.Id))

	@CommandHandler("add-finding", help="Record a finding: a bug, risk or smell you observed.")
	@ItemOptions
	def HandleAddFinding(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-finding``.

		:param args: Parsed arguments.
		"""
		self._Add(args, Kind.Finding)

	@CommandHandler("add-todo", help="Record a todo: work somebody committed to do.")
	@ItemOptions
	def HandleAddTodo(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-todo``.

		:param args: Parsed arguments.
		"""
		self._Add(args, Kind.Todo)

	@CommandHandler("add-question", help="Record a question for a human.")
	@ItemOptions
	@LongValuedFlagList("--proposal", dest="proposals", metaName="TITLE", help="Proposal title (labels A, B, ...); repeat for more.")
	def HandleAddQuestion(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-question``, optionally with proposals.

		:param args: Parsed arguments.
		"""
		self._Add(args, Kind.Question, args.proposals)

	@CommandHandler("add-rollout", help="Record a rollout: a change applied to several repositories.")
	@ItemOptions
	@LongValuedFlagList("--target", dest="targets", metaName="PREFIX", help="Repository the rollout applies to; repeat for more.")
	def HandleAddRollout(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-rollout``, optionally with its repositories.

		:param args: Parsed arguments.
		"""
		self._Add(args, Kind.Rollout, targets=args.targets)

	# --- read ------------------------------------------------------------------------------------------------------------

	def _List(self, args: Namespace, kinds: tuple[Kind, ...]) -> None:
		"""
		Write the items matching the list filters.

		:param args:  Parsed arguments.
		:param kinds: The kinds to list.
		"""
		knownStatuses = {str(status) for statusType in (FindingStatus, TodoStatus, QuestionStatus) for status in statusType}
		for status in args.statuses or ():
			if status not in knownStatuses:
				ex = InvalidValueError(f"'{status}' is not a status.")
				ex.add_note(f"Allowed values: {', '.join(sorted(knownStatuses))}.")
				raise ex

		priorities = {Priority.Parse(priority) for priority in args.priorities or ()}
		minimumPriority = self._Priority(args.min_priority)
		pipelineResults = {PipelineResult.Parse(result) for result in args.pipeline_results or ()}
		pipelineActions = {NextAction.Parse(action) for action in args.pipeline_actions or ()}
		outputFormat = self._Format(args, tuple(OutputFormat))

		def matches(item: Item) -> bool:
			"""
			Nested function checking an item against the filters.

			:param item: The item.
			:returns:    ``True``, if the item passes every filter.
			"""
			if args.statuses:
				if str(item.Status) not in args.statuses:
					return False
			elif not args.all and item.IsClosed:
				return False

			if priorities and item.Priority not in priorities:
				return False
			elif minimumPriority is not None and item.Priority.Rank < minimumPriority.Rank:
				return False
			elif args.labels and not set(args.labels) <= set(item.Labels):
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

		workspace = self._Workspace(args)
		items = [item for database in self._Selected(workspace, args) for item in database.Items(kinds) if matches(item)]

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

		self._WriteItems(items, outputFormat)

	@CommandHandler("list", help="List open findings, todos and questions.")
	@ListOptions
	@LongValuedFlagList("--kind", dest="kinds", metaName="KIND", help="finding, todo or question; repeat for more.")
	def HandleList(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``list``: items of all or the selected kinds.

		:param args: Parsed arguments.
		"""
		kinds = tuple(Kind(str(Kind.Parse(kind))) for kind in args.kinds) if args.kinds else tuple(Kind)
		self._List(args, kinds)

	@CommandHandler("list-findings", help="List open findings.")
	@ListOptions
	def HandleListFindings(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-findings``.

		:param args: Parsed arguments.
		"""
		self._List(args, (Kind.Finding, ))

	@CommandHandler("list-todos", help="List open todos.")
	@ListOptions
	def HandleListTodos(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-todos``.

		:param args: Parsed arguments.
		"""
		self._List(args, (Kind.Todo, ))

	@CommandHandler("list-questions", help="List open questions.")
	@ListOptions
	def HandleListQuestions(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``list-questions``.

		:param args: Parsed arguments.
		"""
		self._List(args, (Kind.Question, ))

	@CommandHandler("show", help="Show items; for an unknown ID, what renumbering did to it.")
	@DirOption
	@StringListArgument("ids", "ID", help="Item IDs.")
	@FormatOption((OutputFormat.YAML, OutputFormat.JSON, OutputFormat.Markdown))
	def HandleShow(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``show``. An ID that renumbering archived is shown from the archive.

		:param args: Parsed arguments.
		"""
		outputFormat = self._Format(args, (OutputFormat.YAML, OutputFormat.JSON, OutputFormat.Markdown))
		workspace = self._Workspace(args)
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

		self._WriteItems(items, outputFormat)

	@CommandHandler("open-questions", help="Open questions as Markdown, ready to present.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongValuedFlag("--not-asked-since", dest="not_asked_since", metaName="30m|12h|2d|ISO", optional=True, help="Only questions not presented since then.")
	@LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher.")
	@FormatOption((OutputFormat.Markdown, OutputFormat.Table, OutputFormat.Ids, OutputFormat.JSON, OutputFormat.YAML))
	def HandleOpenQuestions(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``open-questions``.

		Highest priority first; within a priority, never asked and longest unasked first.

		:param args: Parsed arguments.
		"""
		outputFormat = self._Format(args, (OutputFormat.Markdown, OutputFormat.Table, OutputFormat.Ids, OutputFormat.JSON, OutputFormat.YAML))
		cutoff = None if args.not_asked_since is None else self._ParseCutoff(args.not_asked_since)
		minimumPriority = self._Priority(args.min_priority)
		workspace = self._Workspace(args)

		questions: list[Question] = []
		for database in self._Selected(workspace, args):
			for item in database.Items((Kind.Question, )):
				assert isinstance(item, Question)
				if item.Status is not QuestionStatus.Open:
					continue
				elif cutoff is not None and item.LastAskedAt is not None and item.LastAskedAt >= cutoff:
					continue
				elif minimumPriority is not None and item.Priority.Rank < minimumPriority.Rank:
					continue

				questions.append(item)

		questions.sort(key=lambda question: (-question.Priority.Rank, "" if question.LastAskedAt is None else question.LastAskedAt, question.Id.SortKey))
		self._WriteItems(questions, outputFormat)

	@CommandHandler("pipelines", help="List investigated CI runs of open findings and todos.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongFlag("--all", dest="all", help="Include closed items.")
	@LongValuedFlagList("--result", dest="results", metaName="RESULT", help="Only this result; repeat for more.")
	@LongValuedFlagList("--next-action", dest="next_actions", metaName="ACTION", help="Only this next action; repeat for more.")
	@FormatOption((OutputFormat.Table, OutputFormat.JSON, OutputFormat.YAML))
	def HandlePipelines(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``pipelines``: one row per pipeline run, most recently checked first.

		:param args: Parsed arguments.
		"""
		outputFormat = self._Format(args, (OutputFormat.Table, OutputFormat.JSON, OutputFormat.YAML))
		results = {PipelineResult.Parse(result) for result in args.results or ()}
		nextActions = {NextAction.Parse(action) for action in args.next_actions or ()}
		workspace = self._Workspace(args)

		rows: list[dict[str, Any]] = []
		for database in self._Selected(workspace, args):
			for item in database.Items((Kind.Finding, Kind.Todo)):
				assert isinstance(item, WorkItem)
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

	@CommandHandler("stats", help="Count items per kind and status.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@FormatOption((OutputFormat.Table, OutputFormat.JSON))
	def HandleStats(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``stats``: a summary per repository.

		:param args: Parsed arguments.
		"""
		outputFormat = self._Format(args, (OutputFormat.Table, OutputFormat.JSON))
		statistics = [database.Statistics() for database in self._Selected(self._Workspace(args), args)]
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

	# --- change ----------------------------------------------------------------------------------------------------------

	@CommandHandler("update", help="Change an item; only given values change.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	@TextOptions("answer", "New answer (questions)")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="New priority.")
	@LongValuedFlag("--effort", dest="effort", metaName="|".join(Effort), optional=True, help="New effort estimate.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="New status.")
	@LongValuedFlagList("--add-label", dest="add_labels", metaName="LABEL", help="Add a label.")
	@LongValuedFlagList("--remove-label", dest="remove_labels", metaName="LABEL", help="Remove a label.")
	@LongValuedFlagList("--add-location", dest="add_locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", help="Add a code location; pinned to the checked-out commit.")
	@LongValuedFlagList("--remove-location", dest="remove_locations", metaName="PATH[:LINE[-LINE]][@COMMIT]", help="Remove a code location; without a commit, with any commit.")
	@LongValuedFlagList("--add-related-id", dest="add_related_ids", metaName="ID", help="Relate to an item (both ways).")
	@LongValuedFlagList("--remove-related-id", dest="remove_related_ids", metaName="ID", help="Remove a relation (both ways).")
	@LongValuedFlagList("--add-issue", dest="add_issues", metaName="REF", help="Add an issue reference.")
	@LongValuedFlagList("--remove-issue", dest="remove_issues", metaName="REF", help="Remove an issue reference.")
	@LongValuedFlagList("--add-pr", dest="add_prs", metaName="REF", help="Add a pull request reference.")
	@LongValuedFlagList("--remove-pr", dest="remove_prs", metaName="REF", help="Remove a pull request reference.")
	def HandleUpdate(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``update``.

		:param args: Parsed arguments.
		"""
		keys = {"labels": "labels", "locations": "locations", "related_ids": "related-ids", "issues": "related-issues", "prs": "related-pullrequests"}
		add = {key: getattr(args, f"add_{dest}") for dest, key in keys.items() if getattr(args, f"add_{dest}")}
		remove = {key: getattr(args, f"remove_{dest}") for dest, key in keys.items() if getattr(args, f"remove_{dest}")}
		for relatedId in (*add.get("related-ids", ()), *remove.get("related-ids", ())):
			ItemId.Parse(relatedId)

		itemId = ItemId.Parse(args.id)
		description = self._Text(args, "description")
		answer = self._Text(args, "answer")
		priority = self._Priority(args.priority)
		workspace = self._Workspace(args)

		workspace.Change(lambda: workspace.Update(
			itemId, title=args.title, description=description, priority=priority,
			status=self._Status(workspace.Locate(itemId).KIND, args.status), answer=answer, effort=Effort.Parse(args.effort),
			add=add, remove=remove,
		))
		self.WriteResult(str(itemId))

	@CommandHandler("set-status", help="Set an item's status.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@StringArgument("status", "STATUS", help="The new status.")
	def HandleSetStatus(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``set-status``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Update(itemId, status=self._Status(workspace.Locate(itemId).KIND, args.status)))
		self.WriteResult(f"{itemId} {args.status}")

	@CommandHandler("close", help="Close items: findings -> resolved, todos -> done, questions -> obsolete.")
	@DirOption
	@StringListArgument("ids", "ID", help="The items.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="A different closed status, e.g. wont-fix.")
	def HandleClose(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``close``: close one or more items.

		:param args: Parsed arguments.
		"""
		itemIds = [ItemId.Parse(value) for value in args.ids]
		workspace = self._Workspace(args)
		statuses = workspace.Change(lambda: [
			workspace.Close(itemId, self._Status(workspace.Locate(itemId).KIND, args.status)) for itemId in itemIds
		])
		self.WriteResult("\n".join(f"{itemId} {status}" for itemId, status in zip(itemIds, statuses)))

	@CommandHandler("link", help="Relate two items (both ways, also across repositories).")
	@DirOption
	@StringArgument("first", "ID1", help="An item.")
	@StringArgument("second", "ID2", help="Another item.")
	def HandleLink(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``link``.

		:param args: Parsed arguments.
		"""
		first = ItemId.Parse(args.first)
		second = ItemId.Parse(args.second)
		if first == second:
			raise InvalidValueError("An item can't relate to itself.")

		workspace = self._Workspace(args)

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
	def HandleUnlink(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``unlink``.

		:param args: Parsed arguments.
		"""
		first = ItemId.Parse(args.first)
		second = ItemId.Parse(args.second)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Update(first, remove={"related-ids": [str(second)]}))
		self.WriteNormal(f"Unlinked {first} <-> {second}")

	@CommandHandler("promote", help="Create a todo for a finding; both get linked.")
	@DirOption
	@StringArgument("id", "ID", help="The finding.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="Title of the todo (default: the finding's).")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="Priority of the todo (default: the finding's).")
	def HandlePromote(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``promote``: create a linked todo and write its ID.

		:param args: Parsed arguments.
		"""
		findingId = ItemId.Parse(args.id)
		priority = self._Priority(args.priority)
		workspace = self._Workspace(args)
		todo = workspace.Change(lambda: workspace.Promote(findingId, args.title, priority))
		self.WriteResult(str(todo.Id))

	@CommandHandler("delete", help="Delete an item and references to it; prefer 'close'.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	def HandleDelete(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``delete``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Delete(itemId))
		self.WriteNormal(f"Deleted {itemId}; its number isn't given out again.")

	@CommandHandler("renumber", help="Archive closed items and renumber the open ones of a repository from 1.")
	@DirOption
	@StringArgument("prefix", "PREFIX", help="The repository's prefix.")
	@LongFlag("--dry-run", dest="dry_run", help="Only show the mapping and the files that would change.")
	def HandleRenumber(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``renumber``: write the mapping, the archived IDs and the changed files.

		:param args: Parsed arguments.
		"""
		workspace = self._Workspace(args)
		if args.dry_run:
			result = workspace.Renumber(args.prefix, dryRun=True)
		else:
			result = workspace.Change(lambda: workspace.Renumber(args.prefix))

		would = "would " if args.dry_run else ""
		self.WriteNormal(f"{would}archive {len(result.Archived)} closed items: {', '.join(result.Archived) or '-'}")
		self.WriteNormal(f"{would}renumber {len(result.Mapping)} items:")
		for oldId, newId in result.Mapping.items():
			self.WriteNormal(f"{oldId} -> {newId}", indent=1)
		self.WriteNormal(f"{would}change {len(result.Files)} files:")
		for path in result.Files:
			self.WriteNormal(str(path), indent=1)

	# --- questions -------------------------------------------------------------------------------------------------------

	@CommandHandler("add-proposal", help="Add a proposal to a question; prints its label.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title.")
	@TextOptions("description", "Consequences, effort, risks")
	def HandleAddProposal(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		description = self._Text(args, "description")
		workspace = self._Workspace(args)
		label = workspace.Change(lambda: workspace.AddProposal(questionId, args.title, description))
		self.WriteResult(f"{questionId} {label}")

	@CommandHandler("update-proposal", help="Change a proposal.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	def HandleUpdateProposal(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		description = self._Text(args, "description")
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.UpdateProposal(questionId, args.label, args.title, description))
		self.WriteResult(f"{questionId} {args.label}")

	@CommandHandler("withdraw-proposal", help="Withdraw a proposal; its label is not reused.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	def HandleWithdrawProposal(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``withdraw-proposal``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.WithdrawProposal(questionId, args.label))
		self.WriteNormal(f"Withdrew proposal {args.label} of {questionId}.")

	@CommandHandler("recommend", help="Recommend a proposal and say why.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@StringArgument("label", "LABEL", help="The recommended proposal.")
	@TextOptions("reason", "Why this proposal")
	def HandleRecommend(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``recommend``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		reason = self._Text(args, "reason")
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Recommend(questionId, args.label, reason))
		self.WriteNormal(f"{questionId} recommends {args.label}.")

	@CommandHandler("answer", help="Record the answer to a question.")
	@DirOption
	@StringArgument("id", "QUESTION-ID", help="The question.")
	@LongValuedFlag("--choose", dest="choose", metaName="LABEL", optional=True, help="The chosen proposal.")
	@TextOptions("answer", "The answer")
	@LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="Who answered (default: human).")
	def HandleAnswer(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``answer``.

		:param args: Parsed arguments.
		"""
		questionId = ItemId.Parse(args.id)
		answer = self._Text(args, "answer")
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.Answer(questionId, args.choose, answer, "human" if args.by is None else args.by))
		self.WriteNormal(f"{questionId} answered.")

	@CommandHandler("mark-asked", help="Record that questions were presented.")
	@DirOption
	@StringListArgument("ids", "QUESTION-ID", help="The questions.")
	def HandleMarkAsked(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``mark-asked``: set ``last-asked-at`` and increase ``ask-count``.

		:param args: Parsed arguments.
		"""
		questionIds = [ItemId.Parse(value) for value in args.ids]
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.MarkAsked(questionIds))
		self.WriteResult(" ".join(str(questionId) for questionId in questionIds))

	# --- pipelines -------------------------------------------------------------------------------------------------------

	@CommandHandler("add-pipeline", help="Record an investigated CI run for a finding or todo.")
	@PipelineOptions
	def HandleAddPipeline(self, args: Namespace) -> None:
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
		comment = self._Text(args, "comment")
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.AddPipeline(itemId, args.url, result, nextAction, comment))
		self.WriteResult(str(itemId))

	@CommandHandler("update-pipeline", help="Update a recorded CI run.")
	@PipelineOptions
	def HandleUpdatePipeline(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-pipeline``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		result = PipelineResult.Parse(args.result)
		nextAction = NextAction.Parse(args.next_action)
		comment = self._Text(args, "comment")
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.UpdatePipeline(itemId, args.url, result, nextAction, comment))
		self.WriteResult(str(itemId))

	@CommandHandler("remove-pipeline", help="Remove a recorded CI run.")
	@DirOption
	@StringArgument("id", "ID", help="The finding or todo.")
	@LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run.")
	def HandleRemovePipeline(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-pipeline``.

		:param args: Parsed arguments.
		"""
		itemId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.RemovePipeline(itemId, args.url))
		self.WriteResult(str(itemId))

	# --- rollouts ------------------------------------------------------------------------------------------------------

	@CommandHandler("rollouts", help="List open rollouts with their progress.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongFlag("--all", dest="all", help="Include finished rollouts.")
	@FormatOption((OutputFormat.Table, OutputFormat.Ids, OutputFormat.JSON, OutputFormat.YAML, OutputFormat.Markdown))
	def HandleRollouts(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``rollouts``: one row per rollout with its progress.

		:param args: Parsed arguments.
		"""
		outputFormat = self._Format(args, (OutputFormat.Table, OutputFormat.Ids, OutputFormat.JSON, OutputFormat.YAML, OutputFormat.Markdown))
		workspace = self._Workspace(args)
		rollouts: list[Rollout] = []
		for database in self._Selected(workspace, args):
			for item in database.Items((Kind.Rollout, )):
				assert isinstance(item, Rollout)
				if args.all or not item.IsClosed:
					rollouts.append(item)
		rollouts.sort(key=lambda rollout: (-rollout.Priority.Rank, rollout.Id.SortKey))

		if outputFormat is not OutputFormat.Table:
			self._WriteItems(rollouts, outputFormat)
			return

		table = TextTable("ID", "STATUS", "MERGED", "PENDING", "TITLE")
		for rollout in rollouts:
			merged, total = rollout.Progress
			pending = ", ".join(prefix for prefix, target in rollout.Targets.items() if target.State is not RolloutState.PullRequestMerged)
			table.AddRow(str(rollout.Id), str(rollout.Status), f"{merged}/{total}", pending or "-", rollout.Title)
		self.WriteResult(str(table) if len(table) > 0 else "(no rollouts)")

	@CommandHandler("add-target", help="Add repositories to a rollout.")
	@DirOption
	@StringArgument("id", "ROLLOUT-ID", help="The rollout.")
	@StringListArgument("prefixes", "PREFIX", help="Prefixes of the repositories.")
	def HandleAddTarget(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-target``.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
		workspace.Change(lambda: workspace.AddTargets(rolloutId, args.prefixes))
		self.WriteResult(f"{rolloutId} {' '.join(args.prefixes)}")

	@CommandHandler("remove-target", help="Remove a repository from a rollout.")
	@DirOption
	@StringArgument("id", "ROLLOUT-ID", help="The rollout.")
	@StringArgument("prefix", "PREFIX", help="Prefix of the repository.")
	def HandleRemoveTarget(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-target``.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		workspace = self._Workspace(args)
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
	def HandleUpdateTarget(self, args: Namespace) -> None:
		"""
		Handle program calls with command ``update-target``; writes the rollout's status and progress.

		:param args: Parsed arguments.
		"""
		rolloutId = ItemId.Parse(args.id)
		state = None if args.state is None else RolloutState.Parse(args.state)
		result = PipelineResult.Parse(args.result)
		nextAction = NextAction.Parse(args.next_action)
		comment = self._Text(args, "comment")
		workspace = self._Workspace(args)
		rollout = workspace.Change(lambda: workspace.UpdateTarget(
			rolloutId, args.prefix, state, args.branch, args.pull_request, comment, args.pipeline, result, nextAction
		))
		merged, total = rollout.Progress
		self.WriteResult(f"{rolloutId} {rollout.Status} {merged}/{total}")

	@staticmethod
	def _ParseCutoff(value: str) -> str:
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


@export
def main() -> NoReturn:
	"""
	Entrypoint to start program execution.

	This function should be called either from:

	* ``if __name__ == "__main__":`` or
	* the ``findings`` console script, which ``setup.py`` registers.

	An error of pyFindings is written with its notes and exits with ``1``; a usage error exits with ``2``; any other
	exception is a bug and is printed with its traceback.
	"""
	program = Application()
	program.Configure(
		verbose=("--verbose" in sys_argv),
		debug=("--debug" in sys_argv),
		quiet=("--quiet" in sys_argv),
	)
	try:
		program.Run()
	except FindingsException as ex:
		program.WriteError(ex.Message)
		for note in ex.Notes:
			program.WriteErrorNote(note)
		program.Exit(1)
	except ArgumentError as ex:
		program.WriteError(str(ex))
		program.WriteErrorNote("See: findings help")
		program.Exit(2)
	except NotImplementedError as ex:
		program.PrintNotImplementedError(ex)
	except Exception as ex:
		program.PrintException(ex)

	program.Exit()
