# Stage 1 campus models

Run `./tools/blender-pipeline/build_all_stage1.sh` from the workspace. The driver
uses uv with a local Python 3.13 environment for Shapely, serializes both Blender
5.3.1 invocations with the GPU lock, then validates both models. Blender uses
its bundled NumPy. Install the workspace dependencies first and provide the
Stage 0 campus files, the private Henau campus_data.json and local Draco decoders.

Run `python tools/blender-pipeline/inspect_glbs.py` after a build to recheck the
assets. The inspector uses the project venv and launches the installed
Playwright Chromium or the executable in `CHROME_PATH`. All asset requests are
fulfilled from disk. To render optional raw-material contact sheets, set
`STAGE1_CONTACT_SHEET` to an existing absolute output directory before validation.

## Geometry conventions

- Each building origin is the source ENU center or centroid. Mesh coordinates
  are relative to this origin. The exporter converts to glTF Y-up once.
  Runtime tree records have already been converted to Three.js coordinates.
- Use node extras for identification. Multi-material glTF meshes load as groups.
  Batch by material in the engine for the draw-call budget. The report counts
  unbatched glTF primitives and verifies their actual decoded triangle totals.
- The G07 first deck includes the buried plinth. Store each deck's original
  translation and add floorIndex times 4.2 m vertically at full extension.
- The demo bypasses route around dorm footprints. Road widths are procedural
  where centerlines have no width data. Elevations, room layouts and decorative
  features are architectural interpretations. Only the source-authorized demo
  building has movable floors. The report covers geometry and asset integrity,
  with no claim of a photo survey or application performance certification.
