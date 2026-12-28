# fasty-safety documentation

Edit the Japanese and English Markdown in [docs](../docs/index.md) and [docs/en](../docs/en/index.md). Run the following commands in `site/` with Node 22 and Bun.

```sh
bun install --frozen-lockfile --ignore-scripts
bun run build
bun run preview
```

Open the printed URL under `/fasty-safety/`. The build prepares copies in `site/content/`, adds the changelog, and links Python examples to GitHub. Restart `bun run dev` to refresh the copies after editing Markdown. The internal roadmap stays in the repository.

Pushes and pull requests build a Pages artifact. Publishing requires the GitHub Actions source in Pages settings and a manual **Documentation** workflow run on `main` with **publish** selected.
