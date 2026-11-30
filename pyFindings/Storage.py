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
YAML input and output with :mod:`ruamel.yaml` in round-trip mode.

Round-trip mode keeps comments, key order and the style of scalars (quotes, ``|`` blocks) of the files, so a write
changes only what the operation changed.
"""
from datetime  import date, datetime, timezone
from io        import StringIO
from os        import chmod, replace
from pathlib   import Path
from tempfile  import NamedTemporaryFile
from typing    import Any, Iterable, Mapping, cast

from pyTooling.Decorators import export
from ruamel.yaml              import YAML
from ruamel.yaml.error        import YAMLError
from ruamel.yaml.comments     import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString

from pyFindings       import FindingsError
from pyFindings.Model import ITEM_KEYS, MARKDOWN_KEYS, PIPELINE_KEYS, PROPOSAL_KEYS


@export
def CreateYAML() -> YAML:
	"""
	Create a round-trip YAML processor with the layout of the database files.

	Layout: mappings indented by 2, sequence items as ``  - key: value``, no line wrapping.

	:returns: The YAML processor.
	"""
	yaml = YAML(typ="rt")
	yaml.preserve_quotes = True
	yaml.indent(mapping=2, sequence=4, offset=2)
	yaml.width = 4096
	return yaml


@export
def LoadYAML(path: Path) -> CommentedMap:
	"""
	Load a YAML file whose root is a mapping.

	:param path:           The file.
	:returns:              The root mapping.
	:raises FindingsError: If the file is missing, isn't valid YAML, or its root is not a mapping.
	"""
	try:
		with path.open(encoding="utf-8") as file:
			data = CreateYAML().load(file)
	except FileNotFoundError:
		raise FindingsError(f"'{path}' does not exist.") from None
	except YAMLError as ex:
		raise FindingsError(f"'{path}' is not valid YAML: {ex}") from None

	if not isinstance(data, CommentedMap):
		raise FindingsError(f"'{path}' must contain a YAML mapping at its root.")
	return data


@export
def LoadYAMLString(text: str) -> CommentedMap:
	"""
	Load YAML text whose root is a mapping; used for the templates of new files.

	:param text: The YAML text.
	:returns:    The root mapping.
	"""
	return cast(CommentedMap, CreateYAML().load(text))


@export
def DumpYAMLString(data: Any) -> str:
	"""
	Serialize data in the layout of the database files.

	:param data: A mapping or sequence, usually loaded with :func:`LoadYAML`.
	:returns:    The YAML text.
	"""
	stream = StringIO()
	CreateYAML().dump(data, stream)
	return stream.getvalue()


@export
def WriteFileAtomic(path: Path, text: str) -> None:
	"""
	Replace a file's content in one step.

	The text is written to a temporary file in the same directory, which then replaces the file. Readers see either
	the old or the new content, never a partial one. An existing file's permissions are kept.

	:param path: The file to write.
	:param text: The new content.
	"""
	mode = path.stat().st_mode & 0o7777 if path.exists() else 0o644
	with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
		file.write(text)
		temporary = Path(file.name)
	chmod(temporary, mode)
	replace(temporary, path)


@export
def ToPlain(value: Any) -> Any:
	"""
	Convert loaded YAML data into plain JSON-compatible Python data.

	Mappings become :class:`dict`, sequences :class:`list`, string subclasses :class:`str`, and timestamps the
	``YYYY-MM-DDTHH:MM:SSZ`` strings the files use.

	:param value: Data loaded with :func:`LoadYAML`, or a part of it.
	:returns:     The same data as plain Python values.
	"""
	if isinstance(value, Mapping):
		return {str(key): ToPlain(item) for key, item in value.items()}
	elif isinstance(value, (list, tuple)):
		return [ToPlain(item) for item in value]
	elif isinstance(value, bool):
		return bool(value)
	elif isinstance(value, int):
		return int(value)
	elif isinstance(value, float):
		return float(value)
	elif isinstance(value, datetime):
		if value.tzinfo is not None:
			value = value.astimezone(timezone.utc)
		return value.strftime("%Y-%m-%dT%H:%M:%SZ")
	elif isinstance(value, date):
		return value.isoformat()
	elif isinstance(value, str):
		return str(value)
	return value


@export
def Markdown(text: str | None) -> LiteralScalarString | None:
	"""
	Prepare Markdown text for a database file: written as a ``|`` block, ending with exactly one newline.

	:param text: The Markdown text.
	:returns:    The literal block, or ``None`` for empty text.
	"""
	if text is None or text.strip() == "":
		return None
	return cast(LiteralScalarString, LiteralScalarString(text.rstrip("\n") + "\n"))


def _IsEmpty(value: Any) -> bool:
	"""
	Check whether a value is left out of a file.

	:param value: The value.
	:returns:     ``True`` for ``None``, an empty string, an empty sequence or an empty mapping.
	"""
	if value is None:
		return True
	if isinstance(value, (str, list, tuple, Mapping)):
		return len(value) == 0
	return False


@export
def Ordered(data: Mapping[str, Any], keys: Iterable[str]) -> CommentedMap:
	"""
	Copy a mapping with its keys in a given order, dropping empty values.

	Keys not listed in ``keys`` follow in their original order.

	:param data: The mapping.
	:param keys: The preferred key order.
	:returns:    The new mapping.
	"""
	keys = tuple(keys)
	result = CommentedMap()
	for key in keys:
		if key in data and not _IsEmpty(data[key]):
			result[key] = data[key]
	for key, value in data.items():
		if key not in keys and not _IsEmpty(value):
			result[key] = value
	return result


def _BlockSeq(values: Iterable[Any]) -> CommentedSeq:
	"""
	Create a sequence written in block style (one ``- value`` per line).

	:param values: The values.
	:returns:      The sequence.
	"""
	sequence = CommentedSeq(values)
	sequence.fa.set_block_style()
	return sequence


@export
def CanonicalItem(item: Mapping[str, Any]) -> CommentedMap:
	"""
	Bring an item into the form written to a database file.

	* keys in the order of :data:`~pyFindings.Model.ITEM_KEYS`, proposals and pipelines likewise,
	* empty values dropped,
	* Markdown fields as ``|`` blocks, lists in block style.

	:param item: The item.
	:returns:    A new mapping with the item's content.
	"""
	result = Ordered(item, ITEM_KEYS)
	for key in MARKDOWN_KEYS & result.keys():
		result[key] = Markdown(result[key])

	for key in ("labels", "locations", "related-ids", "related-issues", "related-pullrequests"):
		if key in result:
			result[key] = _BlockSeq(result[key])

	if "proposals" in result:
		proposals = CommentedMap()
		for label, proposal in result["proposals"].items():
			proposal = Ordered(proposal, PROPOSAL_KEYS)
			if "description" in proposal:
				proposal["description"] = Markdown(proposal["description"])
			if proposal.get("withdrawn") is not True:
				proposal.pop("withdrawn", None)
			proposals[label] = proposal
		result["proposals"] = proposals

	if "pipelines" in result:
		pipelines = []
		for pipeline in result["pipelines"]:
			pipeline = Ordered(pipeline, PIPELINE_KEYS)
			if "comment" in pipeline:
				pipeline["comment"] = Markdown(pipeline["comment"])
			pipelines.append(pipeline)
		result["pipelines"] = _BlockSeq(pipelines)

	# Markdown() may have turned a blank text into None
	return Ordered(result, ITEM_KEYS)


@export
def BlockSequence(values: Iterable[Any]) -> CommentedSeq:
	"""
	Create a sequence written in block style.

	:param values: The values.
	:returns:      The sequence.
	"""
	return _BlockSeq(values)
