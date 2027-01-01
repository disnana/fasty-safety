# fasty-safety — 総合設計・開発構想

- 状態：0.6.0。実装済みの操作は[開発レシピ](recipes.md)、設計案は以下のロードマップを参照。
- 対象：FastAPI によるオンラインサービス
- 目的：設計・実装・テスト・監査・AIによる理解を統合する独立した Python OSS
- パッケージ名：`fasty-safety`（import: `fasty_safety`）。
- キャッチコピー案：Build safer FastAPI applications by design.

## 1. 背景と目標

AIによるコード理解・脆弱性検出の精度を高めたい。長期的には脆弱性の見落としをなくすことを研究目標とするが、100%の検出を保証するものではない。まず対象をオンラインサービス、特に FastAPI に絞る。

単なるAI監査ツールではなく、開発者が自然に安全な設計・実装を行える基盤を作る。機械的に判定できるものは Python で処理し、AIは設計意図や複雑な処理の理解を補助する。AIなしでも独立して価値があることを重視する。

既存の認証システム（Argon2、EdDSA JWT、セッション管理、FastAPIの依存性注入、NanaSQLiteなど）を最初の実証対象とする候補。現行コードの詳細は未確認。実測結果と設計の変遷をQiita記事にする。

別途検討した、低コストAIによるファイルの目的・責務の注釈、ハッシュ・差分による再索引、必要なファイルの選択、ASTによるクラス・関数一覧と関係追跡、Jev連携の構想は保留中。今回の必須機能には含めないが、将来的なAI連携と接続できる可能性がある。

## 2. 設計原則

- FastAPIを置き換えず、既存の仕組みを尊重する。
- 既存コードを変更しない導入から、積極的な実装統合まで段階的に利用可能にする。
- YAMLや独自DSLではなく、Pythonのクラス・型・Enum・継承を活用する。Pydanticのような直感的な使用感とJetBrains IDEの補完・型検査を重視する。
- 目的や説明は任意。冗長な英語や日本語化したAPIを強制しない。
- 設計情報の二重記述を減らし、実装・テスト・監査・AIで再利用する。
- ルートを登録した設計を監査と認可テストにも使う。サービス固有の必須テストは、対応するエンドポイントの宣言から確認できるようにする。
- 未定義と明示的な許可を区別する。認証の省略を公開許可と解釈しない。
- デフォルトは警告。既存アプリの挙動を勝手に変更しない。実行時保護を明示的に導入した場合は、不完全な保護を黙認しない。
- 外部通信・AI利用はデフォルトで行わない。

### 読む順番と宣言の役割

API を読むときはメソッドとパスから処理にたどり、認証・認可の判断がどこで行われるかを確認できるようにする。既存アプリへの導入は、FastAPI のデコレーターと関数の型注釈を使ったまま監査から始める。クラスによる設計は、独立した契約を実装と照合する場合や、認可条件を複数のルートで共有する場合に使う。

たとえば `RegisterUser` の `request` とハンドラー引数の型注釈は、照合する契約と実装である。両方を例に載せるときは、型がずれた場合に登録や監査がどう振る舞うかも示す。新しい記法や省略を検討するときは、同じことを書く場所が減るか、判断の出どころを IDE で追えるか、起動時とリクエスト時の負荷が増えないかを確認する。
- NilTestとは別のOSSとし、任意で連携する。

## 3. 三段階の導入

| 機能 | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| 既存コード変更 | 不要 | 原則不要 | 必要 |
| 構造解析・監査 | ○ | ○ | ○ |
| 設計ファイル | 不要 | ○ | ○ |
| 設計と実装の照合 | — | ○ | ○ |
| 実装ミス予防 | — | 一部 | ○ |
| 設計からルート登録 | — | — | ○ |
| pytest・AI連携（将来含む） | ○ | ○ | ○ |

## 4. 全体構成

```mermaid
flowchart TD
 A[既存FastAPI] --> C[共通サービス情報モデル]
 B[Python設計ファイル] --> C
 C --> D[Inspector / Auditor]
 C --> E[Designer / Binder]
 D --> F[CLI / JSON / pytest]
 E --> G[FastAPIルート登録・制約適用]
 C --> H[AI / MCP / NilTest連携]
```

観測された実装、開発者が宣言した設計、推測、実行時の証拠を別々に保持する。観測した実装を自動的に正しい設計と認定しない。

## 5. 初期公開APIの使用例

以下はすべて未実装の提案。実際のFastAPIとの互換性は検証が必要。

### 5.1 既存サービスの監査

```bash
pip install fasty-safety
fasty-safety inspect main:app
fasty-safety audit main:app
fasty-safety export main:app --output design.py
```

```python
from fasty_safety import audit, inspect
from main import app

info = inspect(app)
report = audit(app)
report.show()
```

CLIでアプリをインポートするとトップレベルコードが実行される。信頼できるコードに限定し、静的解析方式とは分離する。静的解析で動的ルートを完全に取得できるとは限らない。

### 5.2 Pythonによる設計定義

```python
from enum import Enum
from fasty_safety import Endpoint, Auth, GET, POST, DELETE

class Role(Enum):
    USER = "user"
    ADMIN = "admin"
    MODERATOR = "moderator"

class Plan(Enum):
    FREE = "free"
    PREMIUM = "premium"
    BUSINESS = "business"

class Login(Endpoint):
    method = POST
    path = "/login"
    purpose = "ユーザーの認証"
    auth = Auth.PUBLIC

class Profile(Endpoint):
    method = GET
    path = "/profile"
    auth = Auth.REQUIRED

class Export(Endpoint):
    method = GET
    path = "/export"
    purpose = "有料利用者向けのデータ出力"
    auth = Auth.REQUIRED
    roles = [Role.USER, Role.ADMIN]
    plans = Plan.PREMIUM

class DeleteUser(Endpoint):
    method = POST
    path = "/admin/delete-user"
    auth = Auth.REQUIRED
    roles = Role.ADMIN
```

単一値はリスト不要。内部で正規化する。原則として同じ属性内の許可値はOR、異なる属性間はANDとする案。ただし権限の全件要求など別の意味を必要とする場合は明示的な条件表現を設ける。ADMINが自動的にすべての制約を免除されるとは仮定しない。

| 属性候補 | 意味 |
|---|---|
| method / path | HTTPメソッド・パス |
| purpose / description | 目的・設計意図 |
| auth | 認証要件（公開・必須・未定義等） |
| roles / plans / permissions | 役割・契約プラン・権限 |
| checks | 独自の認可条件 |
| dependencies | 必須の依存関数 |
| request / response | 入出力モデル |
| status_code / errors | ステータス・想定エラー |
| effects | 副作用 |
| handler | 実装関数 |
| deprecated | 非推奨状態 |

所有権、テナント境界、アカウント状態、MFA等もサービス固有の条件として拡張可能にする。

### 5.3 既存実装との照合

```python
from fasty_safety import audit
from main import app
import design

report = audit(app, design=design)
report.show()
```

未実装ルート、未設計ルート、依存関係不足、入出力の不整合、パスパラメーター不足、認可条件と判定関数の対応不足などを検出する。関数が登録されているだけでは正しく認可される証明にならない。

### 5.4 設計からルート登録

`design.py`:

```python
from fasty_safety import Endpoint, Auth, POST
from security import verify_session
from schemas import LogoutResponse

class Logout(Endpoint):
    method = POST
    path = "/logout"
    purpose = "セッションを無効化する"
    auth = Auth.REQUIRED
    dependencies = verify_session
    response = LogoutResponse
```

`routes.py`:

```python
from design import Logout
from security import Authenticated

@Logout.bind
async def logout_user(auth: Authenticated):
    ...
```

`main.py`:

```python
from fastapi import FastAPI
from fasty_safety import register
import design
import routes

app = FastAPI()
register(app, design)
```

`@app.post('/logout')` を重複記述しない。デコレーターを使わず `Logout.bind(logout_user)` とする方式、または `handler = logout_user` を設計クラスに記述する方式も候補。`app.include_router(design.router)` も以前の案だが、初期案では明示的な `register()` を優先して検討する。

FastAPIのDependsはルートレベルで実行しただけでは戻り値をハンドラー引数に注入しない。上記 `Authenticated` は適切な `Annotated[..., Depends(...)]` 等の定義が別途必要。シグネチャ・async/sync・依存キャッシュ・yield依存・dependency_overridesとの互換性をテストする。

### 5.5 継承と独自条件

```python
class PrivateEndpoint(Endpoint):
    auth = Auth.REQUIRED
    dependencies = verify_session

class AdminEndpoint(PrivateEndpoint):
    roles = Role.ADMIN
    dependencies = verify_admin

class PremiumEndpoint(PrivateEndpoint):
    plans = Plan.PREMIUM
    dependencies = verify_premium

class DeleteUser(AdminEndpoint):
    method = POST
    path = "/admin/delete-user"

class DeletePost(PrivateEndpoint):
    method = DELETE
    path = "/posts/{post_id}"
    checks = [verify_post_owner, verify_account_active]
```

依存関数は継承時に意図せず消えないよう合成する案。認可条件の上書き・緩和・多重継承の意味は未確定。制約の緩和を明示的に扱う。基底クラス自体はルート登録対象にしない仕組みが必要。

`roles` / `plans` の宣言だけでは認可を実行できない。判定関数との対応付けを設計する。Level 3で保護を要求したのに対応がない場合は登録時に失敗させる方針。

### 5.6 警告設定と起動時監査

```python
from fasty_safety import Config, Mode, Security, Ignore

class SafetyConfig(Config):
    mode = Mode.WARN
    ignore = [Security.DOCS, Security.OPENAPI]

# 単一指定も可能とする案
class InternalConfig(Config):
    ignore = Ignore(Security.DOCS, reason="社内ネットワーク限定")
```

```python
from fasty_safety import protect
protect(app, design=design, config=SafetyConfig)
```

| モード | 動作 |
|---|---|
| WARN | デフォルト。警告を出す |
| STRICT | 指定された監査違反で起動・CI等を失敗させる |
| OFF | 自動監査警告を無効化する |

個別・全体の警告抑制を明示的に選択できる。理由の記述は任意。警告の抑制と実行時認証・認可の無効化は分離する。環境別設定、ルート単位の抑制、重大度しきい値も将来検討。

### 5.7 pytest

```python
from fasty_safety import audit
from main import app
import design

def test_service_safety():
    report = audit(app, design=design)
    assert report.passed, report.summary()
```

`passed` の意味（重大度しきい値、警告抑制、未評価項目の扱い）は仕様化が必要。

## 6. Inspectorの解析対象

- ルート、HTTPメソッド、マウント、パラメーター、ルート順序
- Depends / Security の依存グラフ、ルーター・アプリ共通依存関係
- Pydantic入出力モデル、型、制約、レスポンス設定
- ハンドラーの定義位置、シグネチャ、ソース、AST、関数関係
- ミドルウェア、例外ハンドラー、docs、OpenAPI、debug等の設定
- 依存ライブラリとバージョン（既知脆弱性照合は後続候補）
- 将来的に実行時処理経路、時間、例外、テスト結果

FastAPI内部構造への依存は最小限にし、必要な場合は互換性アダプターに隔離する。解析不能な項目を安全と判定しない。

## 7. セキュリティ監査と独自の非推奨ポリシー

FastAPIが許容する設定と、本OSSが安全性の観点で推奨する設定は別とする。Swagger UI、ReDoc、不要なOpenAPI公開は本番で原則非推奨とする案。公開APIやアクセス制限されたドキュメントなど意図的な公開は許容できる。

Swagger UIには過去の脆弱性報告があるという会話上の指摘があったが、今回その履歴や現行サポート状況を再検証していない。ライブラリ全体を一律に脆弱と認定せず、公開ポリシー、サポート終了、特定バージョンの既知脆弱性を区別する。

| 仮ID | ルール |
|---|---|
| SEC001 | Swagger UI有効 |
| SEC002 | ReDoc有効 |
| SEC003 | OpenAPI公開設定 |
| SEC004 | debug有効 |
| SEC005 | 過度に広いCORS |
| SEC006 | 信頼ホスト制限未設定 |
| SEC007 | レスポンスへの機密情報混入の可能性 |
| SEC008 | 認証・認可要件未定義 |
| SEC009 | 必須依存関係不足 |
| SEC010 | 未設計API |
| SEC011 | 非推奨・サポート終了ライブラリ |
| SEC012 | 既知脆弱性のある依存関係 |
| SEC013 | 設計と実装の認可条件不一致 |
| SEC014 | 認可条件と判定関数の対応不足 |

警告例：

```text
[SEC001] SecurityWarning
Swagger UI is enabled. Public exposure in production is discouraged.
Location: /docs
Recommendation: docs_url=None (if documentation is unnecessary)
Evidence: application configuration; external reachability not verified.
```

警告には安定ID、重大度、根拠、場所、推奨対応、確実性を含める。設定上有効であることとインターネットから到達可能であることは別。CORS・ホスト制限・認証・機密情報の判定もリバースプロキシやアプリ独自実装を考慮する。

将来はOSV等の脆弱性データベースとの任意連携を検討。ルールは追加可能な構造とし、ポリシーと既知脆弱性の事実を区別する。

## 8. 設計ファイルの生成

既存サービスから `design.py` の下書きを生成する。ルートを宣言し、観測した依存関係とモデルはコメントに記録する。認証、認可、目的は利用者が決める。生成ファイルはアプリをインポートせず、既存ファイルの上書きは拒否する。

登録済み、または明示的に指定された設計は Markdown と JSON に書き出せる。書き出し対象は設計の宣言で、登録済みルートから認証や認可を推測しない。Markdown は未定義の認証、未対応の認可条件、必須認可ケースをチェックリストにする。必須ケース名は NilTest の監査と共通の定義から取得する。

## 9. NilTest・pytest・AI

本OSSは構造・設計・実装の照合を担当し、NilTestはリクエストによる認証・認可の挙動を検証する。任意の連携機能で、必須ケースの実行と成功を CI で確認できる。[NilTest による認可テスト](authorization-testing.md)を参照。

AIには設計（どう動くべきか）、実装（どう作られているか）、実行時観測（どう動いたか）、テスト（何を確認したか）を構造化して提供する。JSON、Python API、将来のMCPを候補とする。必要に応じて詳細コードを取得できるようにし、機密情報・トークン・個人情報は出力しない設計を検討する。AIの推測は確定的な監査結果と区別する。

0.3 系では `audit --summary` でアプリ全体の判定と調査先を取得し、`audit --context METHOD PATH` で選んだルートの構造監査、設計差分、NilTest の結果をまとめられる。AI 連携の第一段階はこの [ルート単位の JSON](recipes.md#ai-review) をコーディングエージェントが読み、根拠をフィールドで示して次のテストを提案する流れとする。取り込み側は `schema_version` を確認し、アプリ全体と対象ルートの判定範囲、実行済みのケースと候補を区別する。まず既存 CLI でレビューの手順を検証し、継続的な接続が必要になった時点で MCP などの接続方法を評価する。

複数ルートを比較する場合は `--context` を繰り返し、アプリの構造監査と NilTest の実行を共有する。取得するルートの詳細は選択したものに絞る。1ルートの既存 JSON を維持し、複数ルートでは `route_contexts` を使う。

## 10. パッケージ構成案

```text
src/fasty_safety/
    core/           # models, registry
    inspection/     # routes, dependencies, middleware, source
    design/         # endpoint, policy, config
    audit/          # engine, rules
    integration/    # fastapi, pytest, niltest
    exporters/
    runtime/
    cli/
    ai/
```

内部モデルにはPydanticを利用する候補。追加機能はオプション依存とし、監査のみの利用でリクエスト処理に余分な負荷をかけないことを目標とする。

## 11. 初期バージョンとロードマップ

以前の案では解析→設計→実装支援→テスト→AIの順にリリースする構想だった。最新の提案では差別化を早期に検証するため、v0.1でInspector、Auditor、Designer、Binderの最小構成を用意する。これは提案であり確定ではない。

| 段階 | 範囲 |
|---|---|
| v0.1 | ルート・依存関係・基本設定の解析、CLI、基本警告、最小Endpoint定義、照合、bind/registerの試作 |
| v0.2 | 設計生成、認可条件・継承・設定の拡充 |
| v0.3 | 実装統合の堅牢化、FastAPI互換性テスト |
| v0.4 | pytestプラグイン、NilTest連携の拡充、追加のテスト条件導出 |
| v0.6 | 条件別の認可証拠、同時更新のCI判定、AI向けの調査順とソース位置 |
| 今後 | Identity、Resource、MCP の検討 |

初期公開API候補：`audit`, `inspect`, `protect`, `register`, `Endpoint`, `Endpoint.bind`, `Config`, `Security`, `Auth`, `Mode`, `Ignore`, HTTPメソッド定数。

## 12. 実証と評価

通常のFastAPI、監査のみ、設計照合あり、実装統合あり、AI連携ありを比較する。意図的に用意した安全なテスト用の設定・認可ミスを対象に検出率、誤検出率、未評価率を測る。認証・認可の実際の挙動も別途テストする。

起動時間、メモリ、リクエスト遅延、記述量、AIの理解精度・トークン・時間を測定する。実測前に性能や検出精度を断定しない。Qiita記事では目的、設計の変遷、採用しなかった案、測定条件、結果、限界を示す。

## 13. 未解決事項・実装前に検証すべき点

- 認可条件と判定関数の対応付け。宣言だけで保護されていると誤認させない。
- 継承時の制約合成、明示的な緩和、重複、基底クラスの扱い。
- 関数登録のスコープ、複数アプリ・テスト間の状態分離、循環インポート。
- FastAPI依存性注入、APIRouter、prefix、mount、WebSocket、lifespan等との互換性。
- ルートの重複・順序・パラメーター競合の検出範囲。
- `protect()` の実行時期と既存lifespanの保持。
- WARN/STRICT/OFFとreport.passed、CLI終了コードの厳密な意味。
- 静的解析と実行時解析の限界、インポート副作用、機密情報の保護。
- 対応Python/FastAPI/Pydanticバージョン、ライセンス、名称重複。
- NilTestと連携して扱う条件の拡充。

## 14. Claudeへの独立設計レビュー依頼

あなたには独立したソフトウェアアーキテクトとして、上記構想を批判的にレビューしてほしい。既存案への賛同を目的とせず、根本的な変更も許容する。

1. 存在意義と既存ツールとの差別化
2. 三段階の導入方式と全体アーキテクチャ
3. Python/Pydantic風APIの自然さ、型検査、IDE補完
4. 認証・認可・契約プラン・所有権・独自条件の抽象化
5. FastAPI依存性注入・ルート登録との互換性
6. 継承・再利用・登録状態の問題
7. 設計と実装の照合の実現可能性と限界
8. 警告・非推奨・既知脆弱性・抑制の設計
9. pytest・NilTestとの役割分担
10. AIが正確にサービスを理解するために必要な情報
11. 実行時性能、安全性、副作用、機密情報
12. v0.1の適切な実装範囲と開発順序
13. 未考慮の重要事項、過剰な抽象化、保守性の問題

改善案には具体的な利用者側のPythonコードと理由を示してほしい。開発者が常に安全性を意識しなくても自然に安全な実装に導かれる仕組みを重視する。現段階では完成コードより設計の改善を優先する。

## 15. この文書の位置付け

これまでの会話で確認できたfasty-safety関連の構想を統合した設計資料であり、逐語的な会話ログではない。API名、ルールID、ロードマップ、パッケージ構成、補足した互換性要件は提案段階。Claudeのレビュー本文は共有されていないため収録していない。実装・動作確認・外部の名称調査・脆弱性履歴の再調査は未実施。
