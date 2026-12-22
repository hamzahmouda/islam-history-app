CALIPH PROFILES (CV cards)

WHAT IS NEW
- config/caliphs.json: a profile for every caliph in the timeline (4 Rashidun, 14 Umayyad, 37 Abbasid)
  and every Ottoman sultan who held the caliphal title (29, from 1512 to 1924).
- Each profile shows: name (English and Arabic), dynasty, reign, death, capital, a short summary, and
  EVIDENCE: how many times the caliph is mentioned in your library books, in which books, and the
  passages that mention him most.
- Click a caliph in a period's detail panel, or choose one from the "Caliph profiles" list in the sidebar.
  The card appears in the answers panel. "Focus the search on this caliph" sends his name to the search.

FILES TO REPLACE
- config/caliphs.json   (new)
- app.py                (adds /api/caliphs and /api/caliph)
- templates/index.html  (adds the profile list and the card)
Keep your existing config/people.json, config/empires.json, config/timeline.json and data/ folder.

IMPORTANT: DRAFT CONTENT
- Reign dates come from the timeline. Death dates and summaries are included only where they were
  entered; everything else shows "not yet verified".
- Check every date and claim against a reference before publishing.
- Evidence counts words in the library. Names such as "al-Mahdi" or "al-Amin" also appear in other
  senses, so treat those counts as approximate. Arabic names with the title "الخليفة" are more precise.

TO COMPLETE A PROFILE
Edit config/caliphs.json: find the entry, fill in "death", "capital" and "summary": {"en": "...", "ar": "..."},
then change "status" to "verified" when you have checked it.
