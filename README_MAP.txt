WHAT IS NEW
- A map under the timeline. It shows every empire in config/empires.json (19 states from the
  Sasanians to Saudi Arabia). The map and the timeline are linked:
  * Click a period on the timeline: the map jumps to the middle of that period.
  * Move the year slider, or click the timeline ruler: the red line on the timeline follows,
    and the map shows the empires active in that year.
  * Play (▶) moves through the years automatically.
  * Click an empire on the map or in the lists: the timeline and the map go to its time and place.
- Active empires are drawn in colour; inactive capitals are faded dots.

IMPORTANT ABOUT THE BOUNDARIES
- Only 8 empires have a drawn area (Sasanian, Rashidun, Umayyad, Abbasid, Fatimid, Ottoman,
  Safavid, Mughal). These shapes are rough, hand-made approximations of the peak extent,
  not surveyed borders. Every shape is labelled "Schematic boundaries, approximate".
- The other empires show only their capital.
- To add accurate borders, replace the "geometry" field of an empire in config/empires.json
  with a GeoJSON Polygon or MultiPolygon (coordinates are [longitude, latitude]).
  Reputable historical-atlas sources exist; check their licence before using them.

FILES
- config/empires.json    (new)
- templates/index.html   (replace)
- app.py                 (replace; adds /api/empires)
- config/timeline.json   (unchanged)

NEEDS THE INTERNET
- The map uses Leaflet from unpkg.com and OpenStreetMap tiles. The rest of the app works offline.
