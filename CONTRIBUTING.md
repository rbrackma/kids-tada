# Contributing to Kids-TaDa

Kids-TaDa is an open-source project made by a family for its own wall screen. Anyone can use it,
fork it and change it. If you build something other households would like, please send it
back. This page says how.

> **Licence:** [GNU AGPL-3.0](LICENSE). Copyright © 2026 rbrackma and the Kids-TaDa
> contributors. Use it, fork it and change it freely, including commercially. In return, if you
> share a changed version, or run one as a service other people use over a network, you must
> publish your source code under the same licence.
>
> **Contributor Licence Agreement:** each pull request asks you to accept the
> [CLA](CLA.md) by ticking a box. You keep your copyright. It lets the maintainer also
> offer Kids-TaDa under other terms, such as a commercial licence, while every version stays
> available under the AGPL.

> **How fast?** Contributions are very welcome, and they are looked at in a family project's spare time. Only so many pull
> requests can be reviewed and merged in a month, so an answer can take a while. Sorry for the wait, and thank you for your patience!

## Ways to help

| You have… | Do this |
|---|---|
| A question, or you're stuck setting it up | Read [Get started](docs/how-to/get-started.md) first. Its troubleshooting table covers the usual traps. Still stuck? [Ask in Discussions](https://github.com/rbrackma/kids-tada/discussions/categories/q-a). |
| Something to tell or ask other families | [Discussions](https://github.com/rbrackma/kids-tada/discussions). It is public: no children's names, photos or school. |
| A bug | [Open an issue](https://github.com/rbrackma/kids-tada/issues): what you did, what you expected, what happened, the version (bottom of the kiosk) and the backend's logs. |
| An idea | Open an issue first, so we can agree on it before you write code. |
| A fix or a feature | Fork, branch, pull request, as below. |
| A translation | The kiosk and Admin speak French, English, German and Dutch (`frontend/apps/*/src/i18n/`). A new language is one more catalog file per app. |
| Your country's school system | Write a module that serves the provider contract, like [`modules/pronote`](modules/pronote/) and [`modules/schulmanager`](modules/schulmanager/). See [ADR-0022](docs/adr/0022-pluggable-homework-provider-module.md). |

## Fork, change, send it back

1. **Fork** the repository on GitHub and clone your fork.
2. **Run it** locally: [Get started](docs/how-to/get-started.md) (Docker), or
   [Test locally](docs/how-to/test-locally.md) (backend and frontends without containers).
   `DEMO_MODE=true` in `.env` gives you a working kiosk without any Google account.
3. **Branch** from `main`: `git switch -c fix/short-description`.
4. **Change.** If it touches a password, a token or a child's data, follow the
   [sensitive data checklist](.claude/skills/sensitive-data/SKILL.md). Then run every check with the one command CI also runs:
   ```bash
   python scripts/check.py --install   # once: virtualenvs and node_modules
   python scripts/check.py             # ruff + pytest per Python project, tsc + build per frontend
   ```
   No check talks to Google, Pronote, Family Link or Steam, and none reads your `.env`.
5. **Open a pull request** against `main`: what it changes and why, and how you checked it.
   CI runs the same checks, once a maintainer has let them start. Read the [CLA](CLA.md) and tick its box in the
   description: without it the check **wf-4-cla** stays red. A maintainer reviews it; small, focused pull requests get
   merged fastest.

Keeping your fork up to date: add this repository as `upstream`
(`git remote add upstream https://github.com/rbrackma/kids-tada.git`), then
`git fetch upstream && git rebase upstream/main`.

## House rules

- **No personal data in the repository.** Children's names, Google ids, device ids, cookies and
  tokens live in `.env` and `secrets/`, never in tracked files, tests or screenshots. Use
  made-up names (the docs use *John*).
- **Decisions are written down.** A change to how something works, not only a fix, comes with
  an ADR in [`docs/adr/`](docs/adr/README.md): context, decision, consequences. Read the ones
  near your change first; they often explain why it is the way it is.
- **Texts in four languages.** Anything a person reads on the kiosk or in Admin goes in the
  i18n catalogs, French first, then English, German and Dutch (machine-drafted is fine). A missing
  key fails the build.
- **The kiosk is for children.** Nothing a child can reach may change settings, show a secret
  or lead into Admin ([ADR-0049](docs/adr/0049-parent-lock-and-child-reachable-surfaces.md)).
- **The kiosk must survive an update.** It caches data in the browser; a new field must have a
  default for data cached by the previous version.
- **Docs in English**, short and concrete, in [`docs/how-to/`](docs/how-to/). A setup step
  ends with how to check it worked.
- **Diagrams** follow [`.github/instructions/`](.github/instructions/): the `.mmd` file is the
  source, and its companion table changes in the same commit.

## Releases

Every merge to `main` builds and publishes the container images; households running Watchtower
get them automatically. See [ADR-0015](docs/adr/0015-minor-only-version-tagging.md) and
[ADR-0029](docs/adr/0029-github-release-per-version.md).
