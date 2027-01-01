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

## 0.5 から 0.6 へ移行する

0.5.0 が出力した設計 JSON は、スキーマ v1 のまま 0.6.0 の `--baseline` で読めます。実際の設計差分を確認してから基準を更新してください。既存のCLIオプション、`record_authorization_evidence()`、監査の既定の判定は引き続き使えます。

機械処理では既知のフィールドを読み、新しいフィールドを許容してください。概要には `review_queue`、ルート詳細には `dependency_sources`、`locations`、`guard_review` が加わります。新しい記録APIを使うと、`case_evidence` に `batch` や `authorization_events` が含まれる場合があります。位置が取得できない場合は `null` になります。ガード識別子はルート内で照合します。

CIで証拠を必須にする場合は、実リクエストを記録する NilTest ランナーを用意してから、`require_guard_evidence` または `require_concurrent_update_evidence` を設定します。詳細は [認可テストの使い方](authorization-testing.md) を参照してください。

## 0.4 から 0.5 へ移行する

設計 JSON はスキーマ v1 のまま、差分を追いやすいように 1 ルート 1 行で出力します。空白や改行は照合に影響しません。ハンドラーの引数と戻り値に型を書けば、登録された型を追跡できます。独立した設計と照合したい場合は `request` と `response` も宣言します。

1. まず旧版の基準で監査します。0.4 の基準では従来の設計宣言だけを比較します。
2. `fasty-safety export main:app --format json --check --output candidate.json` で別名保存します。登録型とフィールドをレビューし、CI の読み取り側を更新してから基準を切り替えます。
3. `fasty-safety audit main:app --baseline candidate.json --summary` で変更ルートを選びます。`fields` に `observed_models` があれば、`model_delta` で個々の変更を確認します。変更前後の全体は `--summary` を `--context POST /users --verbose` などに置き換え、`model_changes` を読みます。

各ルートの `observed_models` にはメソッドとパスが一致した FastAPI の登録内容が並びます。空配列は該当なしです。`request_fields` と `response_fields` では入れ子の Pydantic モデルも対象に、名前・型・単純な文字列の別名を記録します。入力は必須性とフィールドに直接指定した `min_length`・`max_length` も記録し、出力は計算フィールドを含め、`exclude=True` のフィールドを省きます。既定値・例・Literal の値は出力しません。外部共有時には名前も確認してください。

比較対象はモデルの定義です。独自のシリアライザー、ルート側の出力絞り込み、複雑な別名、その他の制約や実際のレスポンスは別に確認してください。フィールドの順番だけの変更も差分になります。

### 次のテストを選ぶ

`--baseline` 実行時は概要・全体・ルート別 JSON の `design_changes[].next_tests` を読みます。追加・変更したルートの未実行、不足、重複、未成功のケースを示します。`--niltest` を指定するとガードの証拠不足も、[状態維持を必須にする](authorization-testing.md#denial-state)と比較漏れも追えます。各項目には理由と、特定できたケース名・条件が入ります。項目の省略は、この確認範囲で追加作業が見つからなかったことを示します。網羅性の保証はありません。削除や説明文だけの変更では候補を作りません。設計差分が残る限り CI は失敗します。

### 指摘がないのに失敗した理由を読む

失敗時は `--json` の `reasons`、概要・ルート別の `application.reasons` に該当する理由が並びます。構造は `structure_failed`、設計変更は `design_changed`、挙動の失敗は `behavior_failed`、必須の挙動テスト未実行は `behavior_not_run`、状態確認の失敗は `state_review_failed` です。任意テストの未実行は失敗理由に含みません。設計出力では `audit.passed` も `audit.structure_passed` も構造の判定です。NilTest は実行されず、`audit.behavior` は `not_run` です。

モデル名変更時の `fields_equal: true` は記録した項目の一致を示します。独自の検証処理までは比較しません。制約値の null は記録なしを示します。移行直後には以前からあった制約が初めて差分に出る場合があります。
