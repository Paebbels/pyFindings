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
Validation of the data files: JSON schema plus integrity checks a schema can't express.
"""
from json    import load
from pathlib import Path
from typing  import Any, Callable

from jsonschema           import Draft202012Validator, ValidationError
from pyTooling.Decorators import export

from pyFindings       import FindingsError
from pyFindings.Model import ItemId


def _SchemaMessages(validator: Draft202012Validator, data: Any) -> list[str]:
	"""
	Validate data against a schema and describe each error in one line.

	A failing ``allOf`` branch hides the properties it evaluated, which makes ``unevaluatedProperties`` report every
	property of that object as unexpected. Such follow-up errors are dropped when a more specific error exists below
	the same object.

	:param validator: The schema validator.
	:param data:      Plain data to validate.
	:returns:         One message per error, e.g. ``schema: todos/0/priority: 'x' is not one of [...]``.
	"""
	errors: list[ValidationError] = sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
	paths = [list(error.absolute_path) for error in errors]

	def isNoise(error: ValidationError) -> bool:
		path = list(error.absolute_path)
		return error.validator == "unevaluatedProperties" and any(other[:len(path)] == path and other != path for other in paths)

	messages = []
	for error in errors:
		if not isNoise(error):
			location = "/".join(str(part) for part in error.absolute_path) or "<root>"
			messages.append(f"schema: {location}: {error.message}")
	return messages


@export
class Validator:
	"""
	Validates the repository index, databases and archives.

	The integrity checks of a database:

	* ``repository.name`` matches the file name, and the index registers this name with this prefix,
	* IDs are unique and carry the repository's prefix,
	* the counters in ``next-number`` are above every number in use,
	* related IDs exist - in this database, or in the database of their prefix,
	* ``recommended`` and ``chosen`` name a proposal that isn't withdrawn,
	* pipeline URLs are unique per item.
	"""
	_index:    Draft202012Validator  #: Schema validator of ``repositories.yaml``.
	_database: Draft202012Validator  #: Schema validator of ``<repo>.findings.yaml``.
	_archive:  Draft202012Validator  #: Schema validator of ``<repo>.archive.yaml``.

	def __init__(self, schemaDirectory: Path) -> None:
		"""
		Initializes a validator from the schema files.

		:param schemaDirectory: Directory holding ``repositories.schema.json``, ``pyFindings.schema.json`` and
		                        ``archive.schema.json``.
		:raises FindingsError:  If a schema file is missing.
		"""
		def loadSchema(name: str) -> Draft202012Validator:
			path = schemaDirectory / name
			try:
				with path.open(encoding="utf-8") as file:
					return Draft202012Validator(load(file))
			except FileNotFoundError:
				raise FindingsError(f"Schema '{path}' is missing.") from None

		self._index =    loadSchema("repositories.schema.json")
		self._database = loadSchema("findings.schema.json")
		self._archive =  loadSchema("archive.schema.json")

	def ValidateIndex(self, index: dict[str, Any]) -> list[str]:
		"""
		Validate ``repositories.yaml``.

		:param index: The index as plain data.
		:returns:     Error messages; empty if the index is valid.
		"""
		if messages := _SchemaMessages(self._index, index):
			return messages

		seen: dict[str, str] = {}
		for prefix, entry in index["repositories"].items():
			if (other := seen.get(entry["name"])) is not None:
				messages.append(f"integrity: repository '{entry['name']}' is registered twice, as {other} and {prefix}")
			seen[entry["name"]] = prefix
		return messages

	def ValidateArchive(self, archive: dict[str, Any]) -> list[str]:
		"""
		Validate ``<repo>.archive.yaml`` against its schema.

		:param archive: The archive as plain data.
		:returns:       Error messages; empty if the archive is valid.
		"""
		return _SchemaMessages(self._archive, archive)

	def ValidateDatabase(
		self,
		database: dict[str, Any],
		fileName: str,
		index: dict[str, Any],
		foreignIds: Callable[[str], set[str] | None]
	) -> list[str]:
		"""
		Validate ``<repo>.findings.yaml``.

		Integrity checks run only when the schema check passes, so they can rely on the structure.

		:param database:   The database as plain data.
		:param fileName:   Repository name taken from the file name.
		:param index:      The repository index as plain data.
		:param foreignIds: Returns the IDs of another repository by prefix, or ``None`` for an unknown prefix.
		:returns:          Error messages; empty if the database is valid.
		"""
		if messages := _SchemaMessages(self._database, database):
			return messages

		repository = database["repository"]
		prefix = repository["prefix"]
		if repository["name"] != fileName:
			messages.append(f"integrity: repository.name '{repository['name']}' does not match the file name '{fileName}'")
		entry = index.get("repositories", {}).get(prefix)
		if entry is None or entry.get("name") != repository["name"]:
			messages.append(f"integrity: repositories.yaml doesn't register '{repository['name']}' with prefix {prefix}")

		items = [item for section in ("findings", "todos", "questions") for item in database[section]]
		ids = [item["id"] for item in items]
		idSet = set(ids)

		seen: set[str] = set()
		for itemId in ids:
			if itemId in seen:
				messages.append(f"integrity: duplicate ID {itemId}")
			seen.add(itemId)

		maxNumber = {"finding": 0, "question": 0}
		for itemId in ids:
			parsed = ItemId.Parse(itemId)
			if parsed.Prefix != prefix:
				messages.append(f"integrity: {itemId}: prefix doesn't match the repository prefix {prefix}")
			maxNumber[parsed.CounterKey] = max(maxNumber[parsed.CounterKey], parsed.Number)
		for key, highest in maxNumber.items():
			if database["next-number"][key] <= highest:
				messages.append(f"integrity: next-number.{key} = {database['next-number'][key]} must be greater than {highest}")

		for item in items:
			itemId = item["id"]
			for relatedId in item.get("related-ids", []):
				relatedPrefix = ItemId.Parse(relatedId).Prefix
				if relatedId == itemId:
					messages.append(f"integrity: {itemId} relates to itself")
				elif relatedPrefix == prefix:
					if relatedId not in idSet:
						messages.append(f"integrity: {itemId}: related ID {relatedId} does not exist")
				elif (other := foreignIds(relatedPrefix)) is None:
					messages.append(f"integrity: {itemId}: related ID {relatedId} has an unknown repository prefix")
				elif relatedId not in other:
					messages.append(f"integrity: {itemId}: related ID {relatedId} does not exist in its repository")

			labels = {label for label, proposal in item.get("proposals", {}).items() if not proposal.get("withdrawn", False)}
			for key in ("recommended", "chosen"):
				if (label := item.get(key)) is not None and label not in labels:
					messages.append(f"integrity: {itemId}: {key} proposal {label} does not exist or is withdrawn")

			urls = [pipeline["url"] for pipeline in item.get("pipelines", [])]
			for url in {url for url in urls if urls.count(url) > 1}:
				messages.append(f"integrity: {itemId}: pipeline {url} is listed twice")

		return messages
