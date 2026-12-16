alias s := serve
alias d := deploy
alias jp := jupyter
alias sc := sync
alias ob := obsidian
alias u := update
alias us := usync
alias v := verify
alias nb := newblog
alias mi := mv-image
alias ns := notion-sync
alias nsf := notion-sync-full

serve:
    uv run mkdocs serve

deploy:
    uv run scripts/deploy.py

# Push local obsidian commits (rebases on origin/obsidian before pushing).
update:
    uv sync
    uv run --no-sync scripts/update.py

jupyter:
    uv run jupyter-lab

# Fetch/reconcile obsidian and main, push both, and deploy.
# Both branches are left pointing to the same commit.
sync:
    # Sync the environment first: the encrypted-notes git filter runs from it.
    uv sync
    # Do not let uv re-sync mid-flow; the filter environment must stay stable.
    uv run --no-sync scripts/sync.py

obsidian:
    git checkout obsidian

usync:
    just u
    just sc
    just ob
    # just ns

verify:
    uv run mkdocs build

newblog title="":
    cp templates/blog.md "docs/blog/posts/{{ title }}.md"

mv-image dest:
    uv run scripts/mv_image.py {{ dest }}

# Incremental Notion sync (git diff). Examples:
#   just notion-sync --dry-run
#   just notion-sync --base HEAD~3 --section obsidian/
#   just notion-sync-full --section obsidian/
notion-sync args="":
    uvx mkdocs-note ns {{ args }} --continue-on-error
notion-sync-full:
    uvx mkdocs-note ns --full --continue-on-error
