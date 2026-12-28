import locale
import sys
from enum import StrEnum
from typing import Literal


class Language(StrEnum):
    AUTO = "auto"
    EN = "en"
    JA = "ja"


LanguageSetting = Language | Literal["auto", "en", "ja"]


def _system_language() -> Language:
    if sys.platform == "win32":
        try:
            from ctypes import windll

            # LANGID uses the low ten bits for the primary language.
            return Language.JA if windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x11 else Language.EN
        except (AttributeError, OSError):
            pass
    tag = locale.getlocale()[0] or ""
    return Language.JA if tag.split("_", 1)[0].split("-", 1)[0].lower() == "ja" else Language.EN


def resolve_language(setting: LanguageSetting) -> Language:
    language = Language(setting)
    return _system_language() if language is Language.AUTO else language


def translate(language: Language, text: str, **values: str | int) -> str:
    template = _JA.get(text, text) if language is Language.JA else text
    return template.format(**values) if values else template


_JA = {
    "No active findings in the evaluated rules.": "評価したルールで指摘はありません。",
    "Evidence": "根拠",
    "Recommendation": "推奨対応",
    "observed": "確認済み",
    "limited": "確認範囲に制限あり",
    "{label} is enabled.": "{label} が有効です。",
    "Application configuration. External reachability is unverified.": "アプリの設定を確認しました。外部からの到達可否は未確認です。",
    "Set {option}=None if this endpoint is unnecessary.": "このエンドポイントが不要なら {option}=None を設定してください。",
    "Debug mode is enabled.": "デバッグモードが有効です。",
    "FastAPI debug=True.": "FastAPI の debug=True が設定されています。",
    "Set debug=False for production.": "本番環境では debug=False を設定してください。",
    "CORS accepts arbitrary origins.": "CORS が任意のオリジンを許可しています。",
    "Wildcard origin or unrestricted origin regex in CORSMiddleware.": "CORSMiddleware にワイルドカードまたは制限のないオリジン正規表現があります。",
    "Allow only the origins required by the service.": "サービスで必要なオリジンだけを許可してください。",
    "No host allowlist was observed.": "ホストの許可リストを確認できませんでした。",
    "No restrictive TrustedHostMiddleware in app.user_middleware.": "app.user_middleware にホストを制限する TrustedHostMiddleware がありません。",
    "Configure an application allowlist or verify equivalent upstream controls.": "アプリで許可リストを設定するか、上流で同等の制限があることを確認してください。",
    "Request body model differs from the declared model.": "リクエストボディのモデルが宣言と一致していません。",
    "Response model differs from the declared model.": "レスポンスのモデルが宣言と一致していません。",
    "Status code differs from the declaration.": "ステータスコードが宣言と一致していません。",
    "Deprecation setting differs from the declaration.": "非推奨設定が宣言と一致していません。",
    "Unbound path parameters: {parameters}": "受け取り先がないパスパラメーター: {parameters}",
    "Authentication declaration conflicts with constraints.": "認証の宣言が制約と矛盾しています。",
    "The endpoint declares weaker authentication than inherited or required.": "エンドポイントの認証宣言が、継承または要求された条件を満たしていません。",
    "Declare Auth.REQUIRED and review the associated dependencies.": "Auth.REQUIRED を宣言し、関連する依存関数を確認してください。",
    "Authorization declarations have no automatic mapping.": "認可の宣言に判定関数が対応付けられていません。",
    "Bind each declaration to a rejecting dependency with Authorization.": "Authorization で各宣言を、拒否時に例外を送出する依存関数に対応付けてください。",
    "No authentication dependency was declared.": "認証の依存関数が宣言されていません。",
    "Auth.REQUIRED with empty dependencies.": "Auth.REQUIRED が設定されていますが、dependencies が空です。",
    "Declare the dependency that rejects unauthenticated requests.": "未認証リクエストを拒否する依存関数を宣言してください。",
    "Required dependency missing: {name}.": "必須の依存関数が見つかりません: {name}。",
    "No matching callable and dependency options in the registered graph.": "登録済みの依存関係に、同じ関数と設定の組み合わせがありません。",
    "Attach the declared dependency with its required options.": "宣言した依存関数を必要な設定とともに追加してください。",
    "Registered route metadata.": "登録済みルートのメタデータを確認しました。",
    "Align the FastAPI route and the endpoint declaration.": "FastAPI のルートと Endpoint の宣言を揃えてください。",
    "Authentication intent is undefined.": "認証要件が未定義です。",
    "No explicit authentication declaration was supplied.": "明示的な認証の宣言がありません。",
    "Declare Auth.PUBLIC or Auth.REQUIRED in an Endpoint design.": "Endpoint で Auth.PUBLIC または Auth.REQUIRED を宣言してください。",
    "Route is outside the HTTP API audit.": "このルートは HTTP API 監査の対象外です。",
    "Audit the mounted application or route separately.": "マウントしたアプリやルートは個別に監査してください。",
    "Multiple routes match the same method and pattern.": "同じメソッドとパターンに複数のルートが一致します。",
    "An earlier registered HTTP API route has the same pattern.": "先に登録された HTTP API ルートに同じパターンがあります。",
    "Remove the duplicate or use a distinct route.": "重複を取り除くか、別のパターンを使ってください。",
    "Registered route has no design.": "登録済みルートに対応する設計がありません。",
    "No declaration matches the HTTP method and path.": "HTTP メソッドとパスが一致する宣言がありません。",
    "Add a matching Endpoint declaration.": "対応する Endpoint を宣言してください。",
    "Designed route is missing.": "設計で宣言したルートが登録されていません。",
    "No registered FastAPI route matches the HTTP method and path.": "HTTP メソッドとパスが一致する FastAPI ルートがありません。",
    "Register a matching route or update the design.": "対応するルートを登録するか、設計を更新してください。",
    "NilTest: {passed} passed, {failed} failed.": "NilTest: {passed} 件成功、{failed} 件失敗。",
    "Missing design: {method} {path}": "設計がありません: {method} {path}",
    "Expected one registered route: {method} {path}": "登録済みルートが1件必要です: {method} {path}",
    "Unresolved authentication requirement: {method} {path}": "認証要件が確定していません: {method} {path}",
    "Missing declared authentication dependency: {method} {path}": "認証の依存関数が宣言されていません: {method} {path}",
    "Expected one executed NilTest case: {name}": "NilTest でケースをちょうど1回実行してください: {name}",
    "NilTest returned failed cases or no executable scenarios": "NilTest に失敗したケースがあるか、実行済みシナリオがありません。",
}
