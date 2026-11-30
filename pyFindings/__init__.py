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
A per-repository database of findings, todos and questions, stored as YAML files.

The data directory (see :class:`~pyFindings.Workspace.Workspace`) holds:

* ``repositories.yaml`` - the index mapping ID prefixes to repositories,
* ``<repo>.findings.yaml`` - one database per repository,
* ``<repo>.archive.yaml`` - items moved away by :meth:`~pyFindings.Workspace.Workspace.Renumber`.

IDs carry the repository prefix: ``VM23`` is a finding or todo (one shared counter), ``VM-Q15`` a question.
"""
__author__ =            "Patrick Lehmann"
__email__ =             "Paebbels@gmail.com"
__copyright__ =         "2026-2026, Patrick Lehmann"
__license__ =           "Apache License, Version 2.0"
__version__ =           "0.1.0"
__keywords__ =          ["findings", "todos", "questions", "Claude Code", "AI agents", "YAML"]
__project_url__ =       "https://github.com/Paebbels/pyFindings"
__documentation_url__ = "https://Paebbels.github.io/pyFindings"
__issue_tracker_url__ = "https://GitHub.com/Paebbels/pyFindings/issues"


from pyTooling.Decorators import export
from pyTooling.Exceptions import ExceptionBase


@export
class FindingsException(ExceptionBase):
	"""
	Base-exception of all exceptions raised by pyFindings.

	The program reports such an exception as an error: the message, then each note added with :meth:`add_note` on a
	line of its own. A note says what was given or how to fix the problem.
	"""


@export
class DataDirectoryError(FindingsException):
	"""
	The exception is raised if the data directory or one of its files can't be found, read, locked or written.
	"""


@export
class FileFormatError(FindingsException):
	"""
	The exception is raised if a data file isn't YAML, has no mapping at its root, or states an unknown structure
	version.
	"""


@export
class RepositoryError(FindingsException):
	"""
	The exception is raised if a repository or prefix is unknown, or can't be registered.
	"""


@export
class ItemError(FindingsException):
	"""
	The exception is raised if an item, proposal or pipeline doesn't exist, or an operation doesn't apply to it.
	"""


@export
class InvalidValueError(FindingsException, ValueError):
	"""
	The exception is raised if a value given by a user - a title, a status, a priority - is not allowed.

	It belongs to the user interface and the operations of :class:`~pyFindings.Workspace.Workspace`. The data model
	(:mod:`~pyFindings.Model`, :mod:`~pyFindings.Item`, :mod:`~pyFindings.Database`) raises a plain :exc:`ValueError`
	instead; the command line interface converts it into this exception, keeping message and notes.
	"""


@export
class ValidationError(FindingsException):
	"""
	The exception is raised if a change would make a data file invalid. Nothing is written then.

	Each problem found is attached as a note.
	"""
