# 5. The Dev bot only ever opens draft pull requests

Status: accepted (2026-10-22)

The Dev bot works only on issues the owner approved, in a throwaway git worktree on a new `tiga/dev-<id>-<slug>` branch. Claude Code (the owner's subscription, API-key variables stripped) gets file tools only (Read, Edit, Write, Glob, Grep), edits accepted inside that worktree, no shell and no web, with a turn and time limit. Tiga runs the tests and the secret scan itself; only then does it push that branch and open a draft pull request. Any failure hands the issue back to "approved" with the reason and pushes nothing. It never pushes main and never merges; at most `TIGA_DEV_DAILY_RUNS` runs a day, and the nightly run is off unless `TIGA_DEV_AUTO` is set.

Why: approving an issue is the human gate; reviewing the pull request is the second. Giving the model a shell would let an issue's text (often from the R&D bot's web research) reach the machine, and Tiga running the tests itself means a model cannot claim they passed.

Amended 2026-12-29: the owner no longer wants to approve every small improvement. For the ones `goahead.py` lets through, the first human gate is replaced by limits on the change itself: checked against a short list of files and against new network, file or program access before any of it runs, then tested in a bubblewrap sandbox with no network and no owner files. The second gate stays: the result is a draft pull request, and Tiga never merges it.

Amended again 2026-12-29: asked whether Tiga may also merge those small improvements itself once their tests pass, the owner said yes. So the second gate goes too, but only for changes nobody needs to read: `goahead.may_merge` accepts the pages and reports that show things, and refuses new calls that do things, imports outside a short list, any web address, and a removed test. How shops are found, judged and chosen is left to the owner, because the limits on who is written to and what is claimed live in that code. The merge is pinned to the tested commit and to the main it was tested on. Issues the owner approved, and every other pull request, are still never merged by Tiga.
