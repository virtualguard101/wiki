#!/usr/bin/env python3
"""Commit local changes on obsidian, rebase on origin/obsidian, and push."""

from __future__ import annotations

import logging
import sys

from git_utils import (
    GitError,
    ensure_branch,
    fetch,
    git,
    push_branch,
    reconcile_branch_with_remote,
)


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def main() -> int:
    configure_logging()
    logger = logging.getLogger("wiki.update")

    try:
        ensure_branch("obsidian")

        # Stage everything (git add -A), matching the previous `git add .`.
        git("add", "-A")
        staged = git("diff", "--cached", "--quiet", check=False)
        if staged.returncode != 0:
            commit_msg = input("Enter the commit message: ").strip()
            if not commit_msg:
                logger.error("Commit message cannot be empty.")
                return 3
            git("commit", "-m", commit_msg)
        else:
            logger.info("No local changes to commit.")

        fetch()
        reconcile_branch_with_remote("obsidian", rebase=True)
        push_branch("obsidian")
        logger.info("Run `just sync` to update main and deploy the site.")
        return 0

    except KeyboardInterrupt:
        logger.warning("Operation interrupted by user.")
        return 1
    except GitError as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001 - top-level CLI error reporting
        logger.exception("Unexpected error: %s", exc)
        return 4


if __name__ == "__main__":
    sys.exit(main())
