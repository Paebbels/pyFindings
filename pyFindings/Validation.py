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
Validation of the data files: JSON schema plus integrity checks a schema can't express.

The validator reports each problem as a :class:`ValidationWarning`, handed to the current
:class:`~pyTooling.Warning.WarningCollector`. A caller decides what problems mean: a commit refuses to write, the
``validate`` command lists them.

.. admonition:: ``example.py``

   .. code-block:: python

      with WarningCollector() as problems:
        validator.ValidateIndex(index)

      for problem in problems:
        print(problem)

The loaded YAML is validated as it is: its mappings and sequences are :class:`dict` and :class:`list`, and its
strings :class:`str`, which is what a JSON schema validator expects.
"""
from json                  import JSONDecodeError, loads as json_loads
from typing                import Callable, Optional as Nullable

from jsonschema            import Draft202012Validator, ValidationError as SchemaError

from pyTooling.Common      import getFullyQualifiedName, readResourceFile
from pyTooling.Decorators  import export
from pyTooling.Exceptions  import ToolingException
from pyTooling.MetaClasses import ExtendedType
from pyTooling.Versioning  import SemanticVersion
from pyTooling.Warning     import CriticalWarning, WarningCollector

from pyFindings            import Resources, SchemaResourceError
from pyFindings.Database   import Archive, Database, RepositoryIndex, YAMLFile
from pyFindings.Model      import Counter, ItemId


@export
class ValidationWarning(CriticalWarning):
	"""
	Base-class of the problems found in a data file.

	It is a *critical* warning: without a :class:`~pyTooling.Warning.WarningCollector`, raising it is an error, so no
	problem goes unnoticed.
	"""


@export
class SchemaWarning(ValidationWarning):
	"""A data file doesn't match its JSON schema, or states an unknown structure version."""


@export
class IntegrityWarning(ValidationWarning):
	"""A data file breaks a rule the schema can't express, e.g. a related ID that doesn't exist."""


@export
class Validator(metaclass=ExtendedType, slots=True):
	"""
	Validates the repository index, databases and archives.

	The integrity checks of a database:

	* ``repository.name`` matches the file name, and the index registers this name with this prefix,
	* IDs are unique and carry the repository's prefix,
	* the counters in ``next-number`` are above every number in use,
	* related IDs exist - in this database, or in the database of their prefix,
	* the repositories of a rollout are registered,
	* labels are declared in ``repositories.yaml`` (if it declares labels at all),
	* ``recommended`` and ``chosen`` name a proposal that isn't withdrawn,
	* pipeline URLs are unique per item.
	"""

	_schemas: dict[tuple[type[YAMLFile], SemanticVersion], Draft202012Validator]  #: Schema validator per file class and structure version.

	def __init__(self) -> None:
		"""
		Initializes a validator from the schema files in :mod:`pyFindings.Resources`: every version of every file type.

		:raises SchemaResourceError: If a schema file can't be read.
		"""
		self._schemas = {}
		for fileClass in (RepositoryIndex, Database, Archive):
			for version, fileName in fileClass.SCHEMA_FILES.items():
				try:
					schema = json_loads(readResourceFile(Resources, fileName))
				except (ToolingException, OSError, JSONDecodeError) as cause:
					raise SchemaResourceError(str(fileName)) from cause

				self._schemas[(fileClass, version)] = Draft202012Validator(schema)

	def ValidateSchema(self, file: YAMLFile) -> bool:
		"""
		Validate a file against the schema of the structure version it states in ``format-version``.

		A failing ``allOf`` branch hides the properties it evaluated, which makes ``unevaluatedProperties`` report every
		property of that object as unexpected. Such follow-up errors are dropped when a more specific error exists below
		the same object.

		:param file:        The file.
		:returns:           ``True``, if the file matches the schema.
		:raises ValueError: If parameter 'file' is None.
		:raises TypeError:  If parameter 'file' is not of type :class:`~pyFindings.Database.YAMLFile`.
		"""
		if file is None:
			raise ValueError("Parameter 'file' is None.")
		elif not isinstance(file, YAMLFile):
			ex = TypeError("Parameter 'file' is not of type 'YAMLFile'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(file)}'.")
			raise ex

		fileClass = type(file)
		if (stated := file.Root.get("format-version")) is None:
			warning = SchemaWarning(f"{file.Path.name}: <root>: 'format-version' is missing.")
			warning.add_note(f'This program writes format-version: "{fileClass.SCHEMA_VERSION_LATEST}"')
			WarningCollector.Raise(warning)

			return False
		elif (version := file.SchemaVersion) is None or (fileClass, version) not in self._schemas:
			warning = SchemaWarning(f"{file.Path.name}: format-version: '{stated}' is not a structure version this program reads.")
			warning.add_note(f"Known versions: {', '.join(str(known) for known in fileClass.SCHEMA_FILES)}.")
			WarningCollector.Raise(warning)

			return False

		errors: list[SchemaError] = sorted(
			self._schemas[(fileClass, version)].iter_errors(file.Root),
			key=lambda error: [str(part) for part in error.absolute_path]
		)
		paths = [list(error.absolute_path) for error in errors]
		valid = True
		for error in errors:
			path = list(error.absolute_path)
			if error.validator == "unevaluatedProperties" and any(other[:len(path)] == path and other != path for other in paths):
				continue

			location = "/".join(str(part) for part in path) if len(path) > 0 else "<root>"
			WarningCollector.Raise(SchemaWarning(f"{file.Path.name}: {location}: {error.message}"))
			valid = False

		return valid

	def ValidateIndex(self, index: RepositoryIndex) -> None:
		"""
		Validate ``repositories.yaml``: its schema, and that no repository is registered twice.

		:param index: The repository index.
		"""
		if not self.ValidateSchema(index):
			return

		prefixOf: dict[str, str] = {}
		for prefix, repository in index.Repositories.items():
			if (other := prefixOf.get(repository.Name)) is not None:
				WarningCollector.Raise(IntegrityWarning(
					f"{index.Path.name}: repository '{repository.Name}' is registered twice, as {other} and {prefix}."
				))
			prefixOf[repository.Name] = prefix

	def ValidateArchive(self, archive: Archive) -> None:
		"""
		Validate ``<repo>.archive.yaml`` against its schema.

		:param archive: The archive.
		"""
		self.ValidateSchema(archive)

	def ValidateDatabase(
		self,
		database:   Database,
		index:      RepositoryIndex,
		foreignIds: Callable[[str], Nullable[set[str]]]
	) -> None:
		"""
		Validate ``<repo>.findings.yaml``.

		The integrity checks run only when the schema check passes, so they can rely on the structure.

		:param database:   The database.
		:param index:      The repository index.
		:param foreignIds: Returns the IDs of another repository by prefix, or ``None`` for an unknown prefix.
		"""
		if not self.ValidateSchema(database):
			return

		fileName =   database.Path.name
		root =       database.Root
		repository = root["repository"]
		prefix =     str(repository["prefix"])

		if repository["name"] != database.Name:
			WarningCollector.Raise(IntegrityWarning(
				f"{fileName}: repository.name '{repository['name']}' doesn't match the file name '{database.Name}'."
			))
		if (registered := index.GetByPrefix(prefix)) is None or registered.Name != repository["name"]:
			warning = IntegrityWarning(f"{fileName}: repositories.yaml doesn't register '{repository['name']}' with prefix {prefix}.")
			warning.add_note(f"Register it with: findings init --repo={repository['name']} --prefix={prefix}")
			WarningCollector.Raise(warning)

		declaredLabels = index.Labels
		items = list(database.Items())
		ids = [str(item.YAMLNode["id"]) for item in items]
		idSet = set(ids)

		seen: set[str] = set()
		highest = {counter.value: 0 for counter in Counter}
		for value in ids:
			if value in seen:
				WarningCollector.Raise(IntegrityWarning(f"{fileName}: ID {value} is used twice."))
			seen.add(value)

			itemId = ItemId.Parse(value)
			if itemId.Prefix != prefix:
				WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: prefix doesn't match the repository prefix {prefix}."))
			highest[itemId.Counter.value] = max(highest[itemId.Counter.value], itemId.Number)

		for counter, number in highest.items():
			if (nextNumber := root["next-number"].get(counter, 1)) <= number:
				warning = IntegrityWarning(f"{fileName}: next-number.{counter} = {nextNumber} must be greater than {number}.")
				warning.add_note("A number is never given out twice.")
				WarningCollector.Raise(warning)

		for item in items:
			value = str(item.YAMLNode["id"])
			for relatedId in item.YAMLNode.get("related-ids", ()):
				relatedPrefix = ItemId.Parse(relatedId).Prefix
				if relatedId == value:
					WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value} relates to itself."))
				elif relatedPrefix == prefix:
					if relatedId not in idSet:
						WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: related ID {relatedId} doesn't exist."))
				elif (otherIds := foreignIds(relatedPrefix)) is None:
					WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: related ID {relatedId} has an unknown repository prefix."))
				elif relatedId not in otherIds:
					WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: related ID {relatedId} doesn't exist in its repository."))

			for label in item.YAMLNode.get("labels", ()):
				if declaredLabels is not None and label not in declaredLabels:
					warning = IntegrityWarning(f"{fileName}: {value}: label '{label}' isn't declared in repositories.yaml.")
					warning.add_note(f"Declare it with: findings add-label {label} --description=TEXT")
					WarningCollector.Raise(warning)

			for targetPrefix in item.YAMLNode.get("repositories", {}):
				if index.GetByPrefix(targetPrefix) is None:
					warning = IntegrityWarning(f"{fileName}: {value}: repository '{targetPrefix}' isn't registered.")
					registeredPrefixes = ", ".join(sorted(index.Repositories)) if len(index.Repositories) > 0 else "none"
					warning.add_note(f"Registered: {registeredPrefixes}.")
					WarningCollector.Raise(warning)

			proposals = item.YAMLNode.get("proposals", {})
			active = {label for label, proposal in proposals.items() if proposal.get("withdrawn") is not True}
			for key in ("recommended", "chosen"):
				if (label := item.YAMLNode.get(key)) is not None and label not in active:
					WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: {key} proposal {label} doesn't exist or was withdrawn."))

			urls = [pipeline["url"] for pipeline in item.YAMLNode.get("pipelines", ())]
			for url in sorted({url for url in urls if urls.count(url) > 1}):
				WarningCollector.Raise(IntegrityWarning(f"{fileName}: {value}: pipeline {url} is listed twice."))
