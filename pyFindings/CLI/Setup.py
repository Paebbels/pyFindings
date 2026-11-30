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
Commands of the ``findings`` program setting up and checking the data directory.
"""
from argparse                                 import Namespace
from json                                     import dumps as json_dumps
from pathlib                                  import Path
from typing                                   import Iterable

from pyTooling.Attributes.ArgParse            import CommandHandler
from pyTooling.Attributes.ArgParse.Argument   import StringArgument
from pyTooling.Attributes.ArgParse.Flag       import LongFlag
from pyTooling.Attributes.ArgParse.ValuedFlag import LongValuedFlag
from pyTooling.Common                         import getResourceFile
from pyTooling.Decorators                     import export
from pyTooling.MetaClasses                    import ExtendedType
from pyTooling.Warning                        import WarningCollector

from pyFindings                               import FindingsException, InvalidValueError, Resources
from pyFindings.CLI.Common                    import ApplicationProtocol, DirOption, FormatOption, OpenWorkspace, \
                                                     RepoOptions, SelectDatabases, SelectFormat, SelectedRepository
from pyFindings.Database                      import Archive, Database, Label, RepositoryIndex, YAMLFile
from pyFindings.Formatting                    import OutputFormat, SummaryFormat, TextTable
from pyFindings.Git                           import GitWorkingCopy
from pyFindings.Workspace                     import Workspace


def _WriteValidation(app: ApplicationProtocol, workspace: Workspace, files: Iterable[YAMLFile]) -> None:
	"""
	Validate files and write one line per valid file and one error per problem.

	:param app:       The application.
	:param workspace: The workspace.
	:param files:     The files to validate.
	"""
	for file in files:
		with WarningCollector() as problems:
			workspace.Validate(file)

		if len(problems) == 0:
			app.WriteNormal(f"ok:     {file.Path}")
		for problem in problems:
			app.WriteError(str(problem))
			for note in getattr(problem, "__notes__", ()):
				app.WriteErrorNote(note)

@export
class SetupCommands(metaclass=ExtendedType, mixin=True, expects=ApplicationProtocol):
	"""
	Commands setting up and checking the data directory: ``init``, ``repos``, ``labels``, ``add-label``,
	``remove-label``, ``path``, ``validate`` and ``doctor``.
	"""

	@CommandHandler("init", help="Register a repository and create its database.")
	@RepoOptions
	@LongValuedFlag("--prefix", dest="prefix", metaName="PREFIX", help="ID prefix: 1 to 6 upper-case letters, e.g. VM.")
	@LongValuedFlag("--path", dest="path", metaName="PATH", optional=True, help="Local git working copy (default: <data dir>/../<repo>, if it exists).")
	@LongValuedFlag("--remote", dest="remote", metaName="URL", optional=True, help="Upstream URL (default: origin of the working copy).")
	def HandleInit(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``init``: register a repository.

		Without ``--repo``, the git working copy around the current directory is registered.

		:param args: Parsed arguments.
		"""
		workspace = OpenWorkspace(args)
		name = SelectedRepository(args)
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
	@FormatOption(SummaryFormat)
	def HandleRepos(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``repos``: list the repository index.

		:param args: Parsed arguments.
		"""
		repositories = OpenWorkspace(args).Index.Repositories
		if SelectFormat(args, SummaryFormat) is OutputFormat.JSON:
			self.WriteResult(json_dumps({prefix: repository.ToDict() for prefix, repository in repositories.items()}, indent=2, ensure_ascii=False))
			return

		table = TextTable("PREFIX", "REPOSITORY", "PATH")
		for prefix, repository in sorted(repositories.items()):
			table.AddRow(prefix, repository.Name, "" if repository.WorkingCopy is None else str(repository.WorkingCopy))
		self.WriteResult(str(table) if len(table) > 0 else "(no repositories registered)")

	@CommandHandler("labels", help="List the declared labels and what they are for.")
	@DirOption
	@FormatOption(SummaryFormat)
	def HandleLabels(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``labels``.

		:param args: Parsed arguments.
		"""
		labels = OpenWorkspace(args).Index.Labels
		if labels is None:
			labels = {}
		if SelectFormat(args, SummaryFormat) is OutputFormat.JSON:
			self.WriteResult(json_dumps({name: label.ToDict() for name, label in labels.items()}, indent=2, ensure_ascii=False))
			return

		table = TextTable("LABEL", "DESCRIPTION")
		table.AddRows(sorted((name, label.Description) for name, label in labels.items()))
		self.WriteResult(str(table) if len(table) > 0 else "(no labels declared: any label is allowed)")

	@CommandHandler("add-label", help="Declare a label items may carry.")
	@DirOption
	@StringArgument("label", "LABEL", help="The label: lower-case words joined by '-'.")
	@LongValuedFlag("--description", dest="description", metaName="TEXT", help="What the label is for.")
	def HandleAddLabel(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``add-label``.

		:param args: Parsed arguments.
		"""
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.Index.DeclareLabel(Label(args.label, args.description)))
		self.WriteResult(args.label)

	@CommandHandler("remove-label", help="Remove a label no item uses.")
	@DirOption
	@StringArgument("label", "LABEL", help="The label.")
	def HandleRemoveLabel(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``remove-label``.

		:param args: Parsed arguments.
		"""
		workspace = OpenWorkspace(args)
		workspace.Change(lambda: workspace.RemoveLabel(args.label))
		self.WriteResult(args.label)

	@CommandHandler("path", help="Print the database file of a repository.")
	@RepoOptions
	def HandlePath(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``path``: print the selected repository's database file.

		:param args: Parsed arguments.
		"""
		self.WriteResult(str(OpenWorkspace(args).ResolveRepository(SelectedRepository(args)).Path))

	@CommandHandler("validate", help="Check schemas and integrity.", aliases=["verify"])
	@RepoOptions
	@LongFlag("--all-repos", dest="all_repos", help="Check every registered repository.")
	def HandleValidate(self: ApplicationProtocol, args: Namespace) -> None:
		"""
		Handle program calls with command ``validate``: check the index and one or all databases and archives.

		:param args: Parsed arguments.
		"""
		workspace = OpenWorkspace(args)
		files: list[YAMLFile] = [workspace.Index] if workspace.Index.Path.exists() else []
		for database in SelectDatabases(workspace, args):
			files.append(database)
			if workspace.ArchivePath(database.Name).exists():
				files.append(workspace.GetArchive(database))

		_WriteValidation(self, workspace, files)
		self.ExitOnPreviousErrors()

	@CommandHandler("doctor", help="Check the schemas and the data directory.")
	@DirOption
	def HandleDoctor(self: ApplicationProtocol, args: Namespace) -> None:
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
			workspace = OpenWorkspace(args)
		except FindingsException as ex:
			self.WriteError(ex.Message)
			for note in ex.Notes:
				self.WriteErrorNote(note)
		else:
			self.WriteNormal(f"ok:     data directory {workspace.Directory}")
			_WriteValidation(self, workspace, [workspace.Index])

		self.ExitOnPreviousErrors()
