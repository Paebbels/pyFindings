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
__version__ =           "0.3.0"
__keywords__ =          ["findings", "todos", "questions", "Claude Code", "AI agents", "YAML"]
__project_url__ =       "https://github.com/Paebbels/pyFindings"
__documentation_url__ = "https://Paebbels.github.io/pyFindings"
__issue_tracker_url__ = "https://GitHub.com/Paebbels/pyFindings/issues"

FORMAT_VERSION = "1.0"   #: Version of the YAML file formats written by this package.


class FindingsError(Exception):
	"""
	Base-exception of this package.

	The message is shown to the user as ``findings: error: <message>``; notes added with :meth:`add_note` follow on
	separate lines.
	"""
