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

.. rubric:: Modules

==========================================  ===========================================================================
Module                                      Content
==========================================  ===========================================================================
:mod:`~pyFindings.CLI`                      :class:`Application`, ``help``, ``version`` and :func:`main`.
:mod:`~pyFindings.CLI.Common`               Option groups, :class:`~pyFindings.CLI.Common.ApplicationProtocol`, helpers.
:mod:`~pyFindings.CLI.Setup`                ``init``, ``repos``, ``labels``, ``add-label``, ``remove-label``, ``path``,
                                            ``validate``, ``doctor``.
:mod:`~pyFindings.CLI.Create`               ``add-finding``, ``add-todo``, ``add-question``, ``add-rollout``,
                                            ``promote``.
:mod:`~pyFindings.CLI.Read`                 ``list``, ``list-*``, ``show``, ``open-questions``, ``pipelines``,
                                            ``rollouts``, ``stats``.
:mod:`~pyFindings.CLI.Change`               ``update``, ``set-status``, ``close``, ``link``, ``unlink``, ``delete``,
                                            ``renumber``.
:mod:`~pyFindings.CLI.Questions`            ``add-proposal``, ``update-proposal``, ``withdraw-proposal``,
                                            ``recommend``, ``answer``, ``mark-asked``.
:mod:`~pyFindings.CLI.Pipelines`            ``add-pipeline``, ``update-pipeline``, ``remove-pipeline``.
:mod:`~pyFindings.CLI.Rollouts`             ``add-target``, ``remove-target``, ``update-target``.
==========================================  ===========================================================================

.. rubric:: Exit codes

======  ===============================================================================================================
Code    Meaning
======  ===============================================================================================================
0       Success.
1       Error, e.g. an unknown ID or a value that isn't allowed. Nothing was written.
2       Usage error: an unknown option or a missing argument.
141     The reader of *STDOUT* closed the pipe early, e.g. ``head``; the rest of the output was dropped (pyTooling's
        :attr:`~pyTooling.TerminalUI.TerminalBaseApplication.BROKEN_PIPE_EXIT_CODE`).
255     ``validate`` or ``doctor`` found problems.
======  ===============================================================================================================
"""
from argparse                                 import ArgumentError, Namespace, RawDescriptionHelpFormatter
from importlib                                import import_module
from sys                                      import argv as sys_argv
from textwrap                                 import dedent
from types                                    import ModuleType
from typing                                   import ClassVar, NoReturn, Optional as Nullable, Sequence

from pyTooling.Attributes.ArgParse            import ArgParseHelperMixin, CommandHandler, DefaultHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument
from pyTooling.Attributes.ArgParse.Flag       import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Decorators                     import export
from pyTooling.TerminalUI                     import Mode, TerminalApplication

from pyFindings                               import FindingsException, InvalidValueError
from pyFindings.CLI.Change                    import ChangeCommands
from pyFindings.CLI.Create                    import CreateCommands
from pyFindings.CLI.Pipelines                 import PipelineCommands
from pyFindings.CLI.Questions                 import QuestionCommands
from pyFindings.CLI.Read                      import ReadCommands
from pyFindings.CLI.Rollouts                  import RolloutCommands
from pyFindings.CLI.Setup                     import SetupCommands
from pyFindings.Database                      import Database


_EPILOG = dedent("""\
	IDs: VM23 is a finding or todo of the repository with prefix VM (one shared counter), VM-Q15 a question.
	Commands with an ID find the database from its prefix. Other commands use --repo=NAME|PREFIX, $FINDINGS_REPO,
	or the git working copy around the current directory.
	Data directory: --dir, $FINDINGS_DIR, or the nearest .findings folder in the current directory or its parents.
	Markdown text: --description-file=- (also --answer-file, --reason-file, --comment-file) reads stdin.
	'findings help COMMAND' shows a command's options.
	""")
"""Text below the program's help page."""


@export
class Application(
	TerminalApplication, ArgParseHelperMixin,
	SetupCommands, CreateCommands, ReadCommands, ChangeCommands, QuestionCommands, PipelineCommands, RolloutCommands
):
	"""
	The ``findings`` program: one handler method per command.

	The handler methods are grouped by topic into mixin-classes, one module each -
	:class:`~pyFindings.CLI.Setup.SetupCommands`, :class:`~pyFindings.CLI.Create.CreateCommands`,
	:class:`~pyFindings.CLI.Read.ReadCommands`,
	:class:`~pyFindings.CLI.Change.ChangeCommands`, :class:`~pyFindings.CLI.Questions.QuestionCommands`,
	:class:`~pyFindings.CLI.Pipelines.PipelineCommands` and :class:`~pyFindings.CLI.Rollouts.RolloutCommands`. Each
	expects :class:`~pyFindings.CLI.Common.ApplicationProtocol` from this class. The commands without a topic -
	``help``, ``version`` and the call without a command - are methods of this class.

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

		ArgParseHelperMixin.__init__(
			self,
			prog="findings",
			description="Per-repository database of findings, todos and questions.",
			epilog=_EPILOG,
			formatter_class=RawDescriptionHelpFormatter,
			add_help=False,
			allowUnknownArguments=False,
		)

	def Run(self, argv: Nullable[Sequence[str]] = None, *, enableAutoComplete: bool = True) -> None:
		"""
		Parse the command line arguments and call the handler method the command selects.

		The data model reports a value it doesn't accept - a title of several lines, an unknown status - as
		:exc:`ValueError`. Here, at the user interface, such an error becomes an :exc:`~pyFindings.InvalidValueError`
		with the same message and notes, so it's written as an error instead of a traceback.

		:param argv:               Optional, the command line arguments without the program name. If ``None``,
		                           :data:`sys.argv` is parsed. Default: ``None``.
		:param enableAutoComplete: Optional, if ``True``, register the parser with ``argcomplete``, if installed.
		                           Default: ``True``.
		:raises ArgumentError:     If an argument is unknown, or a required one is missing.
		:raises InvalidValueError: If a value given on the command line isn't accepted.
		"""
		try:
			super().Run(argv, enableAutoComplete=enableAutoComplete)
		except FindingsException:
			raise
		except ValueError as cause:
			ex = InvalidValueError(str(cause))
			for note in getattr(cause, "__notes__", ()):
				ex.add_note(note)
			raise ex from cause

	def WriteResult(self, text: str) -> None:
		"""
		Write a command's result to *STDOUT* as it is: no color, no prefix, so other programs can read it.

		:param text: The result.
		"""
		self.WriteLineToStdOut(text)

	def _PrintHelp(self, command: Nullable[str] = None) -> None:
		"""
		Print the program's or a command's help page to *STDOUT* through :meth:`WriteToStdOut`.

		.. admonition:: Missing in pyTooling 10.4.0

		   pyTooling's ``_PrintHelp()`` prints with argparse's ``print_help()``, which ignores a failing write - a pipe
		   closed by its reader with an unbuffered *STDOUT* exits with ``0`` instead of ``141`` -, and which writes to
		   :data:`sys.stdout` instead of the application's stream. Remove this method once pyTooling writes the help page
		   through ``WriteToStdOut()``, see :gh:`pyTooling#805 <pyTooling/pyTooling/issues/805>`. It doesn't call
		   ``super()._PrintHelp()``: that raises :exc:`~pyTooling.MetaClasses.UnfulfilledExpectationError`, see
		   :gh:`pyTooling#806 <pyTooling/pyTooling/issues/806>`.

		:param command: Optional, the command to print the help page for. If ``None``, the program's help page is printed.
		                Default: ``None``.
		"""
		parser = self.MainParser if command is None else self.SubParsers[command]
		self.WriteToStdOut(parser.format_help())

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

		.. admonition:: Missing in pyTooling 10.4.0

		   Replace this method once pyTooling provides a ``help`` command handler, see
		   :gh:`pyTooling#104 <pyTooling/pyTooling/issues/104>`.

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


@export
def main() -> NoReturn:
	"""
	Entrypoint to start program execution.

	This function should be called either from:

	* ``if __name__ == "__main__":`` or
	* the ``findings`` console script, which ``setup.py`` registers.

	An error of pyFindings is written with its notes and exits with ``1``; a usage error - also in a command's own
	arguments - exits with ``2``; a pipe closed by its reader exits quietly with ``141``
	(:meth:`~pyTooling.TerminalUI.TerminalBaseApplication.ExitOnBrokenPipe`); any other exception is a bug and is printed
	with its traceback.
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
	except BrokenPipeError:
		program.ExitOnBrokenPipe()
	except Exception as ex:
		program.PrintException(ex)

	program.Exit()
