# 実行できるサンプル

[目次](index.md) · [English](en/examples.md)

公開版で認可の宣言から CI まで通して試す場合は、[総合サンプル](walkthrough.md) から始められます。このページの個別例は [サンプルと開発環境](usage.md#サンプルと開発環境) の手順で準備し、リポジトリ直下で実行します。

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

[総合サンプル](walkthrough.md) で、同じ管理レポートを未認証・一般メンバー・閲覧権限のない管理者・閲覧できる管理者の4通りで呼びます。証拠を記録するとCIが通り、記録を省くとどの条件が未確認かをJSONで確認できます。

[共通の認証と URL をまとめる](recipes.md) · [設計差分の確認](baseline.md)
