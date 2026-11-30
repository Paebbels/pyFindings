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
"""Sphinx configuration of the pyFindings documentation."""
from sys      import path as sys_path
from os.path  import abspath
from pathlib  import Path
from json     import loads
from textwrap import dedent

from pyTooling.Packaging import extractVersionInformation

# ==============================================================================
# Project configuration
# ==============================================================================
githubNamespace = "Paebbels"
githubProject = pythonProject = "pyFindings"
directoryName = pythonProject.replace('.', '/')


# ==============================================================================
# Project paths
# ==============================================================================
ROOT = Path(__file__).resolve().parent

sys_path.insert(0, abspath("."))
sys_path.insert(0, abspath(".."))
sys_path.insert(0, abspath(f"../{directoryName}"))


# ==============================================================================
# Project information and versioning
# ==============================================================================
packageInformationFile = Path(f"../{directoryName}/__init__.py")
versionInformation = extractVersionInformation(packageInformationFile)

project =   pythonProject
author =    versionInformation.Author
copyright = versionInformation.Copyright
version =   ".".join(versionInformation.Version.split(".")[:2])  # e.g. 2.3    The short X.Y version.
release =   versionInformation.Version


# ==============================================================================
# Miscellaneous settings
# ==============================================================================
master_doc = "index"

templates_path = ["_templates"]

exclude_patterns = [
	"_build",
	"_theme",
	"Thumbs.db",
	".DS_Store"
]

pygments_style = "manni"


# ==============================================================================
# Restructured Text settings
# ==============================================================================
prologPath = Path("prolog.inc")
try:
	with prologPath.open("r", encoding="utf-8") as fileHandle:
		rst_prolog = fileHandle.read()
except Exception as ex:
	print(f"[ERROR:] While reading '{prologPath}'.")
	print(ex)
	rst_prolog = ""


# ==============================================================================
# Options for HTML output
# ==============================================================================
html_context = {}
ctx = ROOT / "context.json"
if ctx.is_file():
	html_context.update(loads(ctx.open('r').read()))

html_theme = "sphinx_rtd_theme"
html_theme_options = {
	"vcs_pageview_mode": 'blob',
	"navigation_depth": 5,
}

html_static_path = ["_static"]

# Files served verbatim at the root of the published documentation, so a schema has a stable URL - its '$id' - that
# doesn't move when the documentation's page structure does. Every schema the package ships is served under
# 'Schemas/', the schema URL prefix, next to the pages describing them.
html_extra_path = ["_extra"]

_resourceDirectory = ROOT / f"../{directoryName}/Resources"
_schemaDirectory =   ROOT / "_extra/Schemas"
_schemaDirectory.mkdir(parents=True, exist_ok=True)
for _schemaFile in _resourceDirectory.glob("*.schema.json"):
	_schemaFile.copy(_schemaDirectory / _schemaFile.name)

htmlhelp_basename = f"{project}Doc"

html_last_updated_fmt = "%d.%m.%Y"

modindex_common_prefix = [
	f"{project}."
]


# ==============================================================================
# Options for LaTeX / PDF output
# ==============================================================================
latex_engine = "lualatex"
latex_use_xindy = False
latex_elements = {
	"papersize":   "a4paper",
	"pointsize":   "10pt",
	"inputenc":    "",
	"utf8extra":   "",
	"polyglossia": "",
	"babel":      r"\usepackage[english]{babel}",
	"fontenc":    r"\usepackage{fontspec}",
	"fontpkg":    dedent("""\
		\\usepackage[fontfamily=libertinus]{pytooling}
	"""),
	"passoptionstopackages": dedent("""\
		\\PassOptionsToPackage{verbatimvisiblespace=\\ }{sphinx}
	"""),
	"makeindex":  r"\usepackage[columns=1]{idxlayout}\makeindex",
	"printindex": r"\def\twocolumn[#1]{#1}\printindex",
}

latex_documents = [
	( master_doc,
		f"{pythonProject}.tex",
		f"The {pythonProject} Documentation",
		"Patrick Lehmann",
		"manual"
	),
]


# ==============================================================================
# Extensions
# ==============================================================================
extensions = [
	"sphinx.ext.autodoc",
	"sphinx.ext.extlinks",
	"sphinx.ext.intersphinx",
	"sphinx.ext.inheritance_diagram",
	"sphinx.ext.todo",
	"sphinx.ext.graphviz",
	"sphinx.ext.mathjax",
	"sphinx.ext.ifconfig",
	"sphinx.ext.viewcode",
	"sphinxcontrib.mermaid",
	"sphinx_design",
	"sphinx_copybutton",
	"sphinx_autodoc_typehints",
	"autoapi.sphinx",
	"pyTooling.Sphinx",
]


# ==============================================================================
# Sphinx.Ext.InterSphinx
# ==============================================================================
intersphinx_mapping = {
	"python": ("https://docs.python.org/3", None),
	"pyTool": ("https://pyTooling.github.io/pyTooling/", None),
}


# ==============================================================================
# Sphinx.Ext.AutoDoc
# ==============================================================================
autodoc_member_order = "bysource"       # alphabetical, groupwise, bysource
autodoc_typehints = "both"


# ==============================================================================
# AutoAPI.Sphinx
# ==============================================================================
autoapi_modules = {
	f"{pythonProject}":  {
		"template": "module",
		"output": pythonProject,
		"override": True
	}
}


# ==============================================================================
# Sphinx.Ext.ExtLinks
# ==============================================================================
extlinks = {
	"gh":          ("https://GitHub.com/%s", "%s"),
	"ghissue":     (f"https://GitHub.com/{githubNamespace}/{project}/issues/%s", "issue #%s"),
	"ghpull":      (f"https://GitHub.com/{githubNamespace}/{project}/pull/%s", "pull request #%s"),
	"ghsrc":       (f"https://GitHub.com/{githubNamespace}/{project}/blob/main/%s", None),
	"pypi":        ("https://PyPI.org/project/%s", "%s"),
	"wiki":        ("https://en.wikipedia.org/wiki/%s", None),
}


# ==============================================================================
# Sphinx.Ext.Graphviz, Mermaid, InheritanceDiagram, ToDo
# ==============================================================================
graphviz_output_format = "svg"

mermaid_params = [
	'--backgroundColor', 'transparent',
]
mermaid_verbose = True

inheritance_node_attrs = {
	"color": "dodgerblue1",
	"style": "filled"
}

todo_include_todos = True
todo_link_only = True


# ==============================================================================
# pyTooling.Sphinx - dependency tables
# ==============================================================================
pyTooling_Dependency_Requirements = {
	"package":       {"file":      "../requirements.txt"},
	"testing":       {"file":      "../tests/requirements.txt"},
	"documentation": {"file":      "requirements.txt"},
	"packaging":     {"pyproject": True},
}
pyTooling_Dependency_PackageOverrides = "Dependency.PackageOverrides.yaml"


# ==============================================================================
# pyTooling.Sphinx - reports of domain 'report'
# ==============================================================================
pyTooling_Unittest_Testsuites = {
	"src": {
		"name":        f"{project}",
		"xml_report":  "../report/unit/unittest.xml",
	}
}
pyTooling_CodeCoverage_Packages = {
	"src": {
		"name":        f"{project}",
		"json_report": "../report/coverage/coverage.json",
		"sources":     "..",
		"pages":       "coverage/src",
		"fail_below":  80,
		"levels":      "default"
	}
}
pyTooling_DocCoverage_Packages = {
	"src": {
		"name":       f"{project}",
		"directory":  f"../{directoryName}",
		"pages":      "doccoverage/src",
		"fail_below": 80,
		"levels":     "default"
	}
}
