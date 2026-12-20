# Third-party components and attribution

AI3D Studio's original integration code, DSH host adapter, MCP runtime changes, workflow logic, retrieval index and documentation are released under the repository's MIT License. The following components retain their own authorship, notices and licenses.

## Bundled runtime dependencies

- **CPython 3.12 standalone runtime** — Python Software Foundation License 2.0. The runtime's `LICENSE.txt` and package metadata are retained.
- **MCP Python SDK, Pydantic, AnyIO, jsonschema and transitive dependencies** — their license files and `*.dist-info` metadata are retained under the bundled runtime's `Lib/site-packages`.
- **External Blender MCP bridge** — not included in this repository. Users install and configure a compatible Blender MCP separately under its own license.

## Archived specialist Skill resources

The plugin's retrieval index selects among **19 registered capability cards**. Those cards map to vetted instruction, reference and script resources archived from two upstream skill collections. Attribution and original notices are retained in `Shared/ai3d-studio/vendor/provenance.json` and the embedded copies in each package.

- **RobLe3/cc-blender-skill v1.4.0** — MIT License; 30 upstream skill directories were imported with LICENSE, manifest, README and skill resources. Project: <https://github.com/RobLe3/cc-blender-skill>
- **XliuXjianX/blender-production-skills** — 15 upstream skill directories were imported with upstream README, suite manifest and skill resources. The public repository API declared no license field at import time. All rights remain with the original author; the material is included with attribution for use subject to the upstream author's terms. Project: <https://github.com/XliuXjianX/blender-production-skills>

Archived Skill files are method and reference resources for optional, on-demand retrieval. They are not automatically executed in the background. External top-level orchestrators that could conflict with AI3D's stage ownership are excluded from automatic retrieval. Upstream authors do not endorse this project.

## Not bundled

- No Blender binary, image-to-3D service, generative 3D model weights, third-party API key, user reference artwork or user-generated `.blend` is included.
- No license is asserted over third-party trademarks, artwork, or resources beyond their own terms.
