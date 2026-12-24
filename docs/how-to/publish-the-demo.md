# How-To: Run and Publish the Site and Its Demos

The project's site has three parts: the product page, the kiosk demo and the Admin demo. Both demos show a made-up family, Emma and
Leo, without a backend. Once published it lives at **https://rbrackma.github.io/kids-tada/**. Why and how it works:
[ADR-0058](../adr/0058-public-demo-on-github-pages.md).

## Run it on your PC

```bash
cd frontend
pnpm install
cd ..
python site/build.py --serve       # http://localhost:4180
```

For work on the kiosk alone, `pnpm --filter screen dev:demo` (in `frontend`) reloads as you type, at
http://localhost:12345/kids-tada/. Its button to Admin leads nowhere there.

No backend, Google account or `.env` is needed: every request the kiosk makes is answered in the
browser. `?lang=fr`, `?lang=en` or `?lang=de` picks the language (the bar at the top has buttons too); **↺** puts the family back as it was.

It doesn't touch a real kiosk's offline cache, even on `localhost:12345`: the demo's cache
entries are `kiosk_demo_cache_*`, a kiosk's are `kiosk_cache_*`.

## Publish it on GitHub Pages

Pages on the free plan needs a **public** repository. Once the repository is public:

1. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
2. **Settings → Secrets and variables → Actions → Variables → New repository variable:**
   `PAGES_DEMO` = `true`.
3. **Actions → wf-3-pages → Run workflow** (on `main`), or push anything under
   `frontend/apps/` or `site/`.

The run's **wf-3-job-2-deploy** job prints the address.

### On your own domain

GitHub Pages serves a custom domain (the project's is `kidstada.fr`) at the **root**, so the site must be
built for `/` instead of `/kids-tada/`:

1. **Settings → Secrets and variables → Actions → Variables:** `PAGES_BASE` = `/`.
2. **Settings → Pages → Custom domain:** enter the domain and save; then add the DNS record
   GitHub shows there (a `CNAME` to `rbrackma.github.io` for a subdomain, or GitHub's `A`
   records for an apex domain) and tick **Enforce HTTPS** once it's offered. With the
   *GitHub Actions* source, this setting is what counts: a `CNAME` file in the build is not
   read.
3. Run the workflow again.

The domain replaces the `rbrackma.github.io/kids-tada/` address (which then redirects to it):
one Pages site per repository, one base path. Locally, `python site/build.py` builds the root version, and `--base /kids-tada/` the other. From then on every merge to `main` that touches
the kiosk, Admin or `site/` republishes the site.

Until step 2, the workflow only *builds* the demo (on pull requests and on `main`) and skips the
deploy: a private repository, or one with Pages off, stays green.

**Check it worked:** open https://rbrackma.github.io/kids-tada/. You see the product page.
**Try the demo** opens the demo, with two big buttons at the top, Kiosk and Admin.

**If it didn't:**

| You see | What to do |
|---|---|
| The deploy job is *skipped* | `PAGES_DEMO` isn't `true` (step 2), or the run was a pull request. |
| `deploy-pages` fails with "Pages not enabled" / 404 | Step 1, and the repository must be public. |
| A white page, 404s for `/assets/…` or `/kids-tada/assets/…` in the browser console | The base path doesn't match the address: `PAGES_BASE` must be `/` on a custom domain, unset (`/kids-tada/`) on `rbrackma.github.io`. And it must be built with `--mode demo`. |

## Adding a feature to the demo

A kiosk endpoint without a fixture answers 404 or 503 in the demo, which the kiosk treats as
"module off": the feature simply doesn't show. To show it, add its sample data to
`frontend/apps/screen/src/demo/fixtures.ts` and its route to `fakeBackend.ts`. Names stay
made up.

**In Admin**, a page that asks for something new needs a new recording: `python scripts/record_admin_demo.py` (two minutes, needs
Playwright). What the family typed is translated by the table in that script.

**A walkthrough** is an entry in `frontend/packages/demo-tour/src/trips.ts`: what to click, how to tell that it is done, and the
texts in three languages. After redesigning a page, play the list through once.
