# 実行できるサンプル

[目次](index.md) · [English](en/examples.md)

[サンプルと開発環境](usage.md#サンプルと開発環境) の手順で準備し、リポジトリ直下で実行します。

## 登録済みの設計を確認する

```sh
fasty-safety inspect main:app
fasty-safety audit main:app --json
fasty-safety export main:app --format md --check
```

[main.py](../main.py) の公開ルートは `/health`、`/ping`、`/status` の3件です。監査結果は `structure_passed=true`、`behavior=not_run` です。最後のコマンドは設計表を標準出力に表示します。

## 型付きの POST を登録する

```sh
python -m docs.examples.typed_service
python -m mypy
```

[typed_service.py](examples/typed_service.py) は `POST /greetings` の宣言と `.bind` した関数を隣に置き、[型定義](examples/typed_models.py) を別ファイルから名前でインポートします。FastAPI は関数の引数と戻り値の型注釈から入出力モデルを決めます。サンプルは登録後のモデルとステータス `201` を検証し、mypy はハンドラーの戻り値と検査結果の型を確認します。

## 管理レポートを4通りの利用者で試す

PowerShell は `$env:NILTEST_MODE = "test"`、Bash は `export NILTEST_MODE=test` を先に実行します。

```sh
fasty-safety audit docs.examples.niltest_authorization:app --config docs.examples.niltest_authorization:CIConfig --niltest docs.examples.niltest_authorization:run_authorization_cases --json
```

[niltest_authorization.py](examples/niltest_authorization.py) はテスト専用の利用者を使って `GET /admin/report` を呼びます。期待値は構造監査合格、NilTest 4 件成功です。

| 利用者 | 管理者 | 閲覧権限 | HTTP |
| --- | --- | --- | --- |
| anonymous | — | — | 401 |
| member | ✗ | ✓ | 403 |
| admin_without_permission | ✓ | ✗ | 403 |
| admin | ✓ | ✓ | 200 |

各拒否ケースでは片方の条件だけを満たします。ランナー指定を外すと `CIConfig` により終了コードは `1` です。[使い方](guards.md) · [仕組み](architecture.md) · [認可テスト](authorization-testing.md)

[共通の認証と URL をまとめる](recipes.md) · [設計差分の確認](baseline.md)
