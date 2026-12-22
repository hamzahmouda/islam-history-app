WHAT CHANGED
- The whole page fits the screen. Timeline and map are on the left; the books filter, the empire
  lists and the answers are on the right. The page does not scroll; the answers panel scrolls inside itself.
- The map has a light background and no busy labels. Empire details open as a panel over the map.
- The map can draw real historical borders from GeoJSON files (see data/maps/README.txt).

FILES
- templates/index.html   (replace)
- app.py                 (replace; adds /api/map)
- config/timeline.json, config/empires.json   (unchanged; keep your copies)
- data/maps/             (new folder; put world_*.geojson files here for real borders)

NOTES
- The map tiles now come from CARTO's light basemap (needs internet).
- On a very small screen the layout switches to one column that scrolls.
