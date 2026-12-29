# Contributing / コントリビューションガイド

バグ報告、ドキュメントの改善、互換性テスト、機能提案を歓迎します。公開 Issue には期待した動作、実際の動作、バージョン、最小の例を含めてください。セキュリティに関する報告は [非公開窓口](SECURITY.md) を使います。

We welcome bug reports, documentation, compatibility tests and proposals. Include expected and actual behavior, versions and a minimal example in public issues. Use the [private reporting process](SECURITY.md) for security matters.

## 開発環境 / Development

Python 3.11 以上の仮想環境で、リポジトリのルートから実行します。Use a virtual environment with Python 3.11 or later at the repository root.

```sh
python -m pip install -e ".[test]" ruff
python -m pytest
python -m mypy
python -m ruff check src tests main.py docs/examples
```

## Pull requests

- 変更の目的と検証手順を記載してください。Describe the purpose and how you tested the change.
- 不具合修正には回帰テスト、認可の変更には許可・拒否の両方を含めてください。Cover regressions and both allowed and denied requests for authorization changes.
- 公開 API を変更するときは型情報、[日本語](docs/index.md)・[英語](docs/en/index.md)のガイド、[変更履歴](CHANGELOG.md) を更新してください。Update typing, both guides and the changelog for public API changes.
- [サイトのビルド手順](site/README.md)で表示を確認できます。Follow the site instructions to preview Markdown changes.

投稿するコードはプロジェクトの [MIT ライセンス](LICENSE) で提供できるものにしてください。Submit contributions you can distribute under this project's MIT license.

## PyPI release notes / PyPI の版別変更点

バージョン更新時は [CHANGELOG.md](CHANGELOG.md) に変更を追記し、[PyPI 掲載文](PYPI.md) の版別見出しと日英の要約を更新してください。見出しの版番号は `pyproject.toml` と合わせます。

When bumping the version, add a changelog entry and update the version heading and bilingual summary in the PyPI description. CI checks that the built wheel contains a release notes heading for its version.

GitHub Release には、その版のノート、前回の公開コミットからの比較リンク、CI 実行へのリンク、貢献への謝辞を添えます。タグは公開用 CI のコミットに付け、Release に添付する wheel と sdist は同じ実行の `distributions` から取得します。

Include the release notes, a comparison from the prior published commit, a link to the publishing run, and contributor credits. Tag that run's source commit and attach its wheel and sdist from the `distributions` artifact. Verify both files with `gh attestation verify <file> --repo disnana/fasty-safety`.

`main` の CI で `publish=true` を選ぶと PyPI への公開後に GitHub Release を作成します。変更履歴は `## 0.5.0` のように版番号のみの見出しにします。前回タグからの GitHub 上のコミット著者、マージコミットが範囲内の PR とその終了対象 Issue を集計します。来歴・PyPI・下書きの SHA-256 が一致しなければ GitHub Release の公開を止めます。PyPI への公開は取り消されません。失敗時は既存の下書きとタグを確認し、失敗したジョブだけを再実行してください。

Dispatch CI on `main` with `publish=true` to publish to PyPI followed by GitHub Releases. Use an exact version heading such as `## 0.5.0` in the changelog. Credits cover linked commit authors and merged PR authors. Issue links come from those PRs' closing references. A verification failure blocks GitHub publication only. Inspect existing drafts and tags before retrying the failed job.
