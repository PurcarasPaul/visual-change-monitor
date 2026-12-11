# Visual Change Monitor (GitHub Action)

Watch web pages for visual changes from a GitHub workflow. On every run the action takes a screenshot
of each page, compares it with the previous one, and when a page changed it opens an issue with
the change marked in red.

Use it to:

- see when a competitor changes its pricing page, plans or homepage,
- catch layout breaks on your own site after a deploy (`fail-on-change` makes it a gate),
- watch a supplier's terms page, a status page or a government form for edits.

![Diff image: the changed heading is marked in red](docs/diff-example.png)

## Quick start

1. Make a free Apify account and copy your API token (Console > Settings > API & Integrations).
2. In your repository: Settings > Secrets and variables > Actions > New secret `APIFY_TOKEN`.
3. Add `.github/workflows/visual-monitor.yml`:

```yaml
name: Visual monitor
on:
  schedule:
    - cron: "0 7 * * *"   # daily, 07:00 UTC
  workflow_dispatch:

permissions:
  issues: write

jobs:
  watch:
    runs-on: ubuntu-latest
    steps:
      - uses: PurcarasPaul/visual-change-monitor@v1
        with:
          apify-token: ${{ secrets.APIFY_TOKEN }}
          urls: |
            https://competitor-one.com/pricing
            https://competitor-two.com/pricing
```

The first run saves a baseline. From the second run on, every page that changed by more than
`threshold` percent is listed in one issue, with the diff image, the new and the previous screenshot.
Each run also writes a table to the job summary.

More examples: [daily monitor](examples/daily-monitor.yml), [visual check after a deploy](examples/after-deploy.yml).

## Inputs

| Input | Default | What it does |
|---|---|---|
| `apify-token` | (required) | Your Apify API token, from a secret. |
| `urls` | (required) | Pages to watch, one per line. Lines starting with `#` are skipped. |
| `threshold` | `0.5` | Percent of the page that must differ to count as a change. Raise it for busy pages. |
| `device` | `desktop` | `desktop`, `laptop`, `macbook-retina`, `tablet`, `iphone`, `android`. |
| `full-page` | `true` | Whole page, or `false` for the first screen only. |
| `hide-selectors` | | CSS selectors to hide before the shot, one per line: clocks, tickers, carousels, chat bubbles. |
| `wait-ms` | | Extra wait after load, for charts and animations. |
| `store-name` | one per repo | Apify key-value store that keeps the last shot of each page. |
| `open-issue` | `true` | Open an issue when something changed (needs `issues: write`). |
| `issue-labels` | | Comma-separated labels for that issue (they must exist). |
| `fail-on-change` | `false` | Fail the step when a page changed. |
| `max-minutes` | `30` | Stop waiting after this long. |

Outputs: `changed-count`, `failed-count`, and `report` (a JSON file with one row per page:
status, HTTP status, title, `changedPercent`, screenshot and diff links).

## How it works and what it costs

The screenshots are taken by the [Website Screenshot](https://apify.com/dontknow07/website-screenshot)
actor on Apify, under your own Apify account: real Chromium, the page scrolled first so lazy images
load, cookie banners hidden, ads blocked. The previous shot of each page stays in a key-value store
in your account, so nothing is kept anywhere else.

It costs **$4 per 1,000 screenshots**, billed by Apify. Pages that fail to load or hit a bot check
are free. Apify's free plan comes with $5 of usage every month, which covers about 1,250 shots:
roughly 40 pages checked once a day.

## Good to know

- Some big sites block cloud browsers. Those pages come back as `blocked` in the report and cost nothing.
- Pages behind a login are not supported.
- Busy pages (news, feeds, live prices) change on every run: watch a narrower page, hide the moving
  parts with `hide-selectors`, or raise `threshold`.
- The action is a small Python script with no dependencies (`monitor.py`). You can also run it locally:
  `APIFY_TOKEN=... INPUT_URLS="https://a.com" python3 monitor.py`.

## License

MIT
