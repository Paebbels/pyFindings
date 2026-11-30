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
Command line argument attributes missing in :mod:`pyTooling.Attributes.ArgParse`.

Written in pyTooling's style, so they can move there later (see the issue draft
"Attributes.ArgParse: add a repeatable valued flag"). Missing up to pyTooling 10.3.0; remove this module once the
minimum pyTooling version provides it.
"""
from typing                                 import Any, Optional as Nullable

from pyTooling.Attributes.ArgParse.Argument import NamedAndValuedArgument
from pyTooling.Decorators                   import export


@export
class ValuedFlagList(NamedAndValuedArgument):
	"""
	Defines a switch argument with a value that may be given several times, like ``--label=bug --label=uart``.

	The handler method receives the values as a list in the given order; an empty list if the switch wasn't given.
	"""

	def __init__(
		self,
		short: Nullable[str] = None,
		long: Nullable[str] = None,
		dest: Nullable[str] = None,
		metaName: Nullable[str] = None,
		help: Nullable[str] = None
	) -> None:
		"""
		Initializes a repeatable flag argument taking a value.

		.. admonition:: ArgParse parameterization

		   :meth:`~argparse.ArgumentParser.add_argument` is called with the option strings from ``short`` and ``long``
		   as positional parameters, and with these named parameters:

		   * ``dest=dest``
		   * ``metavar=metaName``
		   * ``action="append"``
		   * ``default=[]`` (argparse copies the default before appending)
		   * ``help=help``

		:param short:    Optional, short option name including the dash, e.g. ``"-l"``. Default: ``None``.
		:param long:     Optional, long option name including the dashes, e.g. ``"--label"``. Default: ``None``.
		:param dest:     Optional, name the values are stored under in the :class:`~argparse.Namespace`. Default: ``None``.
		:param metaName: Optional, name shown for the value in the help page (``metavar``). Default: ``None``.
		:param help:     Optional, help text shown for this argument. Default: ``None``.
		"""
		args = []
		if short is not None:
			args.append(short)
		if long is not None:
			args.append(long)

		kwargs: dict[str, Any] = {
			"dest":    dest,
			"metavar": metaName,
			"action":  "append",
			"default": [],
			"help":    help,
		}
		super().__init__(*args, **kwargs)


@export
class ShortValuedFlagList(ValuedFlagList):
	"""Defines a repeatable switch argument with a value in short form like ``-l bug -l uart``."""

	def __init__(self, short: Nullable[str] = None, dest: Nullable[str] = None, metaName: Nullable[str] = None, help: Nullable[str] = None) -> None:
		"""
		Initializes a repeatable switch argument with a value in its short form.

		:param short:    Optional, short form of the option, including its dash, e.g. :pycode:`short="-l"`.
		:param dest:     Optional, name of the parameter the parsed values are passed to the handler method as.
		:param metaName: Optional, name of the value in the help page.
		:param help:     Optional, help text of the option, displayed in the help page.
		"""
		super().__init__(short, None, dest, metaName, help)


@export
class LongValuedFlagList(ValuedFlagList):
	"""Defines a repeatable switch argument with a value in long form like ``--label=bug --label=uart``."""

	def __init__(self, long: Nullable[str] = None, dest: Nullable[str] = None, metaName: Nullable[str] = None, help: Nullable[str] = None) -> None:
		"""
		Initializes a repeatable switch argument with a value in its long form.

		:param long:     Optional, long form of the option, including its dashes, e.g. :pycode:`long="--label"`.
		:param dest:     Optional, name of the parameter the parsed values are passed to the handler method as.
		:param metaName: Optional, name of the value in the help page.
		:param help:     Optional, help text of the option, displayed in the help page.
		"""
		super().__init__(None, long, dest, metaName, help)
