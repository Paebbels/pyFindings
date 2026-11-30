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
Output formats of the read commands: table, IDs, JSON, YAML and Markdown.
"""
from json   import dumps
from typing import Any, Iterable, Mapping, Sequence

from pyTooling.Decorators import export
from ruamel.yaml.comments import CommentedSeq

from pyFindings         import FindingsError
from pyFindings.Model   import IsClosed
from pyFindings.Storage import DumpYAMLString, ToPlain

ITEM_FORMATS = ("table", "ids", "json", "yaml", "md")   #: Formats of item lists.


def _Table(header: tuple[str, ...], rows: Iterable[tuple[str, ...]], empty: str) -> str:
	"""
	Format rows as a left-aligned text table; the last column isn't padded.

	:param header: Column titles.
	:param rows:   The rows.
	:param empty:  Text shown instead of a table without rows.
	:returns:      The table.
	"""
	rows = list(rows)
	if not rows:
		return empty
	widths = [max(len(row[column]) for row in [header, *rows]) for column in range(len(header) - 1)]
	lines = []
	for row in [header, *rows]:
		cells = [cell.ljust(width) for cell, width in zip(row, widths)] + [row[-1]]
		lines.append("  ".join(cells).rstrip())
	return "\n".join(lines)


def _Indent(text: str) -> str:
	"""
	Indent continuation lines for a Markdown list item.

	:param text: The text.
	:returns:    The text with every line after the first indented by two spaces.
	"""
	return text.rstrip("\n").replace("\n", "\n  ")


@export
def FormatItems(items: Sequence[Mapping[str, Any]], format: str) -> str:
	"""
	Format a list of items.

	:param items:          The items.
	:param format:         ``table``, ``ids``, ``json``, ``yaml`` or ``md``.
	:returns:              The formatted text.
	:raises FindingsError: For an unknown format.
	"""
	if format == "table":
		rows = (
			(str(item["id"]), str(item["priority"]), str(item["status"]),
			 str(item["title"]) + (f"  [{', '.join(item['labels'])}]" if item.get("labels") else ""))
			for item in items
		)
		return _Table(("ID", "PRIORITY", "STATUS", "TITLE"), rows, "(no items)")
	elif format == "ids":
		return "\n".join(str(item["id"]) for item in items)
	elif format == "json":
		return dumps(ToPlain(items), indent=2, ensure_ascii=False)
	elif format == "yaml":
		sequence = CommentedSeq(items)
		sequence.fa.set_block_style()
		return DumpYAMLString(sequence).rstrip("\n") if items else "[]"
	elif format == "md":
		return "\n\n".join(_Markdown(ToPlain(item)) for item in items)

	raise FindingsError(f"Unknown format '{format}' - use one of: {', '.join(ITEM_FORMATS)}.")


def _Markdown(item: dict[str, Any]) -> str:
	"""
	Format one item as a Markdown section.

	:param item: The item as plain data.
	:returns:    The Markdown text.
	"""
	facts = [str(item["status"]), f"priority {item['priority']}"]
	if item.get("labels"):
		facts.append(f"labels: {', '.join(item['labels'])}")
	if item.get("last-asked-at"):
		facts.append(f"asked {item.get('ask-count', 0)}x, last {item['last-asked-at']}")

	parts = [f"### {item['id']}: {item['title']}", f"*{', '.join(facts)}*"]
	if item.get("description"):
		parts.append(item["description"].rstrip("\n"))

	if proposals := item.get("proposals"):
		lines = ["**Proposals**", ""]
		for label, proposal in proposals.items():
			note = " *(withdrawn)*" if proposal.get("withdrawn") else " *(recommended)*" if label == item.get("recommended") else ""
			lines.append(f"- **{label}**: {proposal['title']}{note}")
			if proposal.get("description"):
				lines.append(f"  {_Indent(proposal['description'])}")
		parts.append("\n".join(lines))
	if item.get("recommendation"):
		parts.append(f"**Recommendation ({item.get('recommended', '?')}):** {item['recommendation'].rstrip()}")
	if item.get("answer") or item.get("chosen"):
		chosen = f": proposal {item['chosen']}" if item.get("chosen") else ""
		answer = f"**Answer** ({item.get('answered-by', '?')}, {item.get('answered-at', '?')}){chosen}"
		if item.get("answer"):
			answer += f"\n\n{item['answer'].rstrip()}"
		parts.append(answer)

	if pipelines := item.get("pipelines"):
		lines = ["**Pipelines**", ""]
		for pipeline in pipelines:
			action = f" -> {pipeline['next-action']}" if pipeline.get("next-action") else ""
			lines.append(f"- {pipeline['result']}{action}: {pipeline['url']} (checked {pipeline['checked-at']})")
			if pipeline.get("comment"):
				lines.append(f"  {_Indent(pipeline['comment'])}")
		parts.append("\n".join(lines))

	references = []
	if item.get("locations"):
		references.append("Locations: " + ", ".join(f"`{location}`" for location in item["locations"]))
	for key, title in (("related-ids", "Related"), ("related-issues", "Issues"), ("related-pullrequests", "PRs")):
		if item.get(key):
			references.append(f"{title}: {', '.join(item[key])}")
	if references:
		parts.append("\n".join(references))

	return "\n\n".join(parts)


@export
def FormatPipelines(rows: list[dict[str, Any]], format: str) -> str:
	"""
	Format pipeline runs, one row per run.

	:param rows:           Pipeline entries as plain data, each with the owning item's ``id``.
	:param format:         ``table``, ``json`` or ``yaml``.
	:returns:              The formatted text.
	:raises FindingsError: For an unknown format.
	"""
	if format == "table":
		return _Table(
			("ID", "RESULT", "NEXT", "CHECKED", "URL"),
			((row["id"], row["result"], row.get("next-action", "-"), row["checked-at"], row["url"]) for row in rows),
			"(no pipelines)",
		)
	elif format == "json":
		return dumps(rows, indent=2, ensure_ascii=False)
	elif format == "yaml":
		return DumpYAMLString(rows).rstrip("\n") if rows else "[]"
	raise FindingsError(f"Unknown format '{format}' - use table, json or yaml.")


@export
def FormatRepositories(repositories: Mapping[str, Any], format: str) -> str:
	"""
	Format the repository index.

	:param repositories:   Prefix to repository entry.
	:param format:         ``table`` or ``json``.
	:returns:              The formatted text.
	:raises FindingsError: For an unknown format.
	"""
	if format == "table":
		return _Table(
			("PREFIX", "REPOSITORY", "PATH"),
			((str(prefix), str(entry["name"]), str(entry.get("path", ""))) for prefix, entry in sorted(repositories.items())),
			"(no repositories registered)",
		)
	elif format == "json":
		return dumps(ToPlain(repositories), indent=2, ensure_ascii=False)
	raise FindingsError(f"Unknown format '{format}' - use table or json.")


@export
def FormatStats(database: Mapping[str, Any]) -> str:
	"""
	Summarize a database: counters and items per kind and status.

	:param database: The database as plain data.
	:returns:        The summary.
	"""
	prefix = database["repository"]["prefix"]
	numbers = database["next-number"]
	lines = [f"{prefix} {database['repository']['name']}  (next {prefix}{numbers['finding']}, {prefix}-Q{numbers['question']})"]
	for section in ("findings", "todos", "questions"):
		items = database.get(section) or []
		open = sum(1 for item in items if not IsClosed(item))
		statuses: dict[str, int] = {}
		for item in items:
			statuses[item["status"]] = statuses.get(item["status"], 0) + 1
		detail = f"  ({', '.join(f'{status}={count}' for status, count in statuses.items())})" if statuses else ""
		lines.append(f"  {(section + ':').ljust(11)} {len(items)} total, {open} open{detail}")
	return "\n".join(lines)
