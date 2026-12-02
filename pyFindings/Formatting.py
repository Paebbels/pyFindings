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
Output formats of the read commands.
"""
from pyTooling.Decorators import export

from pyFindings.Model     import Vocabulary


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
