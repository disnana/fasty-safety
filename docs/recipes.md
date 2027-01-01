# 開発中にやりたいことから探す

[目次](index.md) · [English](en/recipes.md)

初回は [インストール](usage.md) を済ませてください。コマンドはリポジトリ直下で実行できます。

## 既存の FastAPI アプリを調べたい

```sh
fasty-safety inspect main:app
fasty-safety audit main:app --lang ja
```

最初にルートの登録順と依存関係を確認します。`SEC008` は認証方針が未定義、`SEC010` は照合中の設計にそのルートがないことを示します。

[設計の下書きを作る](usage.md) · [指摘 ID 一覧](features.md)

## 管理 API ごとに同じ認証を書きたくない

共通の URL、認証、ロールを基底クラスに置きます。各操作には差分だけを書きます。以下は[実行サンプル](examples/niltest_authorization.py)からの抜粋です。

```python
class AdminEndpoint(Endpoint):
    prefix = "/admin"
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role("admin", current_role=current_role)


class AdminReport(AdminEndpoint, method=GET, path="/report"):
    checks = require_permission("report:read", current_permissions=current_permissions)
```

`GET /admin/report` には管理者ロールと閲覧権限の両方が必要です。派生クラスの `checks` は基底の判定に追加されます。

[所有者だけに許可する](guards.md) · [継承の仕組み](architecture.md) · [4種類の利用者で試す](examples.md)

## 期待した 403 が返るか確認したい

PowerShell では `$env:NILTEST_MODE = "test"`、Bash では `export NILTEST_MODE=test` を先に実行します。

```sh
python -m docs.examples.niltest_authorization
```

4件が成功します。一般利用者には閲覧権限だけを、別の利用者には管理者ロールだけを付け、片方だけでは拒否されることを確認します。

[自分の API に必須テストを追加する](authorization-testing.md) · [拒否後の DB 状態を確かめる](validation.md)

## PR で権限や公開範囲の変更を見たい

```sh
fasty-safety export main:app --format md --check
```

レビュー表と構造監査を表示します。以前の設計との差を CI や AI で扱う場合は、[設計差分の確認](baseline.md) に進んでください。

## 公開理由や応答モデルの書き忘れを防ぎたい

以下を `policy.py` に保存します。

```python
from fasty_safety import Config


class Review(Config):
    require_public_purpose = True
    require_response_model = True
```

```sh
fasty-safety audit main:app --config policy:Review
```

同梱アプリでは `/ping` と `/status` の公開理由が未記入なので `SEC015` が出ます。各クラスの `purpose` に理由を記載します。応答モデルの設定漏れは `DES003` です。[判定条件](architecture.md)

## AI に一つのルートだけ渡したい {#ai-review}

`--summary` でアプリ全体の判定、指摘 ID と場所、設計差分があれば変更箇所を取得します。詳しい確認が必要なルートを選び、`--context` でそのルートの情報を取得します。

`review_queue` は調査するルートを1ルート1件で並べます。先頭の `method` と `path` を `--context` に渡し、`reason` と `next_action` で何を見るか決めます。たとえば `missing_matching_guard_denial` と `verify_guard_denial` が並んでいれば、詳細の `guard_review` と `case_evidence` を確認します。

ルートに複数の理由がある場合は、指摘、ガード証拠、同時更新の証拠、拒否後の状態、認可宣言の差分、変更ルートの未確認テスト、その他の設計差分の順に先頭の理由を採用します。最初の5種類は `high`、残りは `medium` です。同じ優先度では HTTP メソッド、パステンプレートの順に並びます。アプリ全体の問題は `application` と `findings` を読みます。

`context.dependency_sources` はルート設計の依存関数とガードを適用順に表示します。`declared_by` でクラス、`attribute` で宣言した属性、`inherited` で継承かどうかを確認できます。管理者レポートの例では認証とロールが親クラス由来で、閲覧権限はルート固有です。FastAPI に登録された依存関係は `context.routes[].dependencies` で確認できます。

ソースを開くときは `context.locations` を確認します。`design` は宣言クラス、`registered[].handler` はハンドラー、`registered[].dependencies` は登録された依存関数とその下位依存の位置です。`registered[].order` は `context.routes[].order` と一致するので、同一メソッド・パスの登録が複数あっても対応を追えます。

位置は実行したディレクトリを基準とする `file` と、1から数える `line` です。アプリのルートディレクトリから実行してください。外部ファイル、インストール済みの依存パッケージ、ソース位置を取得できないオブジェクトは `null` になります。位置は `--context` で選んだルートだけに出力されます。

`routes` を読むと、指摘が0件でも調査対象を選べます。各行は登録済み HTTP ルートの `method`、`path`、宣言上の `auth`、`guards` を含みます。たとえば `auth == "required"` かつ `guards` が空でないルートを選ぶと、認可ガード付きのルートに絞れます。設計がない場合は `auth: null` です。

```sh
fasty-safety audit docs.examples.niltest_authorization:app --summary
fasty-safety audit docs.examples.niltest_authorization:app --context GET /admin/report
```

設計、ハンドラー名、依存関係、拒否テスト候補を JSON にまとめます。[差分とテスト結果も含める](baseline.md)

エージェントに渡す前に、目的・説明・ケース名といった自由記述欄を確認してください。必要なルートの JSON を渡し、次のように依頼できます。

> `context.declaration` と `context.routes` を比べ、根拠としてフィールド名を挙げてください。構造監査の指摘、実行済みのテスト、未実行のテスト候補を区別してください。追加するテストは、利用者の条件と確認したい結果を示してください。

`application` はアプリ全体の判定です。対象ルートの `findings` が空でも、アプリ全体に指摘が残ることがあります。`case_statuses` が `null` の場合は挙動を未検証として扱います。

`--niltest` を指定すると、`context.case_review` から対象ルートの必須ケースの不足を拾えます。

| キー | 読み方 |
| --- | --- |
| `missing` | 同じ名前の実行結果がない |
| `repeated` | 同じ名前の実行結果が複数ある |
| `not_passed` | 結果は1件あるが、成功を示していない |

`case_review: null` は NilTest の結果または設計宣言がない場合です。各配列が空なら、対象ルートの宣言上の必須ケースには上記の問題がありません。監査全体の判定は `application` で確認します。

`case_evidence` は、必須ケース名ごとにテスト作者が明示的に記録した観測値です。`condition`、`http_statuses`、記録した場合の `state_unchanged` から、何を確かめたかを説明できます。キーがないケースは、観測値を記録していないか、実行結果が一意に対応しません。[証拠を記録する](authorization-testing.md#record-evidence)

`suggestion_review` は候補ごとの状態と関連ケース名を返します。成功した必須ケースの証拠を、条件が一意に対応するときに結び付けます。

| 状態 | 読み方 |
| --- | --- |
| `denial_verified` | 条件に対応する証拠で HTTP `401` または `403` を確認 |
| `request_rejected` | 条件に対応する証拠で HTTP `422` を確認。認可ガードの実行は確認できない |
| `unverified` | 拒否の証拠がないか、記録が上記のステータスに揃っていない |
| `ambiguous` | 同じ条件を持つ候補が複数あり、証拠を一つの候補に対応づけられない |

この対応はテストが付けた条件と観測ステータスに基づきます。他の条件を満たすテストを用意し、特定のガードを検証する場合は、そのガードが判定するところまでリクエストを通します。

同じ条件で入力段階の `422` とガードによる `401`・`403` を別のケースとして確認した場合、`denial_verified` の `case_names` はガード側のケースを指し、`request_rejection_case_names` は `422` 側を指します。

同じ `401` でも、未認証は `anonymous`、認証後に本人 ID を取得できない場合は `missing_actor`、所有者 ID を取得できない場合は `missing_owner` です。`case_evidence` の `condition` はテストが記録した条件です。HTTP ステータスだけでは拒否の原因は特定できません。

概要の `findings` には指摘 ID、場所、確度が入ります。`niltest.problem_count` は失敗件数とは別に、必須ケースの不足などの検証上の問題数を示します。アプリ設定やミドルウェアの指摘、NilTest の失敗理由を詳しく読むには `--json` を使います。監査が失敗して終了コードが `1` になった場合も JSON を読み取れます。

関連するルートをまとめて比較する場合は、`--context` を繰り返します。

```sh
fasty-safety audit main:app --context GET /health --context GET /status
```

2件以上の異なるルートを選ぶと、結果は共通の `application` と、指定順の `route_contexts` に分かれます。各要素には従来どおり `context`、`findings`、比較時の `design_changes` が入ります。同じルートは一度だけ含まれます。構造監査と、指定した場合の NilTest は一度ずつ実行されます。未登録でも保存済み設計との差分にあるルートは選べます。どの情報にも存在しないルートを指定すると終了コードは `2` です。

## 状態比較の漏れを探す {#state-review}

[状態維持を必須にした場合](authorization-testing.md#denial-state)、`--json` は `state_review`、`--summary` と `--context` は `application.state_review` を読みます。項目がなければ設定は無効です。`behavior` が `passed` でも状態確認に失敗すれば終了コードは 1 です。判定はアプリ全体が対象で、`checked_count` は状態維持を確認できた観測数です。

`problems` の `method`・`path`・`condition`・`case_name`（候補に対応するケースを特定できなければ null）から調査先を選びます。`missing_comparison` は比較を追加、`state_changed` は書き込みと比較範囲を調査、`unverified_denial` はテスト結果と HTTP 証拠を確認、`ambiguous_denial` はケース名の共有や同条件のガード重複を確認します。

## 変更したルートの確認漏れを探す

[基準との比較](baseline.md) に `--summary` と NilTest ランナーを指定します。次の例では本人 ID が欠けたケースについて状態比較の記録を確認します。詳細は `--context POST /refresh` で取得できます。

```json
{
  "method": "POST",
  "path": "/refresh",
  "kind": "changed",
  "fields": ["observed_models"],
  "next_tests": [
    {
      "condition": "missing_actor",
      "case_name": "Ownership guard rejects an unresolved actor without changing the session",
      "reason": "missing_comparison"
    }
  ]
}
```

## 依存関数の入力元をたどる

```sh
fasty-safety inspect main:app --compact
```

`dependencies` の整数を同じ出力の `dependency_catalog` の添字（0 始まり）としてたどります。同じ宣言を参照する箇所はすべて残します。参照の数から実行回数は判断できません。`--compact` を外すと入れ子の表示に戻ります。

`input_sources` は各関数の直接の引数名と入力元（`body`・`query`・`path`・`header`・`cookie`・`request`・`connection`）を示し、値は記録しません。Request を受け取る関数が何を読むか、同じ依存から取り出した ID が同じ由来かまでは分かりません。[実リクエストと状態比較](authorization-testing.md)を併用してください。
