# Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
# Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Keep MQT Bench API and source links consistent for re-exported objects."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docutils import nodes
    from sphinx.application import Sphinx


def _api_links(
    app: Sphinx, pagename: str, _template: str, context: dict[str, object], _doctree: nodes.document | None
) -> None:
    """Keep source links on generated API pages and link back to the matching signature."""
    if pagename.startswith(f"{app.config.autoapi_root}/"):
        # AutoAPI generates these pages at build time. They have no source file on GitHub.
        context["theme_top_of_page_buttons"] = []
    elif pagename.startswith("_modules/"):
        # For a re-export, viewcode can pair the package page with the defining module's anchor.
        def backlink(match: re.Match[str]) -> str:
            target = app.env.domains.python_domain.objects.get(match[1])
            if target is None:
                return match[0]
            return f"{app.builder.get_relative_uri(pagename, target.docname)}#{target.node_id}"

        context["body"] = re.sub(r'(?<=class="viewcode-back" href=")[^"#]*#([\w.]+)', backlink, str(context["body"]))


def setup(app: Sphinx) -> dict[str, bool]:
    """Connect the HTML page handler."""
    app.connect("html-page-context", _api_links)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
