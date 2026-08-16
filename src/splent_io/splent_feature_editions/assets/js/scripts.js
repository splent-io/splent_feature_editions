// Entry point for splent_feature_editions frontend assets.
// Add your JavaScript here. Webpack compiles this into assets/dist/splent_feature_editions.bundle.js
//
// To load the compiled bundle in the product layout, register it in hooks.py:
//
//   from splent_framework.hooks.template_hooks import register_template_hook
//   from flask import url_for
//
//   def editions_scripts():
//       return '<script src="' + url_for("editions.assets", subfolder="dist", filename="splent_feature_editions.bundle.js") + '"></script>'
//
//   register_template_hook("layout.scripts", editions_scripts)
