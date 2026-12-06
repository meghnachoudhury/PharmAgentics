---
branch: michael
lane: shared
next: after merge, re-scrape the app URL in LinkedIn's Post Inspector so the new card replaces the cached one
---

# Link preview card for the app URL

A link to the app on LinkedIn (or Slack, X) showed no picture. The app now carries a share card.

## What changed

- `frontend/figma-make/public/og.png`: the card, 1280x640 (Pa mark, "PharmAgentics", "Multi-agent analytics for pharma brand teams"). Files in `public/` are served at the site root, as the favicon is.
- `frontend/figma-make/index.html`: `og:title`, `og:description`, `og:image` (absolute URL to `/og.png` on the Cloud Run app) and `twitter:card`, after `<title>`. Static tags, so both Vite configs pass them through unchanged.

## Checks

- `vite build --config vite.config.standalone.ts` (as the Dockerfile builds): the four tags are in the served head, `og.png` is at the root of `dist`.
- Live app before merge, fetched with LinkedIn's crawler user agent: `/` and `/favicon.png` return 200 without sign-in; `/og.png` returns 404 until this deploys (same static mount).

## After merge

Nothing by hand: the app deploy runs on the merge. Then paste the app URL into linkedin.com/post-inspector to refresh LinkedIn's cached preview.
