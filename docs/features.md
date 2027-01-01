# 機能一覧

[目次](index.md) · [English](en/features.md)

| 機能 | 主な API・コマンド | 確認できる情報 |
| --- | --- | --- |
| 構成の検査 | `inspect()` / `inspect` | HTTP メソッド、パス、登録順、依存関係、入出力モデル、公開設定 |
| 設計の照合 | `audit()` / `audit` | 指摘 ID、発生箇所、根拠、推奨対応 |
| 認可レビューの案内 | `audit --summary` / `--context` | 調査順、宣言元、相対ソース位置、未検証の条件 |
| CIでの証拠照合 | `require_guard_evidence` / `require_concurrent_update_evidence` | 標準ガードによる拒否と、同時更新の成功・競合の証拠 |
| ルート登録 | `Endpoint.bind()` / `register()` | 宣言したメソッド、パス、依存関数を登録。認証依存の欠落や検出したルート衝突を拒否 |
| 起動時監査 | `protect()` | 警告、指摘がある場合の起動失敗、または自動監査の無効化 |
| リクエスト時の認可 | `require_role()` / `require_permission()` / `require_owner()` | ロール、操作権限、所有者の一致を `checks` で要求 |
| 設計の書き出し | `export_design()` / `export` | Python の下書き、Markdown のレビュー表、機械処理向けの JSON |
| 認可テストの確認 | NilTest 連携、pytest プラグイン | 設計上の必須ケースが実行済みで合格したか。CI では挙動テストの実行も必須にできる |

監査メッセージと設計書き出しは日本語・英語に対応します。指摘 ID と JSON のキーは共通です。

[ガードの使い方](guards.md) · [実行例](examples.md) · [監査設定と判定の仕組み](architecture.md)

## 監査項目

| 指摘 ID | 確認すること |
| --- | --- |
| SEC001、SEC002、SEC003 | Swagger UI、ReDoc、OpenAPI の有効設定 |
| SEC004、SEC005、SEC006 | debug、広い CORS 設定、アプリ内のホスト許可リスト |
| SEC008、SEC009、SEC010 | 認証意図の未定義、宣言された依存関数の不足、設計と対応しないルート |
| SEC013、SEC014 | 認証要件の矛盾、依存関数の差し替え、認可条件と判定関数の対応不足 |
| SEC015 | 公開ルートの目的が空。 `require_public_purpose` で有効化 |
| DES003 | FastAPI に応答モデルがない。 `require_response_model` で有効化 |
| DES001、DES002 | 未実装ルート、入出力・ステータス・非推奨設定・パスパラメーターの不整合 |
| INS001、INS002 | マウントや WebSocket などの監査対象外ルート、先行ルートが同じリクエストを処理しうる重複 |

[仕組み](architecture.md) · [使い方](usage.md) · [認可テスト](authorization-testing.md)

[共通の認証と URL をまとめる](recipes.md) · [設計差分の確認](baseline.md)
