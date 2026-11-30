.. include:: shields.inc

.. raw:: latex

   \part{Introduction}

.. only:: html

   |  |SHIELD:svg:pyFindings-github| |SHIELD:svg:pyFindings-src-license| |SHIELD:svg:pyFindings-ghp-doc| |SHIELD:svg:pyFindings-doc-license|
   |  |SHIELD:svg:pyFindings-gha-test|

.. only:: latex

   |SHIELD:png:pyFindings-github| |SHIELD:png:pyFindings-src-license| |SHIELD:png:pyFindings-ghp-doc| |SHIELD:png:pyFindings-doc-license|
   |SHIELD:png:pyFindings-gha-test|

The pyFindings Documentation
############################

Manage findings, todos and questions raised by AI agents.


.. _GOALS:

Main Goals
**********

AI agents like Claude Code notice more than they can act on in one task: a bug next to the code they change, work
to do later, a design decision they need from a human. ``findings`` gives them, and the humans working with them, a
small local database for exactly that - one YAML file per git repository, readable and queryable with any YAML tool.

* **Findings** record what *is*: bugs, risks, smells, inconsistencies.
* **Todos** record what somebody *committed to do*, including the CI pipeline runs investigated for it.
* **Questions** record what a human has to decide, with proposals and a recommendation, so a question skipped in a
  review is asked again instead of being lost.

IDs carry the repository: ``VM23`` is a finding or todo of the repository with prefix ``VM``, ``VM-Q15`` a question.
Items relate to each other across repositories.


.. _CONTRIBUTORS:

Contributors
************

* :gh:`Patrick Lehmann <Paebbels>` (Maintainer)
* `and more... <https://GitHub.com/Paebbels/pyFindings/graphs/contributors>`__


.. _LICENSE:

License
*******

This Python package (source code) is licensed under :ref:`Apache License 2.0 <SRCLICENSE>`. |br|
The accompanying documentation is licensed under :ref:`Creative Commons - Attribution 4.0 (CC-BY 4.0) <DOCLICENSE>`.


.. toctree::
   :caption: Introduction
   :hidden:

   News
   Installation
   GettingStarted

.. raw:: latex

   \part{Main Documentation}

.. toctree::
   :caption: Main Documentation
   :hidden:

   DataModel
   Commands
   Workflows
   ClaudeCode

.. raw:: latex

   \part{References and Reports}

.. toctree::
   :caption: References and Reports
   :hidden:

   Python Class Reference <pyFindings/pyFindings>
   unittests/index
   coverage/index
   Doc. Coverage Report <doccoverage/index>
   Static Type Check Report ➚ <typing/index>

.. raw:: latex

   \part{Appendix}

.. toctree::
   :caption: Appendix
   :hidden:

   License
   Doc-License
   genindex
   Python Module Index <modindex>
