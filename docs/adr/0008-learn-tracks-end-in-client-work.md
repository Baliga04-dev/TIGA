# 8. Every Learn track ends in one project a client could be shown

Status: accepted (2026-12-21)

**Context.** Asked what they want to be able to show or do in a month that they can't today, the owner answered:
start freelancing, building websites and mobile apps. The 12 tracks in `learn_workspace/RESOURCES.md` aimed at
interviews only, listed topics rather than things to make, and no page showed them. The owner also wants
`sindresorhus/awesome` and `codecrafters-io/build-your-own-x` in the tracks.

**Decision.**
- The 12 tracks stay. Each ends in exactly one project, chosen for a small shop's needs, with one line on what it
  shows a client. Mobile apps are the project of track 12, which now covers client work as well as interviews.
- Four tracks carry a `Week`, and those come first on the page: a shop website (5), its enquiry form (4), a mobile
  app (12), and a website checkup (6). The other eight follow in their usual order.
- Each track links to one build-your-own-x section, one guide to follow, and two or three awesome lists. The guide
  comes from build-your-own-x where a fitting one exists, otherwise from the tool's own documentation.
- We link to build-your-own-x and never copy its text or its tables. Its curation is marked CC0, but the tutorials
  it points to belong to their authors.
- `RESOURCES.md` stays the only source: `learn.py` parses its `Key: value` lines, `/api/learn/tracks` serves them
  behind the same 404 gate as the rest of Learn, and the page shows them in a "Tracks" tab. Links must be https.

**Consequences.** Changing a track means editing one Markdown file. The month covers four small, finished pieces
instead of a little of everything. Links can rot; they were checked by hand on 2026-12-21, and nothing rechecks them.

**Not chosen.** Copying the lists into Tiga (they go stale, and most of them don't serve this goal); a separate
freelancing course (two curricula to keep in step); progress tracking (worth adding once a first project is done).
