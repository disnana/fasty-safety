# 試験アプリでの検証

[目次](index.md) · [English](en/validation.md)

セッション認証を使うローカルの FastAPI 試験サービスに適用し、ルートの宣言からリクエストによる認可テストまでを確認しています。このページは適用例です。検証用のサービス本体と SQLite データベースは公開用サンプルに含みません。

## どこに組み込んだか

| 場所 | fasty-safety の役割 |
| --- | --- |
| ルート設計 | 全8ルートの公開・認証要件を宣言し、管理レポートには管理者ロールと `report:read` を要求する。 |
| アプリ起動時 | 設計からルートを登録し、登録結果と設定を監査する。 |
| pytest と NilTest | 実際の FastAPI アプリと一時 SQLite を使い、許可・拒否とセッション状態を確認する。 |

## 実際に確認する挙動

試験アプリは Swagger UI、ReDoc、OpenAPI を無効にし、ホストを `localhost`、`127.0.0.1`、`testserver` に限定しています。起動時は `Mode.STRICT`、試験時はさらに `require_behavior_tests = True` を使い、公開理由と応答モデルも監査します。JSON の7ルートには応答モデルを設定し、HTML ファイルを返す `GET /` だけを `DES003` から除外しています。

- 未認証の利用者は、自分の情報の取得、ログアウト、資格情報の更新ができない。
- ログアウト後は、同じセッションのアクセスと更新の両方が拒否される。
- 別アカウント名義での更新要求と、別セッション向けに資格情報を使った要求の両方が拒否される。各拒否の前後で、両アカウントのセッション行がメモリ内 DB と永続化先 SQLite の両方で変わらず、本人はその後も更新できる。
- 更新後は旧アクセストークンと旧リフレッシュトークンが拒否され、新しいアクセストークンを使える。
- 同じ資格情報で同時に更新した場合は、1件だけが成功する。
- 管理レポートでは未認証が `401`、閲覧権限だけを持つ一般利用者と権限のない管理者が `403`、`report:read` を持つ管理者が `200`。NilTest は実際の HTTP メソッドとパスも照合する。

### リフレッシュの必須ケース

| NilTest ケース名 | 確認する挙動 |
| --- | --- |
| `POST /refresh [anonymous]` | 有効な資格情報がなければ `401`。 |
| `POST /refresh [forbidden]` | 別アカウントと別セッションの要求をそれぞれ `401` で拒否。各拒否の直後に両セッション行がメモリ内 DB・保存先 SQLite で不変で、本人はその後も更新できることを確認。 |
| `POST /refresh [allowed]` | 本人の更新が成功し、レスポンスの利用者 ID が本人と一致。 |
| `Refresh invalidates previous session credentials` | 更新後に古い資格情報を拒否し、新しいアクセストークンでアクセスできる。 |
| `Refresh rejects a missing owner ID without changing the session` | 所有者 ID の入力不足で 422。 |
| `Ownership guard rejects an unresolved owner without changing the session` | 所有者 ID の取得結果が None で 401。 |
| `Ownership guard rejects an unresolved actor without changing the session` | 本人 ID の取得結果が None で 401。 |
| `Concurrent refresh accepts the previous credential only once` | 同じ旧資格情報の2件を同時に送り、結果が `200` と `401` の1件ずつになる。 |

ローカルの pytest は既定でプロセス内の試験クライアントを使います。稼働中のサーバーや既存 DB への依存がないため、同時更新も通常の回帰テストとして実行できます。起動済みのテスト専用サーバーを対象にする場合は、`E2E_BASE_URL` を明示します。

同じ導入手順を試すには、[実行可能な NilTest サンプル](examples/niltest_authorization.py)と[認可テストガイド](authorization-testing.md)を使ってください。

`require_unchanged_on_denial = True` を有効にし、19 ケースでセッション行やレポート権限の状態維持を 15 件確認しました。`missing_actor` の比較記録だけを省くと、19 ケースが成功しても監査は `missing_comparison` で失敗しました。
