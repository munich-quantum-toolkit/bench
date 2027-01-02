# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Sphinx configuration file."""

from __future__ import annotations

from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING

import pybtex.plugin
from docutils import nodes
from pybtex.style.formatting.unsrt import Style as UnsrtStyle
from pybtex.style.template import field, href
from sphinx.util.osutil import relative_uri

if TYPE_CHECKING:
    from pybtex.database import Entry
    from pybtex.richtext import HRef
    from sphinx.application import Sphinx


ROOT = Path(__file__).parent.parent.resolve()

try:
    version = metadata.version("mqt.bench")
except ModuleNotFoundError:
    msg = "mqt.bench must be installed to build the documentation"
    raise ModuleNotFoundError(msg) from None

# Filter git details from version
release = version.split("+")[0]

project = "MQT Bench"
author = "Chair for Design Automation, TUM & Munich Quantum Software Company GmbH"
language = "en"
project_copyright = "2023 - 2026 Chair for Design Automation, TUM & 2025 - 2026 Munich Quantum Software Company GmbH"

# -- General configuration ---------------------------------------------------

master_doc = "index"

templates_path = ["_templates"]

extensions = [
    "autoapi.extension",
    "myst_nb",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinx_llm.txt",
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinxcontrib.bibtex",
    "sphinxext.opengraph",
]

pygments_style = "colorful"

modindex_common_prefix = ["mqt.bench."]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "typing_extensions": ("https://typing-extensions.readthedocs.io/en/latest/", None),
    "qiskit": ("https://docs.quantum.ibm.com/api/qiskit", None),
    "mqt": ("https://mqt.readthedocs.io/stable/", None),
    "mqt-core": ("https://mqt.readthedocs.io/projects/core/latest/", None),
}

myst_enable_extensions = [
    "amsmath",
    "colon_fence",
    "substitution",
    "deflist",
    "dollarmath",
]

myst_heading_anchors = 3

nb_execution_mode = "cache"
nb_execution_raise_on_error = True
nb_mime_priority_overrides = [
    ("llms-markdown", "text/markdown", 0),
    ("llms-markdown", "image/svg+xml", 1),
    ("llms-markdown", "image/png", 2),
    ("llms-markdown", "text/plain", 3),
]

llms_txt_markdown_docinfo = True
llms_txt_description = f"MQT Bench {release} generates quantum circuits for benchmarking quantum software tools."
# Reuse executed notebooks instead of running file-writing examples concurrently.
llms_txt_build_parallel = False
# sphinx-llm preserves the * and / signature separators as inline code.
llms_txt_suppress_unknown_node_warnings = ["abbreviation"]
markdown_anchor_sections = True
markdown_anchor_signatures = True


def _render_markdown_nodes(app: Sphinx, doctree: nodes.document, docname: str) -> None:
    """Preserve section, bibliography and image links in the Markdown pages for llms.txt."""
    if app.builder.name != "llms-markdown":
        return
    for citation in doctree.findall(nodes.citation):
        citation.replace_self(nodes.footnote("", *citation.children))
    # MyST supplies a target ID for same-page links without marking them as internal.
    for reference in doctree.findall(nodes.reference):
        if "refid" in reference:
            reference["internal"] = True
    # The Markdown pages share the HTML build's image directory.
    for image in doctree.findall(nodes.image):
        if asset := app.env.images.get(image["uri"]):
            image["uri"] = relative_uri(docname, f"_images/{asset[1]}")


def setup(app: Sphinx) -> None:
    """Adapt nodes the Markdown writer cannot render directly."""
    app.connect("doctree-resolved", _render_markdown_nodes)



def _prepare_markdown(app: Sphinx, doctree: nodes.document, _docname: str) -> None:
    """Keep signature separators and bibliography entries in the Markdown output."""
    if app.builder.name != "llms-markdown":
        return
    for node in doctree.findall(nodes.abbreviation):
        node.replace_self(node.children)
    for citation in doctree.findall(nodes.citation):
        citation.replace_self(nodes.footnote(citation.rawsource, *citation.children, **citation.attributes))


def setup(app: Sphinx) -> None:
    """Adapt nodes the Markdown builder cannot render directly."""
    app.connect("doctree-resolved", _prepare_markdown)


autosectionlabel_prefix_document = True

exclude_patterns = [
    "_build",
    "**.ipynb_checkpoints",
    "**.jupyter_cache",
    "jupyter_execute/**",
    "Thumbs.db",
    ".DS_Store",
    ".env",
    ".venv",
]


class CDAStyle(UnsrtStyle):
    """Custom style for including PDF links."""

    def format_url(self, _e: Entry) -> HRef:
        """Format URL field as a link to the PDF.

        Returns:
            The formatted URL field.
        """
        url = field("url", raw=True)
        return href()[url, "[PDF]"]


pybtex.plugin.register_plugin("pybtex.style.formatting", "cda_style", CDAStyle)

bibtex_bibfiles = ["refs.bib"]
bibtex_default_style = "cda_style"

copybutton_prompt_text = r"(?:\(venv\) )?(?:\[.*\] )?\$ "
copybutton_prompt_is_regexp = True
copybutton_line_continuation_character = "\\"

autosummary_generate = True

autoapi_dirs = ["../src/mqt"]
autoapi_python_use_implicit_namespaces = True
autoapi_root = "api"
autoapi_add_toctree_entry = False
autoapi_options = [
    "members",
    "imported-members",
    "show-inheritance",
    "special-members",
    "undoc-members",
]
autoapi_keep_files = True
add_module_names = False
toc_object_entries_show_parents = "hide"
python_use_unqualified_type_names = True
typehints_use_rtype = False
napoleon_use_rtype = False
napoleon_google_docstring = True
napoleon_numpy_docstring = False

# Private callable aliases remain useful in signatures but have no public API pages.
nitpick_ignore = [
    ("py:class", "_BenchmarkFactory"),
    ("py:class", "_DeviceFactory"),
    ("py:class", "_GatesetFactory"),
]

# -- Options for HTML output -------------------------------------------------

html_theme = "furo"
html_static_path = ["_static"]
html_css_files = [
    "custom.css",
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/fontawesome.min.css",
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/solid.min.css",
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/brands.min.css",
]
html_theme_options = {
    "light_logo": "mqt_dark.png",
    "dark_logo": "mqt_light.png",
    "source_repository": "https://github.com/munich-quantum-toolkit/bench/",
    "source_branch": "main",
    "source_directory": "docs/",
    "navigation_with_keys": True,
    "footer_icons": [
        {
            "name": "GitHub",
            "url": "https://github.com/munich-quantum-toolkit/bench/",
            "html": "",
            "class": "fa-brands fa-solid fa-github fa-2x",
        },
        {
            "name": "PyPI",
            "url": "https://pypi.org/project/mqt-bench/",
            "html": "",
            "class": "fa-brands fa-solid fa-python fa-2x",
        },
    ],
}
