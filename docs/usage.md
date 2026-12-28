# 利用ガイド

[English](en/usage.md)

FastAPI アプリのルートと依存関係を調べ、Python で宣言した設計と照合するライブラリです。

## インストール

リポジトリのルートで実行します。v0.2 の依存範囲は Python 3.11 以上、FastAPI 0.136.1 以上 0.137 未満です。

```sh
python -m pip install -e ".[test]"
python -m pytest
python -m mypy
```

## 既存アプリを検査する

```sh
fasty-safety inspect main:app
fasty-safety audit main:app
```

pytest のオプションで構造監査を追加する場合は、`python -m pytest --fasty-safety-app main:app` を使います。同梱アプリは `register()` で登録した設計を監査にも使います。

## 監査メッセージの言語

既定は OS の言語に従います。日本語環境では `ja`、英語環境および未対応の言語では `en` を使います。Windows ではユーザーの表示言語を参照します。

```python
from fasty_safety import Config, Language


class SafetyConfig(Config):
    language = Language.EN
```

`protect(app, config=SafetyConfig)` では起動時の監査メッセージが英語になります。`audit(app, language="en")`、CLI の `--lang en`、pytest の `--fasty-safety-lang en` は実行ごとに言語を指定できます。指摘 ID、JSON キー、確実性などの機械処理用の値は言語間で共通です。NilTest 自体のシナリオ出力は、NilTest の `NILTEST_LANGUAGE` で設定します。

`main:app` は同梱のヘルスチェック用アプリです。CLI は対象のモジュールをインポートするため、信頼できるコードを指定してください。終了コードは成功が `0`、監査指摘ありが `1`、引数または読み込みのエラーが `2` です。

`inspect` はルート順序、メソッド、パスパラメーター、依存グラフ、入出力型の名前、アプリの基本設定を JSON で出力します。Python からは `inspect(app).to_dict()` を使えます。Swagger UI、ReDoc、OpenAPI、debug、ワイルドカード CORS、ホスト制限はアプリ内の設定を確認します。実際の外部公開状況の確認には、デプロイ先の設定と実環境でのテストが必要です。

## 設計と照合する

既存アプリから始める場合は、ルートの一覧を Python の設計下書きにできます。

```sh
fasty-safety export main:app --output design.py
fasty-safety audit main:app --design design
```

Python からは `export_design(app, output="design.py")` を使えます。出力先を省略すると、CLI は標準出力に書き出し、Python API はソース文字列を返します。生成済みファイルへの書き出しは失敗します。

下書きにはルート、明示されたステータスコード、非推奨設定が入ります。観測した依存関係と入出力モデルの名前はコメントに残ります。アプリのインポートが不要な Python ファイルとして生成され、各ルートの認証は `Auth.UNDEFINED` から始まります。目的や認可条件はレビューで補います。

### 現在の設計を書き出す

```sh
fasty-safety export main:app --format md --output design.md
fasty-safety export main:app --format json --output design.json
```

Markdown はルート一覧と詳細を表示し、認証の未定義、未対応の認可条件、NilTest の必須ケースをレビュー用のチェックボックスにします。JSON は同じ設計情報を構造化し、`schema_version` を付けます。どちらも `register()` で登録した設計を使い、別の設計を指定する場合は `--design design` を追加します。Python API では `export_design(app, format="md")` のように指定します。

チェックボックスはレビュー時に使う項目です。実行済みの認可テストを確認するには [NilTest による認可テスト](authorization-testing.md) を使ってください。

出力の言語は既定で OS に従います。`--lang ja` または `--lang en` で上書きできます。出力には構造監査結果も入り、`--check` を付けると指摘がある場合は書き出したうえで終了コード `1` を返します。監査なしの書き出しには `--no-audit` を指定します。認可の実リクエストテストは `audit --niltest` から実行します。

`design.py` にアプリをインポートせずに宣言を置けます。

```python
from fasty_safety import GET, Auth, Endpoint


class Health(Endpoint, method=GET, path="/health"):
    auth = Auth.PUBLIC
```

メソッドとパスをクラス宣言の一行にまとめる書き方も使えます。認証と認証用の依存関数を共通基底に置くと、個々のルートに同じ設定を書く必要がありません。以下の `verify_session` はサービス側の関数です。

```python
from fasty_safety import GET, POST, Auth, Endpoint
from security import verify_session


class PrivateEndpoint(Endpoint):
    auth = Auth.REQUIRED
    dependencies = verify_session


class Login(Endpoint, method=POST, path="/login"):
    auth = Auth.PUBLIC


class Profile(PrivateEndpoint, method=GET, path="/profile"):
    pass
```

`GET(...)` などを基底クラスにする短縮形式も使えます。

```python
class Health(GET("/health")):
    auth = Auth.PUBLIC


class Profile(GET("/profile"), PrivateEndpoint):
    pass
```

アプリ全体での既定認証はありません。`Profile` の認証要件と依存関数は `PrivateEndpoint` から継承します。動的な基底クラスを使う短縮形式は mypy などの型検査器で制限があるため、IDE の補完と厳格な型検査を優先するコードではクラス引数形式を推奨します。

```python
import design
from fasty_safety import audit
from main import app

report = audit(app, design=design)
assert report.passed, report.summary()
```

照合は登録済みの HTTP メソッドとパスを基準に、未設計・未実装ルート、依存関数、入出力モデル、ステータス、非推奨設定、未束縛のパスパラメーターを確認します。宣言した依存関数が `dependency_overrides` で差し替えられている場合も指摘します。`request` は FastAPI が認識する単一の Pydantic ボディモデルを指定します。パスパラメーターはハンドラーまたはその依存関数で受け取ります。

先行ルートと同じパターンや、双方に一致する具体的なパスを確認できた場合は、監査で `INS002` が出ます。`register()` は検出した衝突を登録前に拒否します。動的ルート全体の網羅的な交差判定には対応していません。`/users/me` のような固定ルートを先に置き、後から `/users/{name}` を登録する構成は使えます。マウント配下、WebSocket、Starlette 独自ルートの監査は個別に行ってください。

`report.passed` は抑制されていない指摘が 0 件であることを示します。認証・認可の実際の挙動はリクエストテストで確認してください。

## IDE の補完と型検査

作業環境の Python インタープリターにパッケージをインストールし、PyCharm などの IDE で同じインタープリターを選択します。配布パッケージには PEP 561 の `py.typed` を同梱しています。

- `Endpoint` と `Config` を継承すると、宣言できるクラス属性と値の型を参照できます。HTTP メソッドは `GET` などの定数、認証・モード・指摘 ID はそれぞれの Enum が補完候補になります。
- `@Endpoint.bind` は元の関数を返し、引数と戻り値の型を保ちます。`request` で Pydantic モデルを指定するときは、ハンドラー引数にも同じ型を付けます。
- `inspect(app)` と `audit(app)` の結果は型付きオブジェクトとして参照できます。`to_dict()` では `routes` や `findings` などのキーを型検査できます。
- パス文字列とハンドラー引数の対応、認証依存の有無、宣言とアプリの照合は `register()` と `audit()` が確認します。

[型検査対象のサンプル](examples/typed_service.py)には、ハンドラーの署名保持、Pydantic モデル、ポリシー設定、JSON 出力の型の例があります。

## 設計からルートを登録する

```python
from fastapi import FastAPI
from fasty_safety import GET, Auth, Endpoint, register


class Health(Endpoint, method=GET, path="/health"):
    auth = Auth.PUBLIC


@Health.bind
def health():
    return {"status": "ok"}


app = FastAPI()
register(app, Health)
```

`audit(app)` と `protect(app)` は、`register()` でそのアプリに登録した設計を使います。複数回に分けて登録したルートも照合されます。同じアプリに FastAPI のデコレーターでルートを追加した場合、監査は対応する設計がないことを指摘します。既存アプリに別の設計を合わせる場合は、`design=` や CLI の `--design` で明示できます。

`register()` は設計モジュール、単一の `Endpoint` クラス、またはクラスのイテラブルを受け付けます。ルートとなるクラスには `method` と `path` をクラス宣言のキーワード引数かクラス属性で指定します。認証を必須にする場合は `Auth.REQUIRED` と認証用の `dependencies` を指定し、所有権などの判定を `checks` に追加します。依存関数とチェックは拒否時に `HTTPException` などを送出してください。ハンドラーで依存関数の戻り値が必要な場合は、引数に FastAPI の `Depends` を指定します。 [FastAPI の依存関係ガイド](https://fastapi.tiangolo.com/tutorial/dependencies/)

依存関数とチェックは基底クラスから合成されます。継承した `Auth.REQUIRED` の緩和、認証要件の未定義、認証依存の欠落、未バインドのハンドラーは登録エラーになります。

### ロール・プラン・権限と判定関数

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

### 操作権限を要求する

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

### 所有権を確認する

`require_owner()` も既存の `checks` に指定します。認証済みの利用者 ID と、対象リソースの所有者 ID を、それぞれ FastAPI の依存関数から受け取ります。

```python
from fasty_safety import PUT, require_owner
from security import AuthenticatedEndpoint, current_user_id, post_owner_id


class UpdatePost(AuthenticatedEndpoint, method=PUT, path="/posts/{post_id}"):
    checks = require_owner(actor_id=current_user_id, owner_id=post_owner_id)
```

`current_user_id` は検証済みの資格情報に基づく値を返します。**`post_owner_id` はサーバー側で投稿を取得し、保存されている所有者 ID を返してください。** リクエストの `author_id` はクライアントが指定する値なので、所有者を示す根拠に使えません。2つの ID は同じ型の整数または空でない文字列を使います。欠けているか一致しなければ `403` です。既存 API の拒否応答を揃える必要がある場合は、`on_denied` に `HTTPException` を返す関数を渡せます。

`require_owner()` が確認するのはリクエスト時点での ID の一致です。確認後に所有者が変わる場合に備え、アプリの更新・削除クエリにも所有者 ID を条件として含めます。試験アプリの `/refresh` では、アプリ側の更新クエリがセッション ID・アカウント ID・旧資格情報を照合します。[試験アプリでの検証](validation.md)

### 独自の判定関数を対応付ける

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

## 起動時に監査する

```python
from fasty_safety import Config, Ignore, Mode, Security, protect


class SafetyConfig(Config):
    mode = Mode.STRICT
    ignore = [Ignore(Security.DOCS, reason="社内公開")]


protect(app, config=SafetyConfig)
```

`protect()` は既存の lifespan の起動処理が完了した時点で監査します。`WARN` は警告を出して起動を続行し、`STRICT` は指摘があれば起動を失敗させます。`OFF` は自動監査を無効化します。明示的な `audit()` はどのモードでも実行でき、指定された `ignore` を反映します。

`Ignore(Security.AUTH_UNDEFINED, location="GET /legacy")` のように監査で表示される場所を指定すれば、対象の指摘だけを抑制できます。`location` を省略すると、そのルールの全指摘に適用されます。

認可の挙動を CI で確認する方法は [NilTest による認可テスト](authorization-testing.md) を参照してください。静的解析、既知脆弱性データベース、AI 連携は今後の範囲です。
