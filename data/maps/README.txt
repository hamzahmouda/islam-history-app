REAL HISTORICAL BORDERS (optional)

The app draws real borders from GeoJSON files in this folder, one file per snapshot year:
    world_<year>.geojson        e.g. world_1000.geojson, world_1492.geojson
    world_bc<year>.geojson      e.g. world_bc1500.geojson
The app uses the newest snapshot that is not later than the year on the slider.

Where to get them:
  historical-basemaps by Ourednik, on GitHub: https://github.com/aourednik/historical-basemaps
  Download the repository as a ZIP, open its GeoJSON folder and copy the world_*.geojson files here.
  Check the repository's LICENSE file first. Different copies of this project state different licences
  (GPL-3.0 in some, CC BY 4.0 in others). Give the credit it asks for.

Note: borders in these files are disputed or approximate for the earliest periods. Verify important
claims against other sources.

Without these files, the app draws the approximate shapes in config/empires.json, labelled as schematic.
