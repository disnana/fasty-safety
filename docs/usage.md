# 利用ガイド

[目次](index.md) · [English](en/usage.md)

FastAPI アプリのルートと依存関係を調べ、Python で宣言した設計と照合するライブラリです。

公開版で管理 API の認可を試す場合は、[総合サンプル](walkthrough.md) から始められます。

## インストール

Python 3.11 以上の仮想環境で、通常は [PyPI の安定版](https://pypi.org/project/fasty-safety/) を使います。0.6.0 の依存条件は `fastapi>=0.121,<1`、`pydantic>=2.9,<3` です。

```sh
python -m pip install fasty-safety
```

NilTest と pytest も連携する場合は次のコマンドを使います。

```sh
python -m pip install "fasty-safety[niltest,pytest]"
```

### GitHub の開発版

開発中の変更を試す場合は Git が使える環境で次を実行します。CI で固定する場合は `main` を確認済みのコミット SHA に置き換えてください。

```sh
python -m pip install "git+https://github.com/disnana/fasty-safety.git@main"
```

### サンプルと開発環境

[実行例](examples.md) のファイルはリポジトリにあります。[貢献ガイド](https://github.com/disnana/fasty-safety/blob/main/CONTRIBUTING.md) も参照してください。セキュリティ上の問題は [非公開窓口](https://github.com/disnana/fasty-safety/security/policy) へお願いします。

```sh
git clone https://github.com/disnana/fasty-safety.git
cd fasty-safety
python -m pip install -e ".[test]"
python -m pytest
python -m mypy
```

## 既存アプリを検査する

端末で入力元と依存関数の階層を読むには `--text` を指定します。言語は OS に従い、`--lang ja` または `--lang en` で切り替えられます。表示は登録された宣言です。依存関数の実行回数や認可の成否は示しません。

```sh
fasty-safety inspect main:app --text --lang ja
fasty-safety audit main:app --lang ja
fasty-safety export main:app --format md --lang ja
```

設計を共有するときは Markdown、[基準との比較](baseline.md)には JSON が便利です。次の `inspect` は既定の JSON を出力します。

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

生成直後は認証方針が未定義なので、最後のコマンドは `SEC008` を報告し終了コード `1` を返します。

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

`class Health(Endpoint, method=GET, path="/health"):` と書くと、宣言を開いたときにメソッドとパスが同じ行で見えます。クラス本体では `auth` や `checks` を先に置くと、認可条件を見つけやすくなります。

既存アプリは FastAPI のデコレーターと型注釈をそのまま使って監査を始められます。独立した契約を置くルートでは、たとえば `request` を宣言すると、ハンドラーの入力型と照合できます。

- `Endpoint` と `Config` を継承すると、宣言できるクラス属性と値の型を参照できます。HTTP メソッドは `GET` などの定数、認証・モード・指摘 ID はそれぞれの Enum が補完候補になります。
- `@Endpoint.bind` は元の関数を返し、引数と戻り値の型を保ちます。`request` で Pydantic モデルを指定するときは、ハンドラー引数にも同じ型を付けます。
- `inspect(app)` と `audit(app)` の結果は型付きオブジェクトとして参照できます。`to_dict()` では `routes` や `findings` などのキーを型検査できます。
- パス文字列とハンドラー引数の対応、認証依存の有無、宣言とアプリの照合は `register()` と `audit()` が確認します。

[型検査対象のサンプル](examples/typed_service.py)には、ハンドラーの署名保持、Pydantic モデル、ポリシー設定、JSON 出力の型の例があります。

### モデルを分け、ルートと処理を並べる

機能ごとのファイルにルート宣言と `.bind` を並べ、Pydantic モデルだけを名前でインポートすると、メソッド・パス・認可・処理を順に読めます。モデルを読みたいときは型注釈から定義に移動できます。

```python
class Greeting(Endpoint, method=POST, path="/greetings"):
    auth = Auth.PUBLIC
    purpose = "利用者の名前を使って挨拶を作る"
    status_code = HTTPStatus.CREATED


@Greeting.bind
def greet(body: GreetingRequest) -> GreetingResponse:
    return GreetingResponse(message=f"Hello, {body.name}.")
```

この例では FastAPI が型注釈から入出力モデルを決めます。型を独立した設計と照合したい場合は `request` と `response` を宣言します。保護するルートでは、[管理レポートの例](examples/niltest_authorization.py)のように `checks` の条件を処理の上に書き、[NilTest](authorization-testing.md) で許可と拒否を確認します。複数ファイルのルートはクラスのタプルを一度 `register()` に渡せます。

試験アプリの管理レポートでは、認証済みで、管理者ロールと閲覧権限を両方持つことを一か所に書いています。

```python
class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = (
        require_role(Role.ADMIN, current_role=current_role),
        require_permission(Permission.REPORT_READ, current_permissions=current_permissions),
    )

    @staticmethod
    def handler() -> StatusResponse:
        return StatusResponse(status="ok")
```

0.5 では短い処理は静的な `handler` に直接書き、長い処理は `@AdminReport.bind` で外に分けられます。どちらも通常の関数の型を保ちます。IDE の定義ジャンプや mypy・Pyright の検査を重視する場合は、基底クラスと `method=GET, path=...` を明記します。動的な `GET("/...")` も引き続き利用できます。

ロールと権限は認証済みの利用者についてサーバー側で取得します。NilTest では未認証、ロール不一致、権限不足、許可をそれぞれ確認できます。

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

ロール、操作権限、所有権の書き方は [認可ガード](guards.md)、組み合わせた動作は [実行例](examples.md) を参照してください。

## 起動時に監査する

```python
from fasty_safety import Config, Ignore, Mode, Security, protect


class SafetyConfig(Config):
    mode = Mode.STRICT
    strict_ignores = True
    ignore = Ignore(Security.DOCS, reason="社内公開", location="/docs")


protect(app, config=SafetyConfig)
```

除外は既定でルール全体に設定できます。`strict_ignores = True` を選ぶと全項目に空白以外の理由と対象箇所が必要です。監査結果の `location` をそのまま使います。例外設定が不正なら `ValueError` が発生します。[設定の適用範囲](architecture.md)

`protect()` は既存の lifespan の起動処理が完了した時点で監査します。`WARN` は警告を出して起動を続行し、`STRICT` は指摘があれば起動を失敗させます。`OFF` は自動監査を無効化します。明示的な `audit()` はどのモードでも実行でき、指定された `ignore` を反映します。

`Ignore(Security.AUTH_UNDEFINED, location="GET /legacy")` のように監査で表示される場所を指定すれば、同じルールと場所の全指摘を抑制できます。既定設定で `location` を省略すると、そのルールの全指摘に適用されます。

認可の挙動を CI で確認するには [NilTest による認可テスト](authorization-testing.md)、監査結果をコーディングエージェントに渡すには [ルート単位の JSON 出力](recipes.md#ai-review) を参照してください。静的解析と既知脆弱性データベースの照合は今後の範囲です。
