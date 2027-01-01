# 変更履歴 / Changelog

## 0.6.0

- 条件ごとのガード拒否に識別子を付け、NilTestの実リクエストと照合。 `require_guard_evidence` で証拠不足をCIの失敗にできます。 Link guard denials to individual conditions and require observed evidence in CI.
- `record_authorization_request()` と `record_authorization_requests()` を追加。HTTP応答と標準ガードの拒否を取り込み、ジョブの完了順に関係なくリクエストごとに記録します。 Capture single and batched request evidence, including concurrent batches in submission order.
- `record_authorization_event()` は認証と条件付き更新の実行箇所を固定イベントで記録します。 `require_concurrent_update_evidence` で、2件の認証がどちらの更新よりも先で、成功と競合が1件ずつであることを必須にできます。 Record application checkpoints and require evidence for concurrent conditional updates.
- `audit --summary` に調査順を示す `review_queue` を追加。 `--context` は依存関数の宣言元、相対ソース位置、確認済み・未検証の条件を出力します。 Follow a prioritized review queue and find declaration provenance, source locations, and evidence in route details.
- 設計 baseline のスキーマ v1 を維持しました。既存の証拠記録APIを利用でき、新しいCIゲートは任意です。 Keep schema v1 design baselines and the existing evidence API. The new CI gates are opt-in.
- 開発用の mypy は 1.19 から 2.x まで使えます。 Development checks support mypy 1.19 through 2.x.

## 0.5.0

- 端末でルート、入力元、依存関数を日英表示。Read routes, inputs and dependency trees with `inspect --text --lang ja` or `--lang en`.
- `.bind` の引数と戻り値を `ParamSpec` で明示。Preserve parameter names and return types for typed handlers.
- 固定パスの監査を高速化し、設計 JSON を 1 ルート 1 行に圧縮。Reuse declarations within one audit and keep schema v1 compatible.

- `inspect --compact` で依存を参照形式にし、各関数の入力元を表示。Inspect declared input sources and compact repeated dependency declarations.
- 入力の最小・最大長とモデル差分を `model_delta` に表示。全体の比較は `--verbose`。Review length constraints and concise model changes, with full details via `--verbose`.
- 監査失敗の `reasons` と設計出力の `audit.behavior` を追加。Distinguish failure reasons and identify unexecuted behavior tests in exports.

- 同名の Pydantic モデルでフィールドの増減、型、入力の必須性、単純な別名の変更を検出。Track field names, types, input requirements and simple aliases inside models.
- `design_changes[].next_tests` に未実行・失敗・不足した証拠を表示。Link changed routes to outstanding tests and evidence gaps.
- 静的な `handler` と `.bind` の公開例を mypy と Pyright で確認。Check both inline static handlers and separate typed handlers with mypy and Pyright.

- 登録済みの入出力型を設計出力に含め、型注釈に由来する変更も基準と照合します。Track FastAPI's registered body and response types in design exports and baseline comparisons.

## 0.4.0

- `require_unchanged_on_denial` で拒否後の状態比較を必須化し、`state_review` で記録漏れと変化を区別。Require unchanged state after denial and distinguish missing comparisons from reported changes.
- 所有権チェックに認証後の本人 ID 欠落を表す `missing_actor` を追加。Track missing authenticated actor IDs separately in ownership test suggestions and evidence.
- `audit --summary` で指摘と設計差分の概要を JSON 出力。Add a compact JSON index of findings and design changes via `audit --summary`.
- AI や CI が必須ケースの未実行・重複・未成功を区別できるように、ルート JSON に `case_review` を追加。Add `case_review` to distinguish missing, repeated, and non-passing required cases in route JSON.
- 複数の `--context` で、構造監査と NilTest を一度ずつ実行し、指定ルートの詳細をまとめて出力。Repeat `--context` to collect several routes in one structural audit and one NilTest run.
- `--summary` に認可ルートの選択用一覧を追加。任意に記録した HTTP ステータスと状態比較を `case_evidence` で確認可能。Add route selection metadata and opt-in NilTest evidence with status codes and state comparisons.
- `suggestion_review` で拒否テスト候補と証拠を照合し、認証・認可上の拒否と HTTP 422 を区別。Link suggested cases to recorded evidence and distinguish HTTP 422 from authentication or authorization denial.
- 同じ拒否条件に対する入力検証と認可ガードの証拠を別々のケース名で表示。Keep input validation and guard denial evidence separate for the same suggestion.

- FastAPI の新旧ルーターと依存関係の取得方法に対応し、NilTest の上限を緩和。Support both eager and lazy router inclusion and allow NilTest 1.x from 1.2.1.
- MIT ライセンス、非公開報告窓口、貢献ガイドを追加。Add the MIT license, private reporting and contributor guidance.

## 0.3.0

- 公開理由と応答モデルの任意監査、標準ガード別の拒否テスト候補、認可変更の前後比較、ルート単位の JSON 出力を追加しました。
- Added optional public purpose and response model audits, suggested denial tests, access change details and route-scoped JSON via `audit --context METHOD PATH`.

- 共通基底クラスの `Endpoint.prefix` で URL をまとめられます。登録、監査、設計出力、NilTest は結合後のパスを使います。
- `audit --baseline` と pytest の `--fasty-safety-baseline` で、レビュー済み JSON からの変更を検出できます。差分があると総合判定が失敗し、JSON に `design_changes` が入ります。
- 登録と監査のたびに固定パスの索引を作り、動的ルートの照合に使うパターンと代表値を再利用します。
- 日英の開発レシピ、CI ガイド、VitePress サイトを追加しました。

Use `Endpoint.prefix` for shared paths. CLI and pytest audits can compare a reviewed JSON export and fail on design drift. Route matching now reuses an index within each registration or audit. The bilingual guides include task recipes and a Pages build.

**移行 / Migration** — 既存のクラスで独自の `prefix` 属性を使っている場合は名前を変更してください。設計差分の照合は任意です。Rename any unrelated class attribute named `prefix` before upgrading. Baseline comparison is opt-in.

## 0.2.1

- ロール、操作権限、所有権の標準ガードと、依存関数の差し替えに関する監査を追加しました。
- 設計の Markdown・JSON 出力、日英の監査結果、必須ケース、`require_behavior_tests`、`strict_ignores` を追加しました。

Added standard guards, dependency override checks, Markdown and JSON exports, bilingual reports, required test cases and stricter CI options.

## 0.2.0

初期のリポジトリで FastAPI ルートの検査、設計照合、登録、起動時監査、pytest・NilTest 連携を提供しました。

Initial repository version with inspection, design audits, route registration, startup checks and pytest and NilTest integration.
