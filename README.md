# fasty-safety

FastAPI のルートが設計どおりに認証・認可されるかを確認します。既存ルートの検査から始め、Python で書いた設計をルート登録、起動時監査、CI の認可テストまで使い回せます。

[日本語のドキュメント](docs/overview.md) · [English documentation](docs/en/overview.md)

Audit existing FastAPI routes, declare the intended access policy in Python, and verify required authorization cases in CI.

`audit --context METHOD PATH` で、指定ルートの設計、監査の指摘、拒否テスト候補を JSON にまとめて AI に渡せます。Use route-scoped JSON to give a coding assistant the context it needs to review access changes and suggest tests.

[開発レシピ](docs/recipes.md) · [CI で設計変更を確認](docs/baseline.md) · [Changelog](CHANGELOG.md)

[総合サンプル](docs/walkthrough.md) · [実行例](docs/examples.md) · [認可ガード](docs/guards.md) · [設計とロードマップ](docs/design.md)

[End-to-end walkthrough](docs/en/walkthrough.md) · [Runnable examples](docs/en/examples.md) · [Authorization guards](docs/en/guards.md) · [How it works](docs/en/architecture.md)

## Install / インストール

```sh
python -m pip install fasty-safety
```

[PyPI](https://pypi.org/project/fasty-safety/) · [導入ガイド](https://disnana.github.io/fasty-safety/usage.html) · [Installation guide](https://disnana.github.io/fasty-safety/en/usage.html)

## Project

[Security / 非公開報告](https://github.com/disnana/fasty-safety/security/policy) · [Contributing / 貢献ガイド](https://github.com/disnana/fasty-safety/blob/main/CONTRIBUTING.md)

[MIT License](https://github.com/disnana/fasty-safety/blob/main/LICENSE) · Copyright (c) 2026 disnana and contributors
