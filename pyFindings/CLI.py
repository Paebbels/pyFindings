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
"""
The ``findings`` command line interface, built with :mod:`pyTooling.Attributes.ArgParse`.
"""
from argparse  import ArgumentError, Namespace, RawDescriptionHelpFormatter
from datetime  import datetime, timedelta, timezone
from importlib import metadata
from pathlib   import Path
import sys
from typing    import Any, Callable, Mapping, Sequence

from pyTooling.Attributes.ArgParse            import ArgParseHelperMixin, CommandHandler, DefaultHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument, StringListArgument
from pyTooling.Attributes.ArgParse.Flag       import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Common                         import getResourceFile
from pyTooling.Decorators                     import export, readonly

from pyFindings            import FindingsError, Resources, __version__
from pyFindings.ArgParse   import LongValuedFlagList
from pyFindings.Formatting import ITEM_FORMATS, FormatItems, FormatPipelines, FormatRepositories, FormatStats
from pyFindings.Model      import IsClosed, ItemId, Kind, PriorityRank, PRIORITIES, CheckChoice
from pyFindings.Storage    import ToPlain
from pyFindings.Database   import Archive, Database, RepositoryIndex
from pyFindings.Workspace  import Workspace

Handler =   Callable[..., Any]            #: A command handler method.
Decorator = Callable[[Handler], Handler]  #: A decorator of command handler methods.


_EPILOG = """\
IDs: VM23 is a finding or todo of the repository with prefix VM (one shared counter), VM-Q15 a question.
Commands with an ID find the database from its prefix. Other commands use --repo=NAME|PREFIX, $FINDINGS_REPO,
or the git working copy around the current directory.
Data directory: --dir, $FINDINGS_DIR, or the nearest .findings folder in the current directory or its parents.
Markdown text: --description-file=- (also --answer-file, --reason-file, --comment-file) reads stdin.
'findings help COMMAND' shows a command's options.
"""


# --- reusable option groups ------------------------------------------------------------------------------------------
# Each helper creates new attribute instances, so every handler method gets its own.

def _Compose(*decorators: Decorator) -> Decorator:
	"""
	Combine several decorators into one.

	:param decorators: The decorators, outermost first.
	:returns:          A decorator applying all of them.
	"""
	def decorate(func: Handler) -> Handler:
		for decorator in reversed(decorators):
			func = decorator(func)
		return func
	return decorate


def DirOption(func: Handler) -> Handler:
	"""Add ``--dir``: the data directory."""
	return LongValuedFlag("--dir", dest="dir", metaName="DIR", optional=True, help="Data directory (default: $FINDINGS_DIR or the nearest .findings folder).")(func)


def RepoOptions(func: Handler) -> Handler:
	"""Add ``--repo`` and ``--dir``."""
	return _Compose(
		LongValuedFlag("--repo", dest="repo", metaName="NAME|PREFIX", optional=True, help="Repository (default: $FINDINGS_REPO or the git working copy around the current directory)."),
		DirOption,
	)(func)


def TextOptions(name: str, help: str) -> Decorator:
	"""
	Create a decorator adding ``--<name>=TEXT`` and ``--<name>-file=FILE``.

	:param name: Option name, e.g. ``description``.
	:param help: What the text is.
	:returns:    The decorator.
	"""
	dest = name.replace("-", "_")
	return _Compose(
		LongValuedFlag(f"--{name}", dest=dest, metaName="MARKDOWN", optional=True, help=f"{help} (Markdown)."),
		LongValuedFlag(f"--{name}-file", dest=f"{dest}_file", metaName="FILE", optional=True, help=f"Read the {name} from a file; '-' reads stdin."),
	)


def FormatOption(choices: tuple[str, ...], default: str) -> Decorator:
	"""
	Create a decorator adding ``--format``.

	:param choices: The formats.
	:param default: The default format.
	:returns:       The decorator.
	"""
	return LongValuedFlag("--format", dest="format", metaName="|".join(choices), optional=True, help=f"Output format (default: {default}).")


def ItemOptions(func: Handler) -> Handler:
	"""Add the options of the ``add-*`` commands."""
	return _Compose(
		RepoOptions,
		LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title."),
		TextOptions("description", "Description"),
		LongValuedFlag("--priority", dest="priority", metaName="|".join(PRIORITIES), optional=True, help="Priority (default: medium)."),
		LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="Initial status (default: open)."),
		LongValuedFlagList("--label", dest="labels", metaName="LABEL", help="Label; repeat for more."),
		LongValuedFlagList("--location", dest="locations", metaName="PATH[:LINE]", help="Code location; repeat for more."),
		LongValuedFlagList("--related-id", dest="related_ids", metaName="ID", help="Related item, also of another repository; repeat for more."),
		LongValuedFlagList("--issue", dest="issues", metaName="REF", help="Related issue ('#12', 'owner/repo#12' or URL); repeat for more."),
		LongValuedFlagList("--pr", dest="pull_requests", metaName="REF", help="Related pull request; repeat for more."),
		LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="created-by (default: claude inside Claude Code, else $USER)."),
	)(func)


def ListOptions(func: Handler) -> Handler:
	"""Add the filters of the ``list*`` commands."""
	return _Compose(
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
		FormatOption(ITEM_FORMATS, "table"),
	)(func)


def PipelineOptions(func: Handler) -> Handler:
	"""Add the options of ``add-pipeline`` and ``update-pipeline``."""
	return _Compose(
		DirOption,
		StringArgument("id", "ID", help="The finding or todo."),
		LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run or job; identifies the entry."),
		LongValuedFlag("--result", dest="result", metaName="RESULT", optional=True, help="pending, running, success, failure, cancelled, skipped or timed-out."),
		LongValuedFlag("--next-action", dest="next_action", metaName="ACTION", optional=True, help="retry, fix, wait-for-release or none."),
		TextOptions("comment", "What was found"),
	)(func)


@export
class Application(ArgParseHelperMixin):
	"""
	The ``findings`` program: one handler method per command.

	Writing commands hold the data directory's lock, change the files in memory and commit them; a commit validates
	every changed file first and writes nothing if one would be invalid.
	"""
	_exitCode: int  #: Exit code of the last command.

	def __init__(self) -> None:
		"""Initializes the program and its argument parser."""
		super().__init__(
			prog="findings",
			description="Per-repository database of findings, todos and questions.",
			epilog=_EPILOG,
			formatter_class=RawDescriptionHelpFormatter,
		)
		self._exitCode = 0

	@readonly
	def ExitCode(self) -> int:
		"""
		Read-only property to access the exit code of the last command.

		:returns: 0 for success, 1 for failed checks.
		"""
		return self._exitCode

	def Main(self, argv: list[str] | None = None) -> int:
		"""
		Parse the arguments and run the command.

		:param argv: Optional, the arguments. Default: ``sys.argv[1:]``.
		:returns:    Exit code: 0 success, 1 error or failed check, 2 usage error.
		"""
		try:
			args = self.MainParser.parse_args(argv)
			self._RouteToHandler(args)
		except FindingsError as ex:
			print(f"findings: error: {ex}", file=sys.stderr)
			for note in getattr(ex, "__notes__", ()):
				print(f"  {note}", file=sys.stderr)
			return 1
		except ArgumentError as ex:
			print(f"findings: error: {ex}", file=sys.stderr)
			return 2
		return self._exitCode

	# --- helpers -------------------------------------------------------------------------------------------------------

	@staticmethod
	def _Workspace(args: Namespace) -> Workspace:
		"""
		Open the data directory selected by the arguments.

		:param args: Parsed arguments.
		:returns:    The workspace.
		"""
		directory = getattr(args, "dir", None) or getattr(args, "global_dir", None)
		return Workspace(Workspace.FindDataDirectory(directory))

	@staticmethod
	def _Repository(args: Namespace) -> str | None:
		"""
		Return the repository selected by the arguments.

		:param args: Parsed arguments.
		:returns:    Name or prefix, or ``None`` for the default.
		"""
		return getattr(args, "repo", None) or getattr(args, "global_repo", None)

	@staticmethod
	def _Text(args: Namespace, name: str) -> str | None:
		"""
		Read a text option: ``--<name>=TEXT`` or ``--<name>-file=FILE`` (``-`` reads stdin).

		:param args: Parsed arguments.
		:param name: Option name, e.g. ``description``.
		:returns:    The text, or ``None`` if neither option is given.
		"""
		dest = name.replace("-", "_")
		if (file := getattr(args, f"{dest}_file", None)) is not None:
			return sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
		return getattr(args, dest, None)

	@staticmethod
	def _Write(workspace: Workspace, action: Callable[[], Any]) -> Any:
		"""
		Run a change under the lock and commit it.

		:param workspace: The workspace.
		:param action:    The change.
		:returns:         The action's result.
		"""
		with workspace.Lock():
			result = action()
			workspace.Commit()
		return result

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

	# --- default and help ------------------------------------------------------------------------------------------------

	@DefaultHandler()
	@LongValuedFlag("--repo", dest="global_repo", metaName="NAME|PREFIX", optional=True, help="Repository for commands without an ID.")
	@LongValuedFlag("--dir", dest="global_dir", metaName="DIR", optional=True, help="Data directory.")
	@LongFlag("--version", dest="version", help="Print the version.")
	def HandleDefault(self, args: Namespace) -> None:
		"""Print the version, or the help page when no command is given."""
		if args.version:
			print(f"findings {__version__} (file format {Database.SCHEMA_VERSION_LATEST})")
		else:
			self.MainParser.print_help()

	@CommandHandler("help", help="Show the help page of the program or of a command.")
	@StringArgument("command", "COMMAND", optional=True, help="A command.")
	def HandleHelp(self, args: Namespace) -> None:
		"""Print the help page of the program or of one command."""
		if args.command is None:
			self.MainParser.print_help()
		elif (parser := self.SubParsers.get(args.command)) is not None:
			parser.print_help()
		else:
			raise FindingsError(f"Unknown command '{args.command}'.")

	@CommandHandler("doctor", help="Check Python, packages, data directory and schemas.")
	@DirOption
	def HandleDoctor(self, args: Namespace) -> None:
		"""Check the environment and report each finding on one line."""
		problems = 0

		def report(ok: bool, text: str) -> None:
			nonlocal problems
			problems += 0 if ok else 1
			print(f"{'ok  ' if ok else 'FAIL'}  {text}")

		version = sys.version_info
		report(version >= (3, 15), f"Python {version.major}.{version.minor}.{version.micro} (needs 3.15 or newer)")
		for package in ("pyTooling", "ruamel.yaml", "jsonschema"):
			try:
				report(True, f"{package} {metadata.version(package)}")
			except metadata.PackageNotFoundError:
				report(False, f"{package} is not installed")
		for fileClass in (RepositoryIndex, Database, Archive):
			for fileName in fileClass.SCHEMA_FILES.values():
				path = getResourceFile(Resources, fileName)
				report(path.is_file(), f"schema {path}")
		try:
			workspace = self._Workspace(args)
			report(True, f"data directory {workspace.Directory}")
			report(not workspace.ValidateIndex(), f"{workspace.Index.Path.name}: {len(workspace.Index.Repositories)} repositories")
		except FindingsError as ex:
			report(False, str(ex))
		self._exitCode = 1 if problems else 0

	# --- setup -----------------------------------------------------------------------------------------------------------

	@CommandHandler("init", help="Register a repository and create its database.")
	@RepoOptions
	@LongValuedFlag("--prefix", dest="prefix", metaName="PREFIX", help="ID prefix: 1 to 6 upper-case letters, e.g. VM.")
	@LongValuedFlag("--path", dest="path", metaName="PATH", optional=True, help="Local git working copy (default: <data dir>/../<repo>, if it exists).")
	@LongValuedFlag("--remote", dest="remote", metaName="URL", optional=True, help="Upstream URL (default: origin of the working copy).")
	def HandleInit(self, args: Namespace) -> None:
		"""Register a repository. Without ``--repo``, the git working copy around the current directory is used."""
		from pyFindings.Workspace import FindGitWorkingCopy

		workspace = self._Workspace(args)
		name = self._Repository(args)
		path = args.path
		if name is None:
			if (top := FindGitWorkingCopy(Path.cwd())) is None:
				raise FindingsError("Not inside a git working copy - use --repo=NAME.")
			name = top.name
			path = path or str(top)
		database = self._Write(workspace, lambda: workspace.Init(name, args.prefix, path, args.remote))
		print(f"registered {database.Name} as {database.Prefix}: {database.Path}")

	@CommandHandler("repos", help="List the registered repositories.")
	@DirOption
	@FormatOption(("table", "json"), "table")
	def HandleRepos(self, args: Namespace) -> None:
		"""Print the repository index."""
		print(FormatRepositories(self._Workspace(args).Index.Repositories, args.format or "table"))

	@CommandHandler("path", help="Print the database file of a repository.")
	@RepoOptions
	def HandlePath(self, args: Namespace) -> None:
		"""Print the path of the selected repository's database."""
		print(self._Workspace(args).ResolveRepository(self._Repository(args)).Path)

	@CommandHandler("validate", help="Check schemas and integrity.", aliases=["verify"])
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="Check every registered repository.")
	def HandleValidate(self, args: Namespace) -> None:
		"""Validate the index and one or all databases and archives; exit code 1 if anything is invalid."""
		workspace = self._Workspace(args)
		failed = False

		def report(path: Path, messages: list[str]) -> None:
			nonlocal failed
			if messages:
				failed = True
				print(f"INVALID: {path}")
				for message in messages:
					print(f"  {message}")
			else:
				print(f"ok: {path}")

		if workspace.Index.Path.exists():
			report(workspace.Index.Path, workspace.ValidateIndex())
		for database in self._Selected(workspace, args):
			report(database.Path, workspace.ValidateDatabase(database))
			if workspace.ArchivePath(database.Name).exists():
				archive = workspace.GetArchive(database)
				report(archive.Path, workspace.ValidateArchive(archive))
		self._exitCode = 1 if failed else 0

	# --- create ----------------------------------------------------------------------------------------------------------

	def _Add(self, args: Namespace, kind: Kind, proposals: Sequence[str] = ()) -> None:
		"""
		Create an item from the ``add-*`` options and print its ID.

		:param args:      Parsed arguments.
		:param kind:      Kind of the new item.
		:param proposals: Optional, proposal titles (questions only).
		"""
		workspace = self._Workspace(args)
		description = self._Text(args, "description")

		def add() -> str:
			database = workspace.ResolveRepository(self._Repository(args))
			return workspace.AddItem(
				database, kind, args.title,
				status=args.status or "open",
				priority=args.priority or "medium",
				labels=args.labels or [],
				description=description,
				locations=args.locations or [],
				relatedIds=args.related_ids or [],
				issues=args.issues or [],
				pullRequests=args.pull_requests or [],
				proposals=proposals,
				author=args.by,
			)

		print(self._Write(workspace, add))

	@CommandHandler("add-finding", help="Record a finding: a bug, risk or smell you observed.")
	@ItemOptions
	def HandleAddFinding(self, args: Namespace) -> None:
		"""Create a finding."""
		self._Add(args, Kind.Finding)

	@CommandHandler("add-todo", help="Record a todo: work somebody committed to do.")
	@ItemOptions
	def HandleAddTodo(self, args: Namespace) -> None:
		"""Create a todo."""
		self._Add(args, Kind.Todo)

	@CommandHandler("add-question", help="Record a question for a human.")
	@ItemOptions
	@LongValuedFlagList("--proposal", dest="proposals", metaName="TITLE", help="Proposal title (labels A, B, ...); repeat for more.")
	def HandleAddQuestion(self, args: Namespace) -> None:
		"""Create a question, optionally with proposals."""
		self._Add(args, Kind.Question, args.proposals or [])

	# --- read ------------------------------------------------------------------------------------------------------------

	def _List(self, args: Namespace, kinds: tuple[Kind, ...]) -> None:
		"""
		Print the items matching the list filters.

		:param args:  Parsed arguments.
		:param kinds: The kinds to list.
		"""
		if args.min_priority is not None:
			CheckChoice("priority", args.min_priority, PRIORITIES)
		workspace = self._Workspace(args)
		items = [item for database in self._Selected(workspace, args) for kind in kinds for _, item in database.Items((kind.Section,))]

		def matches(item: Any) -> bool:
			plain = ToPlain(item)
			if args.statuses:
				if plain["status"] not in args.statuses:
					return False
			elif not args.all and IsClosed(plain):
				return False
			if args.priorities and plain["priority"] not in args.priorities:
				return False
			if args.min_priority and PriorityRank(plain["priority"]) < PriorityRank(args.min_priority):
				return False
			if args.labels and not set(args.labels) <= set(plain.get("labels", [])):
				return False
			if args.created_by and plain.get("created-by") != args.created_by:
				return False
			if args.text:
				texts = [plain["title"], plain.get("description"), plain.get("answer"), plain.get("recommendation")]
				texts += [text for proposal in plain.get("proposals", {}).values() for text in (proposal["title"], proposal.get("description"))]
				if args.text.lower() not in "\n".join(text for text in texts if text).lower():
					return False
			pipelines = plain.get("pipelines", [])
			if args.pipeline_results and not any(pipeline["result"] in args.pipeline_results for pipeline in pipelines):
				return False
			if args.pipeline_actions and not any(pipeline.get("next-action") in args.pipeline_actions for pipeline in pipelines):
				return False
			return True

		items = [item for item in items if matches(item)]
		sort = args.sort or "priority"
		if sort == "id":
			items.sort(key=lambda item: ItemId.Parse(item["id"]).SortKey)
		elif sort == "updated":
			items.sort(key=lambda item: str(item["last-updated-at"]), reverse=True)
		elif sort == "priority":
			items.sort(key=lambda item: (-PriorityRank(item["priority"]), ItemId.Parse(item["id"]).SortKey))
		else:
			raise FindingsError(f"Unknown sort order '{sort}' - use priority, id or updated.")
		print(FormatItems(items, args.format or "table"))

	@CommandHandler("list", help="List open findings, todos and questions.")
	@ListOptions
	@LongValuedFlagList("--kind", dest="kinds", metaName="KIND", help="finding, todo or question; repeat for more.")
	def HandleList(self, args: Namespace) -> None:
		"""List items of all or the selected kinds."""
		kinds = tuple(Kind(CheckChoice("kind", kind, tuple(k.value for k in Kind))) for kind in args.kinds) if args.kinds else tuple(Kind)
		self._List(args, kinds)

	@CommandHandler("list-findings", help="List open findings.")
	@ListOptions
	def HandleListFindings(self, args: Namespace) -> None:
		"""List findings."""
		self._List(args, (Kind.Finding,))

	@CommandHandler("list-todos", help="List open todos.")
	@ListOptions
	def HandleListTodos(self, args: Namespace) -> None:
		"""List todos."""
		self._List(args, (Kind.Todo,))

	@CommandHandler("list-questions", help="List open questions.")
	@ListOptions
	def HandleListQuestions(self, args: Namespace) -> None:
		"""List questions."""
		self._List(args, (Kind.Question,))

	@CommandHandler("show", help="Show items; for an unknown ID, what renumbering did to it.")
	@DirOption
	@StringListArgument("ids", "ID", help="Item IDs.")
	@FormatOption(("yaml", "json", "md"), "yaml")
	def HandleShow(self, args: Namespace) -> None:
		"""Print items. An ID that renumbering archived is shown from the archive with its history."""
		workspace = self._Workspace(args)
		items = []
		for itemId in args.ids:
			try:
				items.append(workspace.Locate(itemId).Item)
			except FindingsError:
				if (archived := workspace.FindArchived(itemId)) is None:
					raise
				for event in workspace.History(itemId):
					print(f"# {event}")
				items.append(archived)
		print(FormatItems(items, args.format or "yaml"))

	@CommandHandler("open-questions", help="Open questions as Markdown, ready to present.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongValuedFlag("--not-asked-since", dest="not_asked_since", metaName="30m|12h|2d|ISO", optional=True, help="Only questions not presented since then.")
	@LongValuedFlag("--min-priority", dest="min_priority", metaName="PRIORITY", optional=True, help="Only this priority or higher.")
	@FormatOption(ITEM_FORMATS, "md")
	def HandleOpenQuestions(self, args: Namespace) -> None:
		"""Print open questions: highest priority first, never-asked and longest-unasked first within a priority."""
		cutoff = _Cutoff(args.not_asked_since) if args.not_asked_since else None
		if args.min_priority is not None:
			CheckChoice("priority", args.min_priority, PRIORITIES)
		workspace = self._Workspace(args)
		questions = [
			item for database in self._Selected(workspace, args) for _, item in database.Items(("questions",))
			if item["status"] == "open"
			and (cutoff is None or str(item.get("last-asked-at", "")) < cutoff)
			and (args.min_priority is None or PriorityRank(item["priority"]) >= PriorityRank(args.min_priority))
		]
		questions.sort(key=lambda item: (-PriorityRank(item["priority"]), str(item.get("last-asked-at", "")), ItemId.Parse(item["id"]).SortKey))
		print(FormatItems(questions, args.format or "md"))

	@CommandHandler("pipelines", help="List investigated CI runs of open findings and todos.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	@LongFlag("--all", dest="all", help="Include closed items.")
	@LongValuedFlagList("--result", dest="results", metaName="RESULT", help="Only this result; repeat for more.")
	@LongValuedFlagList("--next-action", dest="next_actions", metaName="ACTION", help="Only this next action; repeat for more.")
	@FormatOption(("table", "json", "yaml"), "table")
	def HandlePipelines(self, args: Namespace) -> None:
		"""Print one row per pipeline run, most recently checked first."""
		workspace = self._Workspace(args)
		rows = []
		for database in self._Selected(workspace, args):
			for section, item in database.Items(("findings", "todos")):
				if not args.all and IsClosed(item):
					continue
				for pipeline in item.get("pipelines") or ():
					row = {"id": str(item["id"]), "title": str(item["title"]), **ToPlain(pipeline)}
					if args.results and row["result"] not in args.results:
						continue
					if args.next_actions and row.get("next-action") not in args.next_actions:
						continue
					rows.append(row)
		rows.sort(key=lambda row: row["checked-at"], reverse=True)
		print(FormatPipelines(rows, args.format or "table"))

	@CommandHandler("stats", help="Count items per kind and status.")
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="All registered repositories.")
	def HandleStats(self, args: Namespace) -> None:
		"""Print a summary per repository."""
		workspace = self._Workspace(args)
		print("\n".join(FormatStats(database.Plain()) for database in self._Selected(workspace, args)))

	# --- change ----------------------------------------------------------------------------------------------------------

	@CommandHandler("update", help="Change an item; only given values change.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	@TextOptions("answer", "New answer (questions)")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="New priority.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="New status.")
	@LongValuedFlagList("--add-label", dest="add_labels", metaName="LABEL", help="Add a label.")
	@LongValuedFlagList("--remove-label", dest="remove_labels", metaName="LABEL", help="Remove a label.")
	@LongValuedFlagList("--add-location", dest="add_locations", metaName="PATH[:LINE]", help="Add a code location.")
	@LongValuedFlagList("--remove-location", dest="remove_locations", metaName="PATH[:LINE]", help="Remove a code location.")
	@LongValuedFlagList("--add-related-id", dest="add_related_ids", metaName="ID", help="Relate to an item (both ways).")
	@LongValuedFlagList("--remove-related-id", dest="remove_related_ids", metaName="ID", help="Remove a relation (both ways).")
	@LongValuedFlagList("--add-issue", dest="add_issues", metaName="REF", help="Add an issue reference.")
	@LongValuedFlagList("--remove-issue", dest="remove_issues", metaName="REF", help="Remove an issue reference.")
	@LongValuedFlagList("--add-pr", dest="add_prs", metaName="REF", help="Add a pull request reference.")
	@LongValuedFlagList("--remove-pr", dest="remove_prs", metaName="REF", help="Remove a pull request reference.")
	def HandleUpdate(self, args: Namespace) -> None:
		"""Change an item."""
		keys = {"labels": "labels", "locations": "locations", "related_ids": "related-ids", "issues": "related-issues", "prs": "related-pullrequests"}
		add = {key: getattr(args, f"add_{dest}") for dest, key in keys.items() if getattr(args, f"add_{dest}")}
		remove = {key: getattr(args, f"remove_{dest}") for dest, key in keys.items() if getattr(args, f"remove_{dest}")}
		description = self._Text(args, "description")
		answer = self._Text(args, "answer")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Update(
			args.id, title=args.title, description=description, priority=args.priority, status=args.status, answer=answer,
			add=add, remove=remove,
		))
		print(args.id)

	@CommandHandler("set-status", help="Set an item's status.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	@StringArgument("status", "STATUS", help="The new status.")
	def HandleSetStatus(self, args: Namespace) -> None:
		"""Set the status of an item."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Update(args.id, status=args.status))
		print(f"{args.id} {args.status}")

	@CommandHandler("close", help="Close items: findings -> resolved, todos -> done, questions -> obsolete.")
	@DirOption
	@StringListArgument("ids", "ID", help="The items.")
	@LongValuedFlag("--status", dest="status", metaName="STATUS", optional=True, help="A different closed status, e.g. wont-fix.")
	def HandleClose(self, args: Namespace) -> None:
		"""Close one or more items."""
		workspace = self._Workspace(args)
		statuses = self._Write(workspace, lambda: [workspace.Close(itemId, args.status) for itemId in args.ids])
		for itemId, status in zip(args.ids, statuses):
			print(f"{itemId} {status}")

	@CommandHandler("link", help="Relate two items (both ways, also across repositories).")
	@DirOption
	@StringArgument("first", "ID1", help="An item.")
	@StringArgument("second", "ID2", help="Another item.")
	def HandleLink(self, args: Namespace) -> None:
		"""Relate two items."""
		if args.first == args.second:
			raise FindingsError("An item can't relate to itself.")
		workspace = self._Workspace(args)

		def link() -> None:
			workspace.Locate(args.second)   # fails early for an unknown item
			workspace.Update(args.first, add={"related-ids": [args.second]})

		self._Write(workspace, link)
		print(f"linked {args.first} <-> {args.second}")

	@CommandHandler("unlink", help="Remove the relation of two items.")
	@DirOption
	@StringArgument("first", "ID1", help="An item.")
	@StringArgument("second", "ID2", help="Another item.")
	def HandleUnlink(self, args: Namespace) -> None:
		"""Remove a relation."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Update(args.first, remove={"related-ids": [args.second]}))
		print(f"unlinked {args.first} <-> {args.second}")

	@CommandHandler("promote", help="Create a todo for a finding; both get linked.")
	@DirOption
	@StringArgument("id", "ID", help="The finding.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="Title of the todo (default: the finding's).")
	@LongValuedFlag("--priority", dest="priority", metaName="PRIORITY", optional=True, help="Priority of the todo (default: the finding's).")
	def HandlePromote(self, args: Namespace) -> None:
		"""Create a linked todo for a finding and print its ID."""
		workspace = self._Workspace(args)
		print(self._Write(workspace, lambda: workspace.Promote(args.id, args.title, args.priority)))

	@CommandHandler("delete", help="Delete an item and references to it; prefer 'close'.")
	@DirOption
	@StringArgument("id", "ID", help="The item.")
	def HandleDelete(self, args: Namespace) -> None:
		"""Delete an item."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Delete(args.id))
		print(f"deleted {args.id} (its number is not reused)")

	@CommandHandler("renumber", help="Archive closed items and renumber the open ones of a repository from 1.")
	@DirOption
	@StringArgument("prefix", "PREFIX", help="The repository's prefix.")
	@LongFlag("--dry-run", dest="dry_run", help="Only show the mapping and the files that would change.")
	def HandleRenumber(self, args: Namespace) -> None:
		"""Renumber a repository; print the mapping, archived IDs and changed files."""
		workspace = self._Workspace(args)
		if args.dry_run:
			result = workspace.Renumber(args.prefix, dryRun=True)
		else:
			result = self._Write(workspace, lambda: workspace.Renumber(args.prefix))
		prefix = "would " if args.dry_run else ""
		print(f"{prefix}archive {len(result.Archived)} closed items: {', '.join(result.Archived) or '-'}")
		print(f"{prefix}renumber {len(result.Mapping)} items:")
		for old, new in result.Mapping.items():
			print(f"  {old} -> {new}")
		print(f"{prefix}change {len(result.Files)} files:")
		for path in result.Files:
			print(f"  {path}")

	# --- questions -------------------------------------------------------------------------------------------------------

	@CommandHandler("add-proposal", help="Add a proposal to a question; prints its label.")
	@DirOption
	@StringArgument("id", "QID", help="The question.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", help="One-line title.")
	@TextOptions("description", "Consequences, effort, risks")
	def HandleAddProposal(self, args: Namespace) -> None:
		"""Add a proposal."""
		description = self._Text(args, "description")
		workspace = self._Workspace(args)
		label = self._Write(workspace, lambda: workspace.AddProposal(args.id, args.title, description))
		print(f"{args.id} {label}")

	@CommandHandler("update-proposal", help="Change a proposal.")
	@DirOption
	@StringArgument("id", "QID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	@LongValuedFlag("--title", dest="title", metaName="TEXT", optional=True, help="New title.")
	@TextOptions("description", "New description; empty removes it")
	def HandleUpdateProposal(self, args: Namespace) -> None:
		"""Change a proposal."""
		description = self._Text(args, "description")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.UpdateProposal(args.id, args.label, args.title, description))
		print(f"{args.id} {args.label}")

	@CommandHandler("withdraw-proposal", help="Withdraw a proposal; its label is not reused.")
	@DirOption
	@StringArgument("id", "QID", help="The question.")
	@StringArgument("label", "LABEL", help="The proposal's label.")
	def HandleWithdrawProposal(self, args: Namespace) -> None:
		"""Withdraw a proposal."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.WithdrawProposal(args.id, args.label))
		print(f"{args.id} {args.label} withdrawn")

	@CommandHandler("recommend", help="Recommend a proposal and say why.")
	@DirOption
	@StringArgument("id", "QID", help="The question.")
	@StringArgument("label", "LABEL", help="The recommended proposal.")
	@TextOptions("reason", "Why this proposal")
	def HandleRecommend(self, args: Namespace) -> None:
		"""Recommend a proposal."""
		reason = self._Text(args, "reason")
		if not reason:
			raise FindingsError("--reason or --reason-file is required.")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Recommend(args.id, args.label, reason))
		print(f"{args.id} recommends {args.label}")

	@CommandHandler("answer", help="Record the answer to a question.")
	@DirOption
	@StringArgument("id", "QID", help="The question.")
	@LongValuedFlag("--choose", dest="choose", metaName="LABEL", optional=True, help="The chosen proposal.")
	@TextOptions("answer", "The answer")
	@LongValuedFlag("--by", dest="by", metaName="WHO", optional=True, help="Who answered (default: human).")
	def HandleAnswer(self, args: Namespace) -> None:
		"""Record an answer."""
		answer = self._Text(args, "answer")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.Answer(args.id, args.choose, answer, args.by or "human"))
		print(f"{args.id} answered")

	@CommandHandler("mark-asked", help="Record that questions were presented.")
	@DirOption
	@StringListArgument("ids", "QID", help="The questions.")
	def HandleMarkAsked(self, args: Namespace) -> None:
		"""Set last-asked-at and increase ask-count."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.MarkAsked(args.ids))
		print(" ".join(args.ids))

	# --- pipelines -------------------------------------------------------------------------------------------------------

	@CommandHandler("add-pipeline", help="Record an investigated CI run for a finding or todo.")
	@PipelineOptions
	def HandleAddPipeline(self, args: Namespace) -> None:
		"""Add a pipeline run."""
		comment = self._Text(args, "comment")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.SetPipeline(args.id, args.url, args.result, args.next_action, comment, create=True))
		print(args.id)

	@CommandHandler("update-pipeline", help="Update a recorded CI run.")
	@PipelineOptions
	def HandleUpdatePipeline(self, args: Namespace) -> None:
		"""Update a pipeline run."""
		comment = self._Text(args, "comment")
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.SetPipeline(args.id, args.url, args.result, args.next_action, comment, create=False))
		print(args.id)

	@CommandHandler("remove-pipeline", help="Remove a recorded CI run.")
	@DirOption
	@StringArgument("id", "ID", help="The finding or todo.")
	@LongValuedFlag("--url", dest="url", metaName="URL", help="URL of the run.")
	def HandleRemovePipeline(self, args: Namespace) -> None:
		"""Remove a pipeline run."""
		workspace = self._Workspace(args)
		self._Write(workspace, lambda: workspace.RemovePipeline(args.id, args.url))
		print(args.id)


def _Cutoff(value: str) -> str:
	"""
	Convert ``--not-asked-since`` into a timestamp.

	:param value:          ``30m``, ``12h``, ``2d`` or a timestamp ``YYYY-MM-DDTHH:MM:SSZ``.
	:returns:              The timestamp.
	:raises FindingsError: For any other value.
	"""
	units = {"m": "minutes", "h": "hours", "d": "days"}
	if len(value) >= 2 and value[:-1].isdigit() and value[-1] in units:
		moment = datetime.now(timezone.utc) - timedelta(**{units[value[-1]]: int(value[:-1])})
		return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
	if len(value) == 20 and value.endswith("Z") and "T" in value:
		return value
	raise FindingsError(f"Invalid --not-asked-since '{value}' - use e.g. 30m, 12h, 2d or 2026-11-30T10:00:00Z.")


@export
def main(argv: list[str] | None = None) -> int:
	"""
	Entry point of the ``findings`` program.

	:param argv: Optional, the arguments. Default: ``sys.argv[1:]``.
	:returns:    The exit code.
	"""
	return Application().Main(argv)
