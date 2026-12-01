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
Output formats of the read commands, and a plain text table.
"""
from typing                import Iterable

from pyTooling.Decorators  import export, readonly
from pyTooling.MetaClasses import ExtendedType

from pyFindings.Model      import Vocabulary


@export
class OutputFormat(Vocabulary):
	"""
	All output formats the writers of the command line interface know.

	A command declares the formats it offers as an enumeration of its own - :class:`ItemListFormat`, :class:`ItemFormat`,
	... - whose ``DEFAULT`` is the format used if ``--format`` isn't given. Its members carry the values of the members
	here, so ``OutputFormat(member)`` converts them.
	"""

	Table =    "table"  #: One line per entry, aligned columns; for humans.
	Ids =      "ids"    #: One ID per line; for scripts.
	JSON =     "json"   #: JSON; for ``jq`` and other programs.
	YAML =     "yaml"   #: YAML in the layout of the data files.
	Markdown = "md"     #: Markdown sections, ready to present.


@export
class SummaryFormat(Vocabulary):
	"""Output formats of ``labels``, ``repos`` and ``stats``."""

	Table = "table"  #: Aligned columns; for humans.
	JSON =  "json"   #: JSON; for ``jq`` and other programs.

	DEFAULT = Table  #: Format if ``--format`` isn't given.


@export
class ItemListFormat(Vocabulary):
	"""Output formats of ``list`` and ``rollouts``."""

	Table =    "table"  #: One line per item; for humans.
	Ids =      "ids"    #: One ID per line; for scripts.
	JSON =     "json"   #: JSON; for ``jq`` and other programs.
	YAML =     "yaml"   #: YAML in the layout of the data files.
	Markdown = "md"     #: Markdown sections, ready to present.

	DEFAULT =  Table    #: Format if ``--format`` isn't given.


@export
class ItemFormat(Vocabulary):
	"""Output formats of ``show``."""

	YAML =     "yaml"  #: YAML in the layout of the data files.
	JSON =     "json"  #: JSON; for ``jq`` and other programs.
	Markdown = "md"    #: Markdown sections, ready to present.

	DEFAULT =  YAML    #: Format if ``--format`` isn't given.


@export
class QuestionListFormat(Vocabulary):
	"""Output formats of ``open-questions``."""

	Markdown = "md"     #: Markdown sections, ready to present.
	Table =    "table"  #: One line per question; for humans.
	Ids =      "ids"    #: One ID per line; for scripts.
	JSON =     "json"   #: JSON; for ``jq`` and other programs.
	YAML =     "yaml"   #: YAML in the layout of the data files.

	DEFAULT =  Markdown  #: Format if ``--format`` isn't given.


@export
class PipelineListFormat(Vocabulary):
	"""Output formats of ``pipelines``."""

	Table = "table"  #: One line per pipeline run; for humans.
	JSON =  "json"   #: JSON; for ``jq`` and other programs.
	YAML =  "yaml"   #: YAML.

	DEFAULT = Table  #: Format if ``--format`` isn't given.


@export
class TextTable(metaclass=ExtendedType, slots=True):
	"""
	A left-aligned text table. The last column isn't padded, so long titles don't produce trailing blanks.

	.. admonition:: Missing in pyTooling 10.4.0

	   pyTooling 10.4.0 has the table data model :mod:`pyTooling.Table` with renderers for Markdown and
	   reStructuredText, but none for plain text in a terminal. Replace this class once pyTooling provides it, see
	   :gh:`pyTooling#768 <pyTooling/pyTooling/issues/768>` and the draft :gh:`pyTooling#772 <pyTooling/pyTooling/pull/772>`.

	.. admonition:: ``example.py``

	   .. code-block:: python

	      table = TextTable("ID", "TITLE")
	      table.AddRow("VM1", "A finding")
	      print(table)
	"""

	_header: tuple[str, ...]        #: Column titles.
	_rows:   list[tuple[str, ...]]  #: The rows.

	def __init__(self, *header: str) -> None:
		"""
		Initializes an empty table.

		:param header:      Column titles.
		:raises ValueError: If no column title is given.
		"""
		if len(header) == 0:
			raise ValueError("Parameter 'header' is empty.")

		self._header = header
		self._rows =   []

	@readonly
	def Rows(self) -> list[tuple[str, ...]]:
		"""
		Read-only property to access the rows (:attr:`_rows`).

		:returns: The rows.
		"""
		return self._rows

	def AddRow(self, *cells: str) -> None:
		"""
		Append a row.

		:param cells:       One text per column.
		:raises ValueError: If the number of cells differs from the number of columns.
		"""
		if len(cells) != len(self._header):
			ex = ValueError(f"Parameter 'cells' has not {len(self._header)} values.")
			ex.add_note(f"Got {len(cells)} values.")
			raise ex

		self._rows.append(cells)

	def AddRows(self, rows: Iterable[tuple[str, ...]]) -> None:
		"""
		Append rows.

		:param rows: The rows.
		"""
		for row in rows:
			self.AddRow(*row)

	def __len__(self) -> int:
		"""
		Return the number of rows.

		:returns: Number of rows, without the header.
		"""
		return len(self._rows)

	def __str__(self) -> str:
		"""
		Format the table.

		:returns: Header and rows, one line each.
		"""
		lines = [self._header, *self._rows]
		widths = [max(len(line[column]) for line in lines) for column in range(len(self._header) - 1)]

		return "\n".join(
			"  ".join([cell.ljust(width) for cell, width in zip(line, widths)] + [line[-1]]).rstrip()
			for line in lines
		)
