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
An exclusive lock on a file, shared by cooperating processes, with a timeout.

The standard library offers the operating system's lock (:func:`fcntl.flock`), which either blocks forever or fails
at once. :class:`FileLock` adds what a command line program needs: wait for another process, but not forever.

Written in pyTooling's style, so it can move there later (see :gh:`pyTooling#765 <pyTooling/pyTooling/issues/765>`).
Missing up to pyTooling 10.3.0; remove this module once the minimum pyTooling version provides it.

.. note::

   POSIX only, as :mod:`fcntl` is.
"""
from fcntl                 import LOCK_EX, LOCK_NB, LOCK_UN, flock
from io                    import TextIOWrapper
from pathlib               import Path
from time                  import monotonic, sleep
from types                 import TracebackType
from typing                import ClassVar, Optional as Nullable, Self

from pyTooling.Common      import getFullyQualifiedName
from pyTooling.Decorators  import export, readonly
from pyTooling.Exceptions  import ExceptionBase
from pyTooling.MetaClasses import ExtendedType


@export
class FileLockError(ExceptionBase):
	"""
	The exception is raised if a lock isn't acquired before the timeout ends.
	"""


@export
class FileLock(metaclass=ExtendedType, slots=True):
	"""
	A context manager holding an exclusive lock on a file while the context is entered.

	The lock file is created if it doesn't exist, and is never removed: removing it would let a second process lock a
	new file while the first still holds the old one.

	.. admonition:: ``example.py``

	   .. code-block:: python

	      with FileLock(Path(".findings/.findings.lock"), timeout=10.0):
	        ...  # only one process at a time gets here
	"""

	POLLING_INTERVAL: ClassVar[float] = 0.05  #: Seconds between two attempts to acquire the lock.

	_path:    Path                     #: The lock file.
	_timeout: float                    #: Seconds to wait for another process.
	_file:    Nullable[TextIOWrapper]  #: The open lock file while the lock is held.

	def __init__(self, path: Path, timeout: float = 10.0) -> None:
		"""
		Initializes a file lock; it is acquired when the context is entered.

		:param path:        The lock file.
		:param timeout:     Optional, seconds to wait for another process holding the lock. Default: ``10.0``.
		:raises ValueError: If parameter 'path' is None.
		:raises TypeError:  If parameter 'path' is not of type :class:`~pathlib.Path`.
		:raises ValueError: If parameter 'timeout' is None.
		:raises TypeError:  If parameter 'timeout' is not of type :class:`float` or :class:`int`.
		:raises ValueError: If parameter 'timeout' is negative.
		"""
		if path is None:
			raise ValueError("Parameter 'path' is None.")
		elif not isinstance(path, Path):
			ex = TypeError("Parameter 'path' is not of type 'Path'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(path)}'.")
			raise ex

		if timeout is None:
			raise ValueError("Parameter 'timeout' is None.")
		elif not isinstance(timeout, (float, int)):
			ex = TypeError("Parameter 'timeout' is not of type 'float' or 'int'.")
			ex.add_note(f"Got type '{getFullyQualifiedName(timeout)}'.")
			raise ex
		elif timeout < 0:
			ex = ValueError("Parameter 'timeout' is negative.")
			ex.add_note(f"Got value '{timeout}'.")
			raise ex

		self._path =    path
		self._timeout = float(timeout)
		self._file =    None

	@readonly
	def Path(self) -> Path:
		"""
		Read-only property to access the lock file (:attr:`_path`).

		:returns: The lock file.
		"""
		return self._path

	@readonly
	def Timeout(self) -> float:
		"""
		Read-only property to access the seconds to wait for another process (:attr:`_timeout`).

		:returns: The timeout.
		"""
		return self._timeout

	@readonly
	def IsLocked(self) -> bool:
		"""
		Read-only property telling whether this object holds the lock.

		:returns: ``True``, while the context is entered.
		"""
		return self._file is not None

	def __enter__(self) -> Self:
		"""
		Enter the context and acquire the lock, waiting at most :attr:`Timeout` seconds.

		:returns:              The lock.
		:raises FileLockError: If another process holds the lock for longer than the timeout.
		"""
		file = self._path.open("a")
		deadline = monotonic() + self._timeout
		while True:
			try:
				flock(file, LOCK_EX | LOCK_NB)
				break
			except BlockingIOError as cause:
				if monotonic() >= deadline:
					file.close()
					ex = FileLockError(f"Lock '{self._path}' is held by another process.")
					ex.add_note(f"Waited {self._timeout} seconds.")
					raise ex from cause

				sleep(self.POLLING_INTERVAL)

		self._file = file

		return self

	def __exit__(
		self,
		exc_type: Nullable[type[BaseException]] = None,
		exc_val:  Nullable[BaseException] = None,
		exc_tb:   Nullable[TracebackType] = None
	) -> Nullable[bool]:
		"""
		Exit the context and release the lock.

		:param exc_type: Optional, exception type.
		:param exc_val:  Optional, exception instance.
		:param exc_tb:   Optional, exception's traceback.
		:returns:        ``None``, so an exception raised in the context propagates.
		"""
		if self._file is not None:
			flock(self._file, LOCK_UN)
			self._file.close()
			self._file = None

		return None
