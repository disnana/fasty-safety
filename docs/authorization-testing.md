# NilTest による認可テスト

認可ルールをリクエストで確認し、必須ケースが未実行または失敗したときに CI を失敗させるための連携です。NilTest は任意の依存関係です。

```sh
python -m pip install -e ".[test]"
```

シェルで `NILTEST_MODE=test` を設定します。PowerShell では `$env:NILTEST_MODE = "test"`、Bash では `export NILTEST_MODE=test` です。

## コンソールと pytest

コンソールでは `--niltest module:runner` を追加します。ランナーは監査対象の FastAPI アプリを引数に取り、`niltest.RunResult` を返す同期関数です。

```sh
fasty-safety audit docs.examples.niltest_authorization:app --design docs.examples.niltest_authorization --niltest docs.examples.niltest_authorization:run_authorization_cases --json
```

出力の `niltest` には合否、実行したケースの成功・失敗件数、必須ケースに関する指摘が入ります。終了コードは構造監査と認可テストが両方成功した場合に `0`、指摘やテスト失敗があれば `1`、オプションや読み込みのエラーがあれば `2` です。`--json` 指定時のランナーのログは標準エラーに出ます。

pytest では既存スイートに `fasty-safety-audit` のテスト項目を一件追加できます。

```sh
python -m pytest --fasty-safety-app docs.examples.niltest_authorization:app --fasty-safety-design docs.examples.niltest_authorization --fasty-safety-niltest docs.examples.niltest_authorization:run_authorization_cases
```

コンソール、pytest ともに NilTest の指定を省くと構造監査だけが走ります。pytest では `--fasty-safety-app` を指定して初めて監査が追加されます。オプションの代わりに、既存のテスト関数から `audit()` と `assert_authorization_coverage()` を直接呼ぶ形も使えます。

## 必須ケース

[実行できるサンプル](examples/niltest_authorization.py)は、FastAPI の TestClient から同じルートに対して未認証、一般ユーザー、管理者としてリクエストを送り、HTTP ステータスを NilTest で照合します。ケースには利用者の別名を渡し、認証情報はテスト用の関数内で解決します。テスト対象サービスでは、テスト用データで実際の認証・認可関数を通してください。

`assert_authorization_coverage(app, design=design, result=result)` は、すべての登録済み FastAPI HTTP ルートに設計があり、認証必須ルートに `anonymous` と `allowed` のケースがあることを確認します。認可チェックやロール等の制約が宣言されているルートには `forbidden` も必要です。NilTest の実行結果で、必須ケースがちょうど一度実行され、結果全体が成功したときに CI が通ります。

対象サービスの要件に応じて、別テナントのリソース、権限変更後のセッション、拒否時に状態が変わらないことなどを追加できます。実行必須のケース名を `required_cases=(...)` で指定します。マウント配下の FastAPI アプリは、そのアプリを個別に渡して確認します。

ここで確認できる 100% は、宣言した必須ケースの実行と成功です。未知の入力やデプロイ環境を含むサービス全体の安全性は、この範囲から判断できません。
