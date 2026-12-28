# 認可ガードの使い方

[目次](index.md) · [English](en/guards.md)

認証済みの利用者からアプリが取得する値を使います。下の断片にある `security` などはアプリ側で定義します。まず動かすには [管理レポートの実行例](examples.md) を参照してください。

## ロール・プラン・権限と判定関数

単一ロールの判定には標準の `require_role()` を使えます。既存の `checks` に宣言し、アプリが認証済みの利用者からロールを取得する依存関数を渡します。

```python
from fasty_safety import GET, Auth, Endpoint, require_role
from security import Role, authenticate, current_role


class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role(Role.ADMIN, current_role=current_role)
```

`current_role` はサーバーが管理するロールを返す FastAPI の依存関数です。認証依存が未認証のリクエストを拒否し、ロールガードはロールが一致しなければ `403` を返します。Enum を使う場合は同じ Enum のメンバーを返します。文字列にも対応します。設計の Markdown と JSON には必要なロールと取得元が出力されます。[実行できる例](examples/niltest_authorization.py)

## 操作権限を要求する

`require_permission()` は、認証済みの利用者に特定の操作権限があることを `checks` で確認します。複数のチェックはタプルで並べ、すべての通過を要求できます。

```python
from fasty_safety import GET, require_permission, require_role


class AdminReport(SessionEndpoint, method=GET, path="/admin/report"):
    checks = (
        require_role(Role.ADMIN, current_role=current_role),
        require_permission(Permission.REPORT_READ, current_permissions=current_permissions),
    )
```

`SessionEndpoint` はアプリの認証を宣言した基底クラスです。`current_permissions` は認証済みの利用者をもとに、サーバー側の権限をリスト・タプル・集合などで返す FastAPI 依存関数です。文字列は完全一致、列挙型は同じメンバーが必要です。権限がなければ `403` を返します。Markdown・JSON 出力で要求権限と取得元を確認できます。[実行できるサンプル](examples/niltest_authorization.py)

## 所有権を確認する

`require_owner()` も既存の `checks` に指定します。認証済みの利用者 ID と、対象リソースの所有者 ID を、それぞれ FastAPI の依存関数から受け取ります。

```python
from fasty_safety import PUT, require_owner
from security import AuthenticatedEndpoint, current_user_id, post_owner_id


class UpdatePost(AuthenticatedEndpoint, method=PUT, path="/posts/{post_id}"):
    checks = require_owner(actor_id=current_user_id, owner_id=post_owner_id)
```

`current_user_id` は検証済みの資格情報に基づく値を返します。**`post_owner_id` はサーバー側で投稿を取得し、保存されている所有者 ID を返してください。** リクエストの `author_id` はクライアントが指定する値なので、所有者を示す根拠に使えません。2つの ID は同じ型の整数または空でない文字列を使います。欠けているか一致しなければ `403` です。既存 API の拒否応答を揃える必要がある場合は、`on_denied` に `HTTPException` を返す関数を渡せます。

`require_owner()` が確認するのはリクエスト時点での ID の一致です。確認後に所有者が変わる場合に備え、アプリの更新・削除クエリにも所有者 ID を条件として含めます。試験アプリの `/refresh` では、アプリ側の更新クエリがセッション ID・アカウント ID・旧資格情報を照合します。[試験アプリでの検証](validation.md)

## 独自の判定関数を対応付ける

各宣言を `Authorization` で同じクラスにある判定関数と対応付けます。以下の `require_admin` と `verify_session` はサービス側の依存関数です。

```python
from fasty_safety import GET, Auth, Authorization, Endpoint
from security import require_admin, verify_session


class AdminEndpoint(Endpoint):
    auth = Auth.REQUIRED
    dependencies = verify_session
    roles = "admin"
    authorization = Authorization(roles=require_admin)


class Report(AdminEndpoint, method=GET, path="/admin/report"):
    pass
```

`Authorization` は `roles`、`plans`、`permissions` のそれぞれに依存関数を指定できます。関数では許可値と実行時の利用者情報を照合し、拒否時に例外を送出します。基底クラスの判定は派生クラスにも適用され、追加した判定もすべて通る必要があります。対応付けがなければ `register()` は失敗します。許可値と関数の実際の条件が合うかは、NilTest の許可・拒否ケースで確認してください。所有権などの条件には `checks` が使えます。

[判定の仕組み](architecture.md) · [許可と拒否をテストする](authorization-testing.md)

[共通の認証と URL をまとめる](recipes.md) · [設計差分の確認](baseline.md)
