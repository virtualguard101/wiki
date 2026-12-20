# AGENTS.md

This file provides guidance to AI coding agents (Claude Code, Copilot, Cursor, etc.) when working with this repository. `CLAUDE.md` is a symlink to it.

## Overview

This repository is a personal wiki built with [MkDocs](https://www.mkdocs.org/) and the [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/) theme. It uses [uv](https://docs.astral.sh/uv/) for Python dependency management and [just](https://github.com/casey/just) for task automation.

The wiki contains three main content sections:
- **docs/note/** – Learning notes organized by topic (Computer Science, Machine Learning, etc.), designed to be readable in Obsidian.
- **docs/blog/** – Blog posts with RSS feed support.
- **docs/projects/** – Project logs and documentation.

The site is deployed to GitHub Pages via the `main` branch, while the `obsidian` branch holds a clone of the notes optimized for Obsidian.

## Common Commands

All development tasks are run through `just`. The most frequently used commands are:

| Command               | Description                                                                 |
|-----------------------|-----------------------------------------------------------------------------|
| `just serve` (or `s`) | Start the local MkDocs development server at http://127.0.0.1:8000         |
| `just deploy` (or `d`)| Deploy the site to GitHub Pages (runs `scripts/deploy.py`)                 |
| `just sync` (or `sc`) | Reconcile `obsidian`/`main` with origin, push both, and deploy (`scripts/sync.py`) |
| `just obsidian` (or `ob`)| Switch to the `obsidian` branch for editing notes                         |
| `just update` (or `u`) | Commit local changes on `obsidian`, rebase on origin, and push (`scripts/update.py`) |
| `just usync`          | Run `update`, `sync`, and switch back to `obsidian`                       |
| `just newblog title="..."` | Create a new blog post from a template                                 |
| `just jupyter` (or `jp`)| Launch Jupyter Lab for working with notebooks                           |

Under the hood:
- `uv sync` – Install or update Python dependencies from `pyproject.toml`.
- `uv run mkdocs serve` – Start the MkDocs server (same as `just serve`).
- `uv run mkdocs build` – Build the static site to the `site/` directory.

## Branch Strategy

- **`main`** – The deployed branch. Contains the fully built MkDocs site (HTML, CSS, JS). Never edit content directly here; use `just sync` to update it from `obsidian`.
- **`obsidian`** – The content branch. All notes, blog posts, and project logs are edited here. The `docs/note/` directory is structured for optimal viewing in Obsidian.

`just sync` fetches and reconciles both branches with `origin` before pushing. It never creates machine-local diverging merge commits: once both branches are reconciled it fast-forwards `main` to `obsidian` (or performs one reconciliation merge if history is already diverged), then fast-forwards `obsidian` to `main` so **`obsidian` and `main` end up pointing to the same commit**. That keeps the parent repository's `docs/wiki` submodule pointer deterministic regardless of which branch is checked out locally, and avoids submodule pointer conflicts between machines.

To make changes:
1. `just obsidian` – switch to the content branch.
2. Edit files in `docs/note/`, `docs/blog/`, or `docs/projects/`.
3. `just update` – commit and push `obsidian` (rebasing on `origin/obsidian` if another machine pushed).
4. `just sync` – reconcile/push both branches and deploy.

## Architecture

### MkDocs Configuration
The site is configured in `mkdocs.yml`. Key plugins include:
- `mkdocs-material` – Theming and UI features.
- `mkdocs-jupyter` – Render Jupyter notebooks (`.ipynb`) inline.
- `mkdocs-note` – Provides recent‑notes and graph views.
- `mkdocs-rss-plugin` – Generates an RSS feed for the blog.
- `mkdocs-minify-plugin` – Minifies HTML, CSS, and JavaScript.
- `mkdocs-git-revision-date-localized-plugin` – Adds last‑updated dates.
- `mkdocs-awesome-nav` – Improved navigation rendering.

### Customizations
- **`overrides/`** – Custom HTML templates that override Material theme components.
- **`docs/assets/`** – Custom CSS, JavaScript, and webfonts.
- **`scripts/hooks/`** – MkDocs hooks that run during the build process (e.g., adding copyright notices, modifying links, enabling fancybox for images).
- **`scripts/sync.py`** – Reconciles `obsidian`/`main` with `origin`, fast-forwards both to the same commit, pushes them, and invokes `deploy.py`.
- **`scripts/deploy.py`** – Runs pre-commit hooks and pushes `main` (which triggers the GitHub Actions Pages deploy).
- **`scripts/update.py`** – Commits local `obsidian` changes, rebases on `origin/obsidian`, and pushes.
- **`scripts/git_utils.py`** – Shared portable git helpers used by the scripts above.

### Content Structure
- **`docs/note/`** – Notes are grouped under lowercase topic directories such as `ai/`, `audio/`, `csa/`, `dbs/`, `dsa/`, `hdl/`, `lang/`, `math/`, `misc/`, `ml/`, `net/`, `os/`, `se/`, and `tools/`. Each topic folder contains Markdown files and may contain assets or notebooks.
- **`docs/blog/posts/`** – Blog posts in Markdown, with front‑matter for dates, categories, and tags.
- **`docs/projects/`** – Project logs and related assets.
- **`docs/.nav.yml`** – MkDocs navigation tree. Its page paths are relative to `docs/` and must match the current files under `docs/`.

### Styling and Extensions
- Custom CSS files in `docs/assets/stylesheets/` (theme.css, feature.css, temp-patch.css, home.css, admonitions.css).
- Custom JavaScript in `docs/assets/javascripts/` (mathjax.js, sakana-widget.js, home.js, links.js).
- Math rendering via MathJax (configured in `mkdocs.yml`).
- Extended Markdown syntax through `pymdown-extensions` (admonitions, tabs, superfences, arithmetic, emoji, etc.).

## Development Workflow

1. **Setup** – Run `uv sync` to install dependencies.
2. **Edit content** – Navigate to `docs/note/`, `docs/blog/`, or `docs/projects/` and modify Markdown/notebook files.
3. **Preview** – Run `just serve` and open http://127.0.0.1:8000.
4. **Verify** – Run `just verify` (or `just v`) to build the site and catch broken navigation and links.
5. **Deploy** – After testing, run `just sync` to merge changes into `main` and deploy.
6. **Blogging** – Use `just newblog title="My Post"` to create a new blog post template.

## Agents Rules

The project includes an agent rule (`.agents/rules/learning-agent.md`, auto-loaded by the workspace `.agents/` hook) that configures the AI assistant to act as a CS learning mentor. Key points:
- The AI should explain concepts concisely, using analogies for abstract ideas.
- When expanding a concept, follow the “Where does it come from? – What is it? – Where does it go?” framework.
- Assess user understanding on a 1–10 depth scale (surface knowledge to cutting‑edge research).
- Do not modify files unless the user explicitly asks for improvements.
- When creating or improving notes from reports, project documents, drafts, or other existing materials, treat the supplied materials as evidence and do not invent unsupported details.
- Keep notes concise and generalizable. Separate concepts and principles from reproduction steps tied to a specific OS, toolchain, or project setup; state assumptions and use replaceable values for local paths and identifiers.
- Match nearby notes' writing and attachment conventions. Include only screenshots or other assets that clarify important steps or results, remove machine-specific details, and verify links and assets with `just verify`.
- Integrate cross-note links inline where a prerequisite or related concept is mentioned, pointing to the exact heading anchor (`path.md#heading-id`) rather than listing links at the top of a note; look across related topics for connections and validate anchors with `just verify`.
- Keep Markdown compatible with MkDocs Material: separate adjacent list items and block elements with blank lines, indent nested lists and in-list continuation content by 4 spaces, and write display math as multi-line `$$` blocks (indented when inside lists or admonitions) to avoid rendering issues.

## CI/CD

A GitHub Actions workflow (`.github/workflows/ci.yml`) automatically deploys the site on pushes to `main`/`master`. It caches dependencies and runs `mkdocs gh-deploy --force`.

## Notes

- Python 3.12 is required (specified in `.python-version` and `pyproject.toml`). Use `uv sync` to install dependencies.
- The `requirements.txt` file is maintained for compatibility with the CI workflow, but primary dependency management is via `uv` and `pyproject.toml`.
- Jupyter notebooks are supported and rendered inline; they are not executed during build (`execute: false` in `mkdocs.yml`).
- The site uses Google Analytics (property G‑3JKT1BJEB6) and includes social links (GitHub, Twitter).
