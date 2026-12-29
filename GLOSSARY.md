# Glossary

Words used in Tiga's code, UI and docs. Use these names; don't invent synonyms.

- **Prospect**: a business the Analyst found (OpenStreetMap listing or news item) that might buy websites, apps or photo editing. Lives in `prospects`; statuses new, checked, ready, needs_contact, no_contact, disqualified, drafted, skipped.
- **Lead**: a scored news or forum item from `leads.py`. A lead becomes a Prospect when the Analyst stores it.
- **Draft**: an email in the approval inbox (`outreach` table, status `drafted`). Nothing is sent until the owner approves it; then `Mailer.send_next` sends it within limits.
- **Desk**: one agent's place on the Agents page. Its lamp is on only while that agent's code is running.
- **Shift**: one piece of work by one agent, with its start, end and outcome; the log on each Desk is its Shifts.
- **Nera**: the mail editor. Reads a Draft against the shop's own website and rewrites it short and direct; never approves or sends.
- **Today's 5**: the few Drafts most worth reading, best first, each with its reason (`picks.py`). "Approve all" approves exactly the words that were on screen, and an approved one can be taken back until it is sent.
- **Held back**: a Draft to an address found only on the map. Those bounce most, so nobody can approve it until the owner says "I've checked this address".
- **Instagram test**: twenty shops, one message each, sent by the owner's hand and counted against cold mail (`instagram.py`).
- **Board**: a post's picture, painted like a shop signboard (`signboard.py`). Every post is one or more boards and a caption.
- **First reply**: the one automatic Instagram message, sent once to someone who writes first, saying it is automatic (`ig_inbox.py`).
- **Clean week**: seven days since the first send with at most one bounce and one unsubscribe. Only a clean week raises the daily limit.
- **Offer**: something to propose besides a website (founding shop, monthly plan, service pages, WhatsApp Business setup), in words to say and without an amount (`offers.py`). The owner sets the price on the rate card.
- **Founding shop**: one of three shops that get a founding price in return for a few honest lines and permission to show the work.
- **Suggestion**: an R&D bot proposal the owner has not said yes or no to yet (an `improvement` for the Dev bot or an `idea` for the owner).
- **Went ahead**: a small Suggestion to Tiga itself that needed no yes (`goahead.py`). Tiga merges the ones that only change what it shows; the rest wait as a draft pull request. The reports list them all.
- **Suppression**: an address or domain that must never be emailed again (STOP, unsubscribe, decline, bounce). Permanent.
- **Deal**: a Prospect or reply that has turned into a possible paid job; moves interested -> call_booked -> proposal_sent -> won/lost -> in_progress -> delivered -> paid.
- **Proposal**: the one-page scope, price, timeline and 50% advance terms sent to a Deal.
- **Invoice**: a numbered request for the advance or the balance, with a UPI QR for the exact amount.
- **Tool**: one thing the assistant can do (open a link, play YouTube, draft an email...). Runs only through `executor.execute`.
- **Tier**: how risky a Tool is: READ, LOCAL (reversible, on this machine), OUTWARD (reaches people or can't be undone), FORBIDDEN.
- **Turn**: one user request. Once a Turn has read untrusted text (mail, web pages), every non-read Tool in it needs a click.
- **Pending action**: an OUTWARD (or tainted) Tool call waiting for the owner's Confirm click; single use, expires after 10 minutes.
- **Bridge**: the Tiga Bridge browser extension that lets Tiga see and act on the owner's real Edge tabs over localhost.
- **Tiga**: the assistant itself (formerly styled "Jarvis").
- **Phone remote**: the `/phone` page on the home Wi-Fi (off unless `TIGA_PHONE` is on) for music, volume and commands when the PC's microphone can't hear the owner.
- **Pairing code**: the secret in the phone remote's QR code; every phone call carries it, and a new one locks out the old phone.
