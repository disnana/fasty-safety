# fasty-safety 0.6.0 に向けて

読みやすく書いた Python の宣言を、API の設計書、認可処理、監査基準、テスト要件に共通で使う。人間と AI のどちらも、何が確認できて、何が未検証かを追えるようにする。

> [0.5.0](https://github.com/disnana/fasty-safety/releases/tag/v0.5.0) が出発点。以下の未チェック項目とコード、JSON、表示例は提案。名前や構文は実装前に検討する。既存の [機能一覧](docs/features.md) と [使い方](docs/usage.md) を参照。

## 着手順と優先度

| 順番 | 優先度 | 取り組むこと | 完了判断 |
| --- | --- | --- | --- |
| 1 | P0 | 実効認可条件と宣言元 | 継承した条件と追加した条件を区別できる |
| 2 | P0 | NilTest の証拠自動記録と条件別の必須化 | どの条件で許可・拒否したか、未確認の条件は何かを判定できる |
| 3 | P0 | audit の拡充と判定の分類 | 指摘・未検証・対象外・CI の失敗理由を区別できる |
| 4 | P0 | AI 向けソース位置と調査順 | 概要から次の調査先とテストを選べる |
| 5 | P1 | Identity、日英コンソール、速度、IDE | 0.6.0 を目標に local で使い勝手と互換性を確認する |
| 6 | P2 | Resource と Authorized | 試験導入。正式 API への採用は検証後に判断する |
| 7 | P2 | MCP | 0.6.x 以降。先に JSON 契約を安定させる |

**次に着手する作業** は [管理者ルートの例](docs/examples/niltest_authorization.py) と local の `GET /admin/report` を使い、共通認証、継承したロール、個別の権限を一つの一覧にすること。既存の `EndpointSpec`、`checks`、`suggested_cases`、`case_evidence` を確認し、条件と証拠を対応付ける識別方法を決める。新しい記法を導入する前に現行の書き方で動かす。

## 1. 実効認可条件と継承（P0）

- [ ] `Endpoint` の継承をたどり、認証、ロール、権限、所有権、独自依存の宣言元と適用順を記録する。アプリ共通・ルーター共通の依存も登録情報と区別して示す。
- [x] `audit --context` の `dependency_sources` で、共通認証、継承したロール、子クラスの権限を宣言元付きで確認する。
- [ ] 親の必須条件を維持し、子の `checks` を追加する。矛盾、複数継承、同種の条件が複数ある場合をテストする。
- [ ] 同じ条件情報を登録、監査、設計出力、テスト要件に使う。既存の `Authorization` と標準ガードの扱いを文書化する。
- [x] ルート内のガードと拒否条件に識別子を付け、同じ種類でも実行されたガードを照合する。対応が一意に決まらない証拠は確認済みにしない。
- [ ] 認証主体の取得元と標準ガードの参照先を照合する。独自関数の内部や値の由来を判定できない場合は不明とする。

```json
{
  "effective_access": {
    "authentication": "required",
    "requirements": [
      {"kind": "role", "value": "admin", "declared_by": "Admin", "inherited": true},
      {"kind": "permission", "value": "report:read", "declared_by": "Report", "inherited": false}
    ]
  }
}
```

## 2. NilTest の証拠を自動記録する（P0）

[既存の認可テスト](docs/authorization-testing.md) と [状態維持の例](docs/examples/denial_state.py) を基に、テスト側で HTTP ステータスや比較結果を二重入力する手間を減らす。

```python
class ReportTests(AuthorizationTests):
    endpoint = Report
    anonymous = expect(401)
    member = expect(403)
    admin = expect(200)


class RefreshTests(AuthorizationTests):
    endpoint = Refresh
    owner = expect(200)
    different_owner = expect(403)
    missing_owner = expect(401)
    unchanged_on_denial = session_snapshot
```

- [x] 既存の NilTest ケースで `record_authorization_request()` を使い、1リクエストの実ステータスと標準ガードの結果を自動記録する。利用者、入力、検証条件、任意の状態取得はアプリ側で指定する。
- [x] メソッド、パステンプレート、実ステータス、実行された標準ガード、条件別の判定、任意の前後比較を結び付ける。状態値や具体 URL は保存しない。
- [x] `guard_review` では期待値やケース名だけで検証済みにしない。手動の `record_authorization_evidence()` は引き続き使えるようにし、自動観測との違いを示す。
- [ ] 入力検証による 422、認証段階の 401、所有権ガードによる 401、権限不足の 403、許可を区別する。ステータスだけで拒否したガードを推定しない。
- [x] `require_guard_evidence` で条件ごとのガード証拠を必須にし、監査 JSON に未検証の条件 ID と理由を出す。local の `/admin/report` と `/refresh` で証拠を1件ずつ外すと、NilTest 19件が合格しても CLI と pytest は失敗した。復元後は5条件すべて確認済み。
- [ ] 必須条件ごとに成功・失敗・未実行・証拠不足・重複・曖昧を集計する。拒否後の状態比較が未実施なら、状態維持を確認済みにしない。
- [x] `record_authorization_requests()` で順次・並行のリクエストを個別に記録し、応答の取得順と独立した番号を付ける。例外時の部分記録や監査終了後の書き込みをテストで確認する。
- [ ] 資格情報、ヘッダー値、Cookie、実際の ID、本文、DB スナップショットを出力しない。状態比較は比較結果だけを保存する。

## 3. audit の拡充と保証範囲（P0）

| 優先度 | 監査候補 | 確認する内容 |
| --- | --- | --- |
| 最優先 | 継承と認証主体 | 実効条件と宣言の整合性、主体の参照先 |
| 最優先 | 権限変更 | baseline と比較した条件の追加・削除・変更、影響するルート |
| 最優先 | テスト証拠 | 必須ガードごとの許可・拒否、状態比較の充足 |
| 高 | 入力制約 | Pydantic の数値範囲、長さ、必須性、別名の変更 |
| 高 | 応答契約 | 公開フィールドの追加・削除・型変更 |
| 高 | 対象範囲 | HTTP、mount、WebSocket 等の検査済み・未検査・対象外 |
| 高 | 除外設定 | 未使用、期限切れ、理由不足、適用範囲が広い ignore |
| 中 | 非推奨化 | deprecated の変更と移行状況 |
| 中 | OpenAPI | 公開仕様と登録された入出力・認証情報の整合性 |

- [ ] 既存の指摘 ID と比較機能を再利用する。各項目に根拠、推奨対応、適用条件、誤検知しうる例、正常系と失敗系のテストを用意する。
- [ ] `ERROR` は確定した不一致、`WARNING` は要確認、`INFO` は参考情報、`UNKNOWN` は判定材料不足とする。重要度と検証状態を別々に保持し、CI で何を失敗にするか設定できるようにする。
- [ ] 構造監査、設計照合、挙動、状態維持を別々に表示する。`not_run`、対象外、必須の未検証を区別し、`reasons` と終了コードを一致させる。
- [ ] 既存の `Config` で表現できる条件を整理し、重複する新オプションは増やさない。公開ルートを明示した場合と認証未宣言の場合を区別する。

```python
class Production(Config):
    mode = Mode.STRICT
    require_public_purpose = True
    require_response_model = True
    strict_ignores = True
    # 以下は候補
    require_authentication = True
    require_verified_guards = True
    require_complete_design = True


class CI(Production):
    require_behavior_tests = True
    require_unchanged_on_denial = True
    require_guard_evidence = True
    # 以下は候補
    require_complete_coverage = True
```

| 段階 | 確認できること |
| --- | --- |
| 宣言時 | 設定値の型や矛盾 |
| 登録時 | 必要な依存とガードの適用 |
| 起動時 | lifespan 実行時点のアプリ構成と設計の一致 |
| リクエスト時 | 標準ガードが取得した主体と条件による判定 |
| テスト時 | 指定した入力、利用者、観測した状態での挙動 |
| CI 時 | 未承認の設計差分と必須証拠の不足 |

比率には対象と分母を明記する。全条件のテスト合格から、独自認証の正しさ、ハンドラー内の全 DB 操作、未観測の副作用、デプロイ設定、アプリ全体の無欠陥までは保証しない。

## 4. AI が調査先を選べる JSON（P0）

- [ ] `--summary` で優先順位と理由を示し、`--context` で対象の宣言元、ハンドラー、認証、ガード、関連テストを追えるようにする。`model_delta`、`next_tests` と重複する情報は参照する。
- [x] `--context` の `locations` に、宣言クラス・ハンドラー・登録された依存の相対パスと行番号を出す。外部パッケージや取得不能な位置は `null`。
- [x] `review_queue` の優先度を再現可能な規則で決める。理由、次の操作、同順位の並び順を日英のレシピに記載。
- [ ] JSON の型、必須・任意フィールド、バージョン、後方互換性を定義する。旧 baseline、JSON のサイズ、決定的な出力をテストする。

```json
{
  "route": "GET /admin/report",
  "locations": {
    "design": {"file": "admin_report.py", "line": 18},
    "handler": {"file": "admin_report.py", "line": 26},
    "authentication": {"file": "libs/auth.py", "line": 34}
  },
  "review_queue": [
    {
      "method": "POST",
      "path": "/refresh",
      "priority": "high",
      "reason": "missing_matching_guard_denial",
      "next_action": "verify_guard_denial"
    }
  ]
}
```

行番号と未検証項目は説明用。local でソースを先に読まずに概要から対象を選び、詳細 JSON だけで確認済み条件、未検証条件、次のテストを説明できるか再検証する。

## 5. Python らしい認証・認可の共通化（P1）

```python
class CurrentUser(Identity):
    id: int
    role: Role
    permissions: frozenset[Permission]
    tenant_id: int


class Account(Endpoint):
    auth = Auth.REQUIRED
    identity = CurrentUser.resolve(authenticate)


class Admin(Account):
    prefix = "/admin"
    checks = CurrentUser.has_role(Role.ADMIN)


class Report(Admin, method=GET, path="/report"):
    purpose = "管理者が運用レポートを閲覧する"
    checks = CurrentUser.can(Permission.READ_REPORT)

    @staticmethod
    async def handler(db: DB) -> ReportResponse:
        return await db.get_report()


class DeleteUser(Admin, method=DELETE, path="/users/{user_id}"):
    checks = CurrentUser.can(Permission.DELETE_USER)


@DeleteUser.bind
async def delete_user(user_id: int, db: DB) -> None:
    await db.delete_user(user_id)
```

- [ ] `Identity` は認証済み主体の共通定義に限定し、アプリの `authenticate` と既存の `require_role()`、`require_permission()`、`require_owner()` を再利用する。
- [ ] 主体が取得できないときに処理を許可しない。欠損値、未知の値、取得例外、複数の認証主体をテストする。
- [ ] FastAPI の `Depends`、`Security`、スコープ、キャッシュの意味を維持する。依存の重複表示から実行回数を断定しない。
- [ ] 短い処理は静的な `handler`、長い処理は `.bind` で分離できるようにする。既存のクラス宣言・短縮形・直接の `checks` を維持する。
- [ ] local の登録・管理者ルートで、記述量、読みやすさ、定義ジャンプ、型補完、実際の許可・拒否を現行方式と比較する。

## 6. 人間向けの表示、速度、IDE（P1）

- [ ] `inspect --text`、通常の `audit`、`export --format md` に実効条件・根拠・未検証項目を反映する。日本語・英語、OS 既定と `--lang`、狭い端末、色なしの CI ログで確認する。
- [ ] 概要を先に表示し、詳細へ進めるようにする。未実行や対象が 0 件の場合の表示を定義する。以下は表示例。

```text
fasty-safety 0.6.0

  構造監査                  PASS
  設計照合                  PASS
  認証設定                  PASS
  認可条件                  PASS
  挙動テスト                PASS
  拒否後の状態維持          PASS

  HTTP ルート                8 / 8
  必須の認可条件            15 / 15
  未検証条件                 0
  対象外ルート               0
```

- [ ] 認可条件は登録時に確定し、各リクエストで監査用情報を組み立てない。監査単位で依存とモデルを再利用し、次回の変更を反映する。
- [ ] JSON 生成、ソース位置取得、モデル詳細解析は必要な場合だけ実行する。
- [ ] [既存ベンチマーク](benchmarks/README.md) を 1,000・10,000 ルート、固定・動的パスに拡張する。登録時間、監査時間、baseline 照合、出力サイズを 0.5.0 と比較する。
- [ ] 同等の認可処理を行う素の FastAPI とリクエスト処理時間を比較する。証拠記録の有効・無効を分けて測る。
- [ ] `ParamSpec`、`Generic`、`TypeVar` と静的なクラス定義を活用し、公開 API の docstring、設定値の補完、引数名と戻り値、定義ジャンプを確認する。
- [ ] mypy・Pyright に正常例と意図的な型エラー例を追加する。PyCharm の補完・検査は別途実測し、通常の関数を対照にする。

## 7. 試験導入とその先（P2）

### 所有権を確認したリソース

```python
class OwnedPost(Resource[Post]):
    load = get_post
    owner = Post.author_id


class UpdatePost(Account, method=PATCH, path="/posts/{post_id}"):
    resource = OwnedPost
    checks = OwnedPost.is_owner(CurrentUser.id)


@UpdatePost.bind
async def update_post(post: Authorized[Post], body: PostUpdate) -> PostPublic:
    return await post.update(body)
```

- [ ] 認証、サーバー側での取得、所有者照合、認可済みリソースの受け渡しを試作する。リクエストの自己申告値を所有者の根拠にしない。
- [ ] 特定 ORM への依存を避け、属性参照の型補助や取得済みデータの再利用を検証する。別アカウント、別テナント、所有者欠損、同時更新を試す。
- [ ] 更新時の条件付き書き込み、トランザクション、競合制御は永続化層との連携が必要。`Authorized` の型だけでは保証できない範囲を例示する。

### MCP（0.6.x 以降）

- [ ] JSON 契約の安定後、任意の追加依存で提供する。CLI と同じ判定処理を使う。
- [ ] `fasty.list_routes`、`fasty.describe_route`、`fasty.audit`、`fasty.compare_design`、`fasty.list_missing_tests` を候補とする。
- [ ] 既存 JSON の読み取りと、信頼済みアプリの import・テスト実行を区別し、実行範囲と返却データを文書化する。

## 8. local とリリース前の確認

- [ ] `local/試験的なコード` の `/users`、`/login`、`/users/me`、`/logout`、`/admin/report`、`/refresh` で検証する。試験用 DB は隔離し、ローカル固有のデータはコミットしない。
- [ ] 管理者ルートで未認証、ロール不足、権限不足、許可を独立に確認する。テスト用構成で必要な条件を欠いた場合に CI が失敗することも確認する。
- [ ] `/refresh` で本人、別アカウント、別セッション、入力不足の 422、入力検証後の所有者欠損の 401、拒否後の状態維持をリリース前に再確認する。
- [x] 同じ旧資格情報での `/refresh` は、2件とも認証通過まで待ち合わせて更新する。200と競合による401は1件ずつ。認証拒否の401とは `authorization_events` で区別する。
- [x] `require_concurrent_update_evidence` で両方の認証成功が更新開始より先だったことと、更新成功・競合が1件ずつだったことをCIで必須にする。失敗理由と対象リクエストを監査JSONから追える。local で200・401と NilTest 19件の成功を維持したまま、競合の証拠を除去・認証拒否へ置換すると CLI と pytest は失敗し、復元すると両方通過。
- [ ] 0.5.0 の local 実績は 8 ルート、NilTest 19 件、状態比較 15 件。件数に加え条件別の証拠を比較し、baseline は差分をレビューしてから更新する。
- [ ] 日英の機能一覧、使い方、実行例、仕組み、保証範囲、移行手順を分けて相互リンクする。Markdown と GitHub Pages の両方で確認する。
- [ ] FastAPI と依存の対応範囲を維持し、最小構成・対応バージョン、Windows・Linux、pytest、型検査、wheel、CLI、既存 JSON の互換性を CI で確認する。
- [ ] 正式公開時に CHANGELOG、PyPI 説明、版番号、GitHub Release の差分・貢献者・来歴証明、配布物の SHA-256 と再インストールを確認する。

---

## 0.5.0 完了記録

### Python と FastAPI

- [x] `.bind` とハンドラーの型注釈を維持し、宣言値と FastAPI の登録型を分けて Markdown・JSON に出す。
- [x] 型注釈だけの変更とリストの要素型の変更を基準 JSON と比較する。0.4 の基準も読み込めるようにする。
- [x] 同名モデルの公開フィールド変更を検出する範囲と、既定値などを出力しない方針を決める。
- [x] 動的な基底クラスを使わず型補完が効く書き方を PyCharm・mypy・Pyright で比較する。

### 監査と AI

- [x] 変更ルートと不足した証拠を結び付け、次に実行するテストを JSON から選べるようにする。
- [x] local の登録・権限・所有権ルートで型の比較と拒否後の状態維持を再確認する。
- [x] 大量ルートの監査時間と JSON サイズを 0.4.0 と比較する。

### ドキュメントと配布

- [x] ホームとドキュメントを分け、日英の目的別一覧からサンプルへ案内する。
- [x] GitHub Release に前後のコミット SHA、変更範囲、貢献者、PR、Issue、配布物の SHA-256 と来歴を自動掲載する。
- [x] 公開前に互換性 CI、wheel の実行例、日英ガイド、変更履歴、移行手順を確認する。

- [x] `inspect --compact` で関数の入力元と依存関係の参照を確認する。
- [x] 上限の追加・変更・削除、`model_delta` と `reasons`、設計出力での未実行表示を検証する。

### 確認結果

- [開発版の CI](https://github.com/disnana/fasty-safety/actions/runs/52487051162) で Python 3.11〜3.14、最小依存・互換性、配布用 wheel、mypy、Pyright を確認。
- [比較結果](benchmarks/README.md) と [移行手順](docs/baseline.md) を参照。0.4.0 の基準を実際の開発版 wheel に読み込ませ、変更 0 件を確認。
- [x] 日英の端末表示、固定パスの監査高速化、スキーマ v1 の JSON 軽量化、0.5.0 の配布説明を整備。
