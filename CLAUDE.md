# Claude project instructions

Follow [AGENTS.md](AGENTS.md) as the authoritative project-wide development policy.

For the owner, the only active workspace is `/Users/alon/just4park` (`~/just4park`) on branch `devloper`. All terminal commands, Docker, AWS, frontend, backend, tests and development changes must target this checkout. Do not use the historical canonical checkout or integration branch. Verify the current working directory and branch before any changes. On remote machines and CI, use the actual repository root.

The only stable release branch and promotion target is `main-1`. Release PRs must target `main-1` from `devloper`. The old `main` branch is historical; do not push, merge or deploy from it. Do not merge to `main-1` or deploy without owner approval. Preserve local secrets, data and unrelated Docker stacks.
