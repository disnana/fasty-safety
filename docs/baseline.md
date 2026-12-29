# 設計変更を CI で確認する

[目次](index.md) · [English](en/baseline.md)

## 基準を一度だけ保存する

```sh
fasty-safety export main:app --format json --check --output reviewed.json
```

終了コードが 0 で設計をレビューしたら、このファイルをバージョン管理に含めます。比較のたびに作り直すと変更を検出できません。更新するときは別名で書き出し、差分を確認してから置き換えます。

## CLI または pytest で比較する

```sh
fasty-safety audit main:app --baseline reviewed.json --json
python -m pytest --fasty-safety-app main:app --fasty-safety-baseline reviewed.json
```

変更がなければ `design_changes` は空配列です。追加・削除・変更があると構造監査が合格でも総合判定は失敗します。CLI は差分ありで 1、読み込みエラーや非対応のスキーマで 2 を返します。

## AI やレビュー支援ツールで読む

管理レポートのガードを変更した場合の JSON 抜粋です。

```json
{
  "passed": false,
  "structure_passed": true,
  "behavior": "not_run",
  "design_changes": [
    {"method": "GET", "path": "/admin/report", "kind": "changed", "fields": ["checks"]}
  ]
}
```

まず `method` と `path` で対象を特定し、前後の JSON の `fields` に挙がった項目を比較します。変更の種類は `added`、`removed`、`changed` です。ルートの並び順や監査メッセージは比較対象外です。各宣言の説明文、関数名、依存の順番も差分になります。関数内部の変更は [NilTest](authorization-testing.md) で確認します。

## 変更の影響とテスト結果をまとめる

`--baseline` で既存ルートの認証、認可チェック、依存関係、必須ケースが変わると `access_changes` に変更項目ごとの `before` と `after` が入ります。基底クラスの変更は影響する各ルートに現れます。

[NilTest の環境設定](authorization-testing.md) 後、レビュー済みのサンプルで実行します。

```sh
fasty-safety export docs.examples.niltest_authorization:app --format json --output report.json --check
fasty-safety audit docs.examples.niltest_authorization:app --context GET /admin/report --baseline report.json --niltest docs.examples.niltest_authorization:run_authorization_cases
```

`--context` は宣言どおりのメソッドとパスを指定します。変数を含むパスは `'/posts/{post_id}'` のように引用します。JSON の `application` と終了コードは全体、`context`、`findings`、`design_changes` は対象ルートの詳細です。ほかのルートに原因がある場合は `--context` を外して `--json` で確認します。

`case_statuses` は未実行なら `null`、実行時は必須ケース名ごとの結果配列です。空配列は該当名の実行がないことを示します。ケースの入力と応答本文は含みません。

## 型注釈から登録したモデルを追う（0.5 開発版）

独立した設計宣言が不要なら、リクエストと戻り値の型はハンドラーに一度だけ書けます。新しい設計出力の `observed_models` には、同じメソッドとパスで FastAPI が実際に登録した型が並びます。該当ルートがなければ空配列です。型名やリストの要素型が変わると `design_changes[].model_changes` に変更前後が出ます。同名クラス内部のフィールド変更は比較しません。旧版の基準では従来どおり宣言だけを比較します。登録型も追うには新しい出力をレビューして基準を更新します。
