# NilTest による認可テスト

[目次](index.md) · [English](en/authorization-testing.md)

認可ルールをリクエストで確認し、必須ケースが未実行または失敗したときに CI を失敗させるための連携です。NilTest は任意の依存関係です。

```sh
python -m pip install -e ".[test]"
```

シェルで `NILTEST_MODE=test` を設定します。PowerShell では `$env:NILTEST_MODE = "test"`、Bash では `export NILTEST_MODE=test` です。

[サンプルの実行手順と期待値](examples.md) · [判定の仕組み](architecture.md)

## コンソールと pytest

コンソールでは `--niltest module:runner` を追加します。ランナーは監査対象の FastAPI アプリを引数に取り、`niltest.RunResult` を返す同期関数です。

```sh
fasty-safety audit docs.examples.niltest_authorization:app --niltest docs.examples.niltest_authorization:run_authorization_cases --json
```

出力には構造監査と挙動テストの結果が並びます。JSON では `structure_passed` が構造監査の合否、`behavior` が挙動テストの `passed`、`failed`、`not_run` を示します。`niltest` には実行したケースの件数と必須ケースの指摘が入ります。終了コードは実行した確認がすべて成功した場合に `0`、指摘やテスト失敗があれば `1`、オプションや読み込みのエラーがあれば `2` です。`--json` 指定時のランナーのログは標準エラーに出ます。

pytest では既存スイートに `fasty-safety-audit` のテスト項目を一件追加できます。

```sh
python -m pytest --fasty-safety-app docs.examples.niltest_authorization:app --fasty-safety-niltest docs.examples.niltest_authorization:run_authorization_cases
```

コンソール、pytest ともに `register()` で記録した設計を再利用します。明示的に指定する場合は、コンソールの `--design` または pytest の `--fasty-safety-design` を使います。NilTest の指定を省くと構造監査だけが走ります。既存のテスト関数から `audit()` と `assert_authorization_coverage()` を直接呼ぶ形も使えます。

pytest で合格時の監査結果を表示する場合は `-rP` を指定します。

### CI で挙動テストを必須にする

```python
from fasty_safety import Config


class CIConfig(Config):
    require_behavior_tests = True
```

CLI の `--config module:CIConfig`、または pytest の `--fasty-safety-config module:CIConfig` で適用します。NilTest ランナーを指定し忘れた場合、構造が合格でも監査コマンドまたは pytest の監査項目が失敗します。JSON には `"behavior_required": true` と `"behavior": "not_run"` が入ります。この設定は CLI の `audit` と pytest の監査項目に適用されます。起動時の `protect()` とエクスポートの監査は構造を確認します。

## 必須ケース

[実行できるサンプル](examples/niltest_authorization.py)は、FastAPI の TestClient で未認証、一般ユーザー、操作権限のない管理者、操作権限を持つ管理者から同じルートにリクエストを送り、HTTP ステータスを NilTest で照合します。ケースには利用者の別名を渡し、認証情報はテスト用の関数内で解決します。テスト対象サービスでは、テスト用データで実際の認証・認可関数を通してください。

`assert_authorization_coverage(app, result=result)` は、すべての登録済み FastAPI HTTP ルートに設計があり、認証必須ルートに `anonymous` と `allowed` のケースがあることを確認します。認可チェックやロール等の制約が宣言されているルートには `forbidden` も必要です。NilTest の実行結果で、必須ケースがちょうど一度実行され、結果全体が成功したときに CI が通ります。

対象サービス固有の条件は、たとえば `authorization_cases = ("ログアウト後にセッションが失効する",)` のように対象の `Endpoint` に宣言します。NilTest のケース名と一致させると、コンソールと pytest の両方で実行が必須になり、基底クラスで宣言したケースも引き継がれます。テスト単位で必須ケースを追加する場合は `required_cases=(...)` が使えます。マウント配下の FastAPI アプリは、そのアプリを個別に渡して確認します。

ここで確認できる 100% は、宣言した必須ケースの実行と成功です。未知の入力やデプロイ環境を含むサービス全体の安全性は、この範囲から判断できません。

[共通の認証と URL をまとめる](recipes.md) · [設計差分の確認](baseline.md)

## 拒否テストの候補を探す

`fasty-safety export docs.examples.niltest_authorization:app --format md` でチェックリストを表示します。JSON の各ルートでは `suggested_cases` を参照します。ロール違い、権限不足、所有者違い、所有者 ID の欠落、認証済みの本人 ID の欠落を標準ガードから導きます。他の条件を満たしたまま一つずつ変えます。候補は実行前の提案です。必須化するには実リクエストのケースを書き、名前を `authorization_cases` に加えます。

`require_owner` では、有効な入力と認証済みの資格情報を使い、テスト中の1リクエストだけ `actor_id` の取得結果を `None` にします。所有者 ID は正常なままにし、取得関数が呼ばれたこと、拒否されたこと、保存状態が変わらないことを検証します。差し替えを戻して同じ資格情報で再試行し、成功も確認します。観測した拒否は `record_authorization_evidence` の `condition="missing_actor"` で記録します。未認証の `anonymous` や所有者側の `missing_owner` は別の条件です。

## JSON 用の証拠を記録する {#record-evidence}

NilTest のケース内で、すでに送ったリクエストのステータスと、テストで比較した状態を記録できます。

```python
from fasty_safety.niltest import record_authorization_evidence

record_authorization_evidence(
    refresh_forbidden_case,
    condition="different_owner",
    http_statuses=(response.status_code,),
    state_unchanged=(before == after),
)
```

値は従来どおり NilTest の期待結果でも検証します。`audit --context ... --niltest ...` は、一意に実行された必須ケースにこの記録を結び付けます。入力、レスポンス本文、ヘッダー、DB の内容は自動で取り込みません。ケース名や設計の説明文にも資格情報を入れないでください。記録が存在しても、判定は `case_statuses` で確認します。

## 拒否後の状態維持を必須にする {#denial-state}

```python
from fasty_safety import Config


class CIConfig(Config):
    require_unchanged_on_denial = True
```

上記の CLI・pytest の設定で有効にします。既定は無効で、有効にすると NilTest ランナーも必須です。リクエスト前に保護対象の値をコピーし、書き込みの完了を待って再取得します。上の例のように比較結果を `state_unchanged` に渡します。監査ログへの追記など、意図した変化は比較対象から外します。

- 必須の `anonymous`・`forbidden` と標準ガードの各候補に 401・403 の証拠が必要です。標準ガードには具体的な条件名を、独自の拒否には `forbidden` を使います。
- 必須ケースに記録した拒否（401・403・422）ごとに比較が必要です。422 だけではガードの拒否を確認できません。成功した書き込みを含む `concurrent` の観測は対象外です。
- 任意名の独自ケースは記録がないと拒否と特定できません。明示的に記録してください。比較範囲と結果はテストが提供します。監査側で DB を直接検査する機能はありません。

[JSON の読み方](recipes.md#state-review) · [試験アプリの検証例](validation.md)

リポジトリ直下で `NILTEST_MODE=test` を設定し、[版番号を更新する例](examples/denial_state.py) を実行します。管理者だけが更新でき、3 ケースが成功し、拒否後の比較は `state_review.checked_count` が 2 になります。

```sh
fasty-safety audit docs.examples.denial_state:app --config docs.examples.denial_state:CIConfig --niltest docs.examples.denial_state:run_cases --json
```

### ガードの拒否を条件ごとに確認する

NilTest のケースで `record_authorization_request()` に、TestClient で1件だけ送る関数と検証したい条件を渡します。応答のステータスと、リクエストの処理中に標準ガードが出した拒否を記録します。返り値は元のレスポンスなので、NilTest の期待値との照合にも使えます。

```python
from fasty_safety.niltest import record_authorization_request

response = record_authorization_request(
    case_name,
    lambda: client.get("/admin/report", headers=member_headers),
    condition="different_role",
    snapshot=read_grants,
)
return response.status_code
```

`snapshot` を指定すると、送信前後に読み取った不変の値を比較し、結果の真偽値だけを保存します。状態比較が不要なら省略できます。通常は `TestClient(..., follow_redirects=False)` を使います。リダイレクトで得た応答や、観測したリクエストとメソッド・パスが一致しない応答はガードの証拠になりません。複数のリクエストをまとめて観測する既存のテストでは、引き続き `record_authorization_evidence()` を使えます。

`audit --niltest module:runner --context GET /admin/report` の JSON で `context.guard_review` を読みます。ルート内の `condition_id` は `check-1/different_role` のような識別子です。同じルートの `dependency_sources[].guard_id` がガードの宣言元を示し、`case_evidence` のケースごとの `guard_decisions` が実行時の拒否を示します。ガードの並びが変わると番号も変わるため、実行間ではメソッド、パステンプレート、現在の宣言と合わせて比較してください。

`denial_verified` には一意に成功した NilTest ケース、ルートと条件が一致する標準ガードの拒否、および一致する 401 または 403 が必要です。422、ガード観測のない 401・403、観測前の失敗では `unverified` のままです。JSON に資格情報や実際のリクエスト URL は記録しません。CI で条件別の証拠を必須にするには、構成クラスで次を設定します。

```python
from fasty_safety import Config

class CIConfig(Config):
    require_guard_evidence = True
```

```sh
fasty-safety audit main:app --config policy:CIConfig --niltest tests.auth:run_cases --json
```

pytest では同じ構成を `--fasty-safety-config policy:CIConfig` で指定します。NilTest のケースが全件成功しても、標準ガードの必須条件に一致する拒否証拠が欠けると監査が失敗します。`--context` で表示するルートを絞っても、判定範囲はアプリ全体です。`require_unchanged_on_denial` を併用すると状態維持も別途確認します。

`--json` の `guard_evidence_review` に必須件数、確認済み件数、未検証のルートと `condition_id` が出ます。`--summary` と `--context` では `application.guard_evidence_review` を読みます。失敗理由の一覧に `guard_evidence_failed` が入り、問題ごとに `missing_matching_guard_denial` または `niltest_not_run` が付きます。設計が取得できない場合はレビュー全体に `missing_design` が付きます。

既定は無効です。設計に標準ガードの対象条件がなければ、この設定による必須件数は0件です。独自ガードと認証関数の挙動は、それぞれのテストで確認してください。

### 複数のリクエストを分けて記録する

同じ NilTest ケースから複数のリクエストを送るときは `record_authorization_requests()` を使えます。各コールバックは1件のリクエストを送ります。既定では順番に実行し、`concurrent=True` でスレッドプールを使います。

```python
from fasty_safety.niltest import record_authorization_requests

def refresh_once():
    return client.post("/refresh", json=old_credentials)

responses = record_authorization_requests(
    case_name, (refresh_once, refresh_once), condition="concurrent", concurrent=True,
)
return tuple(sorted(response.status_code for response in responses))
```

戻り値と証拠は実行完了順に関係なく、渡した順に並びます。ルート詳細の `case_evidence[case_name]` には各リクエストのステータスとガード拒否が1件ずつ記録されます。`batch.id` はケース内のバッチ番号、`batch.request_number` はバッチ内の1始まりの番号です。コールバックが例外を送出した場合、そのバッチの証拠は記録されません。

たとえば同じ旧資格情報による更新が200と401になったとき、ケースの期待値で成功が1件だけであることを検証でき、JSONでは401の応答を番号で特定できます。`guard_decisions` が空なら、標準ガードによる拒否は観測されていません。並行する成功リクエストが状態を書き換えうるため、並行バッチの401は拒否後の状態維持の証拠には含めません。状態維持は別の単独リクエストで比較します。

### 同じ401を処理段階で区別する

アプリ固有の認証や条件付き更新には、実際の分岐で `record_authorization_event(request, event)` を呼べます。`AuthorizationEvent` は認証成功・認証拒否・条件付き更新開始・更新成功・更新競合の固定値を提供します。たとえば条件付き更新で対象行が0件だった分岐に、次の記録を追加します。

```python
from fasty_safety import AuthorizationEvent, record_authorization_event

if updated_rows == 0:
    record_authorization_event(request, AuthorizationEvent.CONDITIONAL_UPDATE_CONFLICT)
    raise invalid_refresh_credentials()
```

`record_authorization_request()` や `record_authorization_requests()` で観測したリクエストでは、`case_evidence` の各項目に `authorization_events` が入ります。イベントは発生順に並び、HTTP メソッド、パステンプレート、固定のイベント名を持ちます。同時実行バッチでは、同じバッチ内の発生順を示す `sequence` が追加されます。通常のリクエストでの応答は変わりません。条件付き更新の失敗理由は、実装がその分岐で記録したイベントから判断します。401というステータスだけからは推定しません。

local の `/refresh` では、同じ旧資格情報を使う2件を認証後の所有者チェック前で待ち合わせます。NilTest は2件が認証を通り、更新は200と401が1件ずつになることを確認します。JSONでは200と競合の401の両方に `authentication_passed` と `conditional_update_started` が記録され、最後にそれぞれ `conditional_update_applied` と `conditional_update_conflict` が並びます。更新後に旧資格情報で再試行した401は `authentication_rejected` です。

### 同時更新の証拠をCIで必須にする

`require_concurrent_update_evidence` に必須の NilTest ケース名を指定します。ケース名は対象ルートの `authorization_cases` に登録します。既定は空で、指定した場合は CLI と pytest の監査で判定します。

```python
from fasty_safety import Config

class CIConfig(Config):
    require_concurrent_update_evidence = ("Concurrent refresh accepts the previous credential only once",)
```

対象ケースが一意に合格し、同じ同時実行バッチに2件の証拠が必要です。各リクエストで認証成功、条件付き更新開始、更新結果を観測し、バッチ内の `sequence` で両方の認証成功がいずれの更新開始よりも先であることを確認します。成功は2xxと `conditional_update_applied`、競合は401と `conditional_update_conflict` がそれぞれ1件必要です。同じケースで複数バッチを記録した場合は、すべてを照合します。

監査JSONは `concurrent_update_review` に合否、対象件数、未確認のケースと理由を出します。`--summary` と `--context` では `application.concurrent_update_review` に入ります。競合のイベントがなければ `missing_update_conflict`、認証拒否を観測した場合は `concurrent_authentication_rejected` です。監査失敗時は `reasons` に `concurrent_update_evidence_failed` が入ります。証拠に資格情報は記録しません。同じ資格情報を使用する条件は NilTest の入力で作ります。
