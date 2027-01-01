# fasty-safety

Audit FastAPI routes against access policies declared in Python. Start with an existing app, then use the same declarations for route registration, startup audits, and CI.

FastAPI のルートを調べ、認証・認可の設計と照合するライブラリです。既存アプリの調査から始め、Python で宣言した設計をルート登録・起動時監査・CI で使えます。

[日本語ガイド](https://disnana.github.io/fasty-safety/usage.html) · [English guide](https://disnana.github.io/fasty-safety/en/usage.html)

## AI-assisted review / AI を使ったレビュー

Give a coding assistant a structured snapshot of one route to review an access policy change or draft missing authorization tests. The JSON includes the route declaration, handler name, dependencies, audit findings, and suggested denial cases when the declaration supports them.

認可の変更をレビューするときや、足りないテストを考えるときに、対象ルートの JSON をコーディングエージェントに渡せます。JSON には設計宣言、ハンドラー名、依存関係、監査の指摘、宣言から導ける拒否テスト候補が入ります。

```sh
fasty-safety audit main:app --summary
fasty-safety audit main:app --context GET /health
```

Use `--baseline` to include changes from a reviewed design and `--niltest` to include request test results. / レビュー済み設計との比較には `--baseline`、リクエストテストの結果を含めるには `--niltest` を使います。

With NilTest results, `context.case_review` flags required cases that are missing, repeated, or non-passing. / NilTest を実行すると、`context.case_review` から必須ケースの結果なし・重複・未成功を確認できます。

Repeat `--context` to compare multiple routes in one audit. / `--context` を複数指定すると、一度の監査で関連ルートを比較できます。

The summary lists declared authorization guards by route. Test authors can share recorded HTTP status codes and state comparisons as `case_evidence`. / 概要から認可ガード付きのルートを選べます。HTTP ステータスと状態比較を記録すると、`case_evidence` で確認できます。

[開発レシピ](https://disnana.github.io/fasty-safety/recipes.html) · [Development recipes](https://disnana.github.io/fasty-safety/en/recipes.html)

## Changes in 0.6.0 / 0.6.0 の変更点

- `audit --summary` prioritizes routes in `review_queue`. `--context` includes project-relative source locations and distinguishes observed guard denials from unverified conditions.
- `record_authorization_request()` and `record_authorization_requests()` collect NilTest evidence from single or batched requests. CI can require guard traces and verify that both requests authenticated before either conditional update, with exactly one update and one conflict.
- `audit --summary` で調査順を確認し、`--context` でソース位置と未検証の認可条件を追えます。
- NilTest が実リクエストのステータスとガード拒否を記録します。同時更新では、2件の認証通過後に成功と競合が1件ずつだったことをCIで必須にできます。
- Existing schema v1 baselines remain readable. New checks are opt-in. 既存のスキーマ v1 の基準は引き続き利用でき、新しい必須検査は任意です。

[移行手順](https://disnana.github.io/fasty-safety/baseline.html) · [Migration guide](https://disnana.github.io/fasty-safety/en/baseline.html)

## Changes in 0.5.0 / 0.5.0 の変更点

- Read dependency trees with `fasty-safety inspect main:app --text --lang en`. Use `export main:app --format md` for a shareable design review. JSON keeps schema v1 with one endpoint per line.
- `fasty-safety inspect main:app --text --lang ja` で依存関係を端末に表示できます。共有には Markdown、基準照合には 1 ルート 1 行にまとめた JSON を使えます。

- `inspect --compact` shows parameter sources and references repeated dependencies. `model_delta` highlights changed fields and length limits. Failed audits include `reasons`.
- `inspect --compact` で引数の入力元をたどり、`model_delta` でフィールドや長さ制約の変更を確認できます。監査失敗時は `reasons` に理由が出ます。

- Compare FastAPI body and response types and Pydantic field changes against a reviewed JSON export. Existing 0.4 baselines still compare declarations. Review a new export to enable field comparisons.
- Read `design_changes[].next_tests` to find pending cases and missing evidence on changed routes. Keep short handlers in the endpoint with `@staticmethod def handler` or use `.bind` for separate, typed functions.
- 入出力の型と Pydantic のフィールド変更を比較できます。0.4 の基準では従来の宣言を比較します。新しい出力をレビューして基準を更新するとフィールドも比較できます。
- 変更ルートで未実行のテストや証拠の不足は `design_changes[].next_tests` で確認できます。短い処理はクラス内の静的メソッド、長い処理は `.bind` で分けられます。

## Changes in 0.4.0 / 0.4.0 の変更点

- FastAPI support expands to `>=0.121,<1`. Inspection and audits account for nested routers, their prefixes, and inherited dependencies across the old and new router implementations.
- NilTest support expands to `>=1.2.1,<2`. CI now installs the built wheel and exercises its pytest plugin and NilTest integration.
- MIT license, a bilingual contributor guide, and private security reporting are now available.
- `audit --summary` emits a compact JSON index so CI and coding assistants can select which findings and routes to inspect.

- FastAPI の依存条件を `>=0.121,<1` に拡大。新旧のルーター実装で、入れ子のパスと継承された依存関係を検査します。
- NilTest の依存条件を `>=1.2.1,<2` に拡大。CI で配布用 wheel をインストールし、pytest と NilTest の連携を検証します。
- MIT ライセンス、日英の貢献ガイド、非公開のセキュリティ報告窓口を追加しました。
- `audit --summary` の簡潔な JSON で、CI や AI が詳細を調べる指摘やルートを選べます。

- Link suggested denial tests to observed results with `suggestion_review`. Distinguish input rejection (422) from authentication or authorization denial (401/403).
- Set `Config.require_unchanged_on_denial = True` to fail CI when a required state comparison is missing or reports a change. The test selects the protected data and records the comparison.
- `suggestion_review` で拒否テスト候補と観測結果を照合し、入力検証の 422 と認証・認可の 401・403 を区別できます。
- `Config.require_unchanged_on_denial = True` を設定すると、拒否後の状態比較が欠けている場合や変化が報告された場合に CI が失敗します。比較対象と結果はテストが提供します。

[実行例 / Runnable example](https://github.com/disnana/fasty-safety/blob/v0.4.0/docs/examples/denial_state.py) · [設定方法](https://disnana.github.io/fasty-safety/authorization-testing.html#denial-state) · [Setup](https://disnana.github.io/fasty-safety/en/authorization-testing.html#denial-state)

## Install / インストール

Python 3.11+ · FastAPI `>=0.121,<1` · Pydantic `>=2.9,<3`

```sh
python -m pip install fasty-safety
```

To use the pytest plugin and NilTest together / pytest と NilTest を連携するとき

```sh
python -m pip install "fasty-safety[niltest,pytest]"
```

## Quick start / はじめに

Run these commands from the directory where you can import your FastAPI app. Replace `main:app` with your module and app name.

アプリをインポートできるディレクトリで実行します。`main:app` はモジュール名とアプリ名に置き換えてください。

```sh
fasty-safety inspect main:app
fasty-safety audit main:app --json
fasty-safety export main:app --format md
```

## What it checks / 確認できること

| Feature | What you can do / できること |
| --- | --- |
| Route inspection | List routes, dependencies, and response models / ルート、依存関係、応答モデルを確認 |
| Design audit | Compare registered routes with Python declarations and report mismatches / 登録済みルートと設計を照合し、差異を報告 |
| Authorization guards | Apply role, permission, and ownership checks / ロール、権限、所有者による認可を実行 |
| CI integration | Run an audit with pytest, check for design drift, and verify required NilTest request cases / pytest で監査し、設計の差分と必須の NilTest リクエストを確認 |
| Design reports | Export a route inventory as Markdown or JSON / ルートの一覧を Markdown または JSON に出力 |

Structural audits evaluate the app configuration and declarations. To verify that requests are allowed or denied as expected, run cases against your app.

構造監査はアプリの設定と設計を確認します。認可の許可・拒否の挙動は、アプリにリクエストを送るテストで確認します。

[Full changelog / 全バージョンの変更履歴](https://github.com/disnana/fasty-safety/blob/main/CHANGELOG.md) · [Security policy / セキュリティ方針](https://github.com/disnana/fasty-safety/security/policy) · [MIT License](https://github.com/disnana/fasty-safety/blob/main/LICENSE)
