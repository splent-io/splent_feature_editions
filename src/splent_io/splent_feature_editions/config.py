"""
editions feature configuration.

Injects environment variables into Flask app.config.
Add your feature's env vars here so the framework can track them.

To regenerate from source code: splent feature:inject-config splent_feature_editions
"""

import os


def inject_config(app):
    app.config.update(
        {
            # Main-nav label for the archive page. Empty keeps the default
            # "Editions" (translated). Env-only: the nav registers at init.
            "EDITIONS_NAV_LABEL": os.getenv("EDITIONS_NAV_LABEL", "").strip(),
        }
    )
