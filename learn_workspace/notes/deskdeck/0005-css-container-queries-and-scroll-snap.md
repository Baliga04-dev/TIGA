---
title: CSS container queries and scroll-snap paging
kind: concept
date: 2026-12-07
summary: Tiles that size their own text whatever phone they land on, and swipeable pages with no JavaScript library
---
## What it is
Container queries let an element style itself by the size of a parent box (its "container") instead of the whole screen; units like `cqh` and `cqmin` are percentages of that box. Scroll snap makes a scrolling area stop exactly on child elements, which gives swipeable pages with plain CSS. Both run in the phone's browser.

## Why we picked it
The panel must fit any Samsung phone, in landscape or portrait, and the same widget can be a 1×1 tile or a 4×2 tile. Media queries only know the screen size, not the tile size, so every widget would need breakpoints per layout. With `container-type: size` on each tile, a font of `30cqmin` scales with the tile itself. For paging, a carousel library was the alternative; `scroll-snap-type: x mandatory` does it natively and keeps the browser's own swipe physics. The cost: older browsers (before 2023) lack container queries, which is fine for a recent Samsung.

## How it works here
- `panel/static/styles.css`: every `.tile` has `container-type: size`; values, labels and buttons use `clamp(min, Ncqmin, max)`
- `@container (max-aspect-ratio: 1/1)` switches the volume tile to a stacked layout when it is tall and narrow (portrait)
- `#pages` uses `scroll-snap-type: x mandatory`; each `.page` is `flex: 0 0 100%` with `scroll-snap-align: start`
- In portrait, `panel/src/main.ts` swaps rows and columns of wide pages, so tiles keep a sensible shape

## What bit us
- The "Connecting…" overlay never disappeared even though the connection worked: `#notice { display: grid }` beats the browser's built-in `[hidden] { display: none }`. Fix: a global `[hidden] { display: none !important; }`. Found from a screenshot, not a test.
- Tapping a page tab did nothing on the first tap: that tap also entered full screen, which cancelled the smooth scroll halfway, and the resize handler then snapped back to the old page. Fix: remember the chosen page in a variable (`pageIndex`) and re-apply it on `resize` and `fullscreenchange`, instead of reading `scrollLeft` mid-animation.
- A press-and-hold button inside a horizontally scrolling area can lose its touch to a swipe; hold buttons get `touch-action: none`.

## Say it in an interview
My phone panel has tiles of different sizes, so I used CSS container queries: each tile is a size container and its text scales with the tile, not the screen. Swiping between pages is plain CSS scroll snap. The most interesting bug was that the first tap on a page tab also entered full screen, which cancelled the smooth scroll; I fixed it by keeping the intended page as state, not reading it back from the scroll position.

## What interviewers ask
**Q: What can container queries do that media queries can't?**
Media queries see only the viewport. Container queries see the size of a specific parent, so the same component can adapt to a sidebar, a grid cell or a full page without knowing where it was placed.

**Q: Can an element be styled by its own container query?**
No. A container query styles the container's descendants. That's why the tile's padding uses viewport units, while its contents use `cq` units.

**Q: Why did reading scrollLeft cause a bug?**
During a smooth scroll, `scrollLeft` is somewhere between pages. Any code that reads it mid-animation (here, the resize after entering full screen) sees the old page. The fix is to treat the user's choice as the source of truth and the scroll position as a view of it.

## Go deeper
- MDN, CSS container queries: https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_containment/Container_queries
- MDN, CSS scroll snap: https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_scroll_snap
- MDN, hidden attribute: https://developer.mozilla.org/en-US/docs/Web/HTML/Global_attributes/hidden
