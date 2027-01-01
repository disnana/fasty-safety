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
    template = (_JA if language is Language.JA else _EN).get(text, text)
    return template.format(**values) if values else template


_EN = {
    "unbound_concurrent_case": "No endpoint declares this NilTest case.",
    "ambiguous_concurrent_case": "More than one endpoint declares this NilTest case.",
    "concurrent_case_not_passed": "Expected one passing NilTest result for this case.",
    "missing_concurrent_batch": "No concurrent request batch was recorded.",
    "invalid_concurrent_batch": "Expected two separately numbered requests in the same batch.",
    "unexpected_concurrent_statuses": "Expected one successful response and one 401 in the same batch.",
    "concurrent_route_mismatch": "The observed events belong to another route.",
    "concurrent_authentication_rejected": "A request was rejected during authentication.",
    "missing_concurrent_authentication": "Authentication success was not observed for this request.",
    "missing_update_start": "The conditional update start was not observed.",
    "missing_update_applied": "The conditional update success was not observed.",
    "missing_update_conflict": "The conditional update conflict was not observed.",
    "unexpected_concurrent_events": "The request has unexpected authorization events or a guard denial.",
    "invalid_concurrent_event_order": "Both requests must authenticate before either conditional update starts.",
    "missing_matching_guard_denial": "No observed guard denial matches this condition.",
    "niltest_not_run": "NilTest was not run.",
    "missing_design": "Guard evidence requires an endpoint design.",
}


_JA = {
    "unbound_concurrent_case": "この NilTest ケースを宣言したルートがありません。",
    "ambiguous_concurrent_case": "この NilTest ケースを複数のルートが宣言しています。",
    "concurrent_case_not_passed": "この NilTest ケースの一意な成功結果がありません。",
    "missing_concurrent_batch": "同時リクエストのバッチが記録されていません。",
    "invalid_concurrent_batch": "同じバッチ内に個別番号付きのリクエストが2件必要です。",
    "unexpected_concurrent_statuses": "同じバッチ内に成功応答と401が1件ずつ必要です。",
    "concurrent_route_mismatch": "観測したイベントが対象ルートと一致しません。",
    "concurrent_authentication_rejected": "認証段階で拒否されたリクエストがあります。",
    "missing_concurrent_authentication": "このリクエストの認証成功を確認できません。",
    "missing_update_start": "条件付き更新の開始を確認できません。",
    "missing_update_applied": "条件付き更新の成功を確認できません。",
    "missing_update_conflict": "条件付き更新の競合を確認できません。",
    "unexpected_concurrent_events": "予期しない認可イベントまたはガードの拒否があります。",
    "invalid_concurrent_event_order": "どちらの条件付き更新よりも先に、2件とも認証を通過する必要があります。",
    "Concurrent update evidence: {verified}/{required} verified": "同時更新の証拠: {verified}/{required} 件確認済み",
    "Guard evidence: {verified}/{required} verified": "ガード証拠: {verified}/{required} 件確認済み",
    "missing_matching_guard_denial": "条件に一致するガードの拒否証拠がありません。",
    "niltest_not_run": "NilTest が実行されていません。",
    "missing_design": "ガード証拠の確認に必要なルート設計がありません。",
    "Registered routes": "登録ルート",
    "Middleware": "ミドルウェア",
    "Inputs": "入力元",
    "Models": "モデル",
    "Missing response model.": "レスポンスモデルがありません。",
    "FastAPI has no response model for this route.": "FastAPI に応答モデルが登録されていません。",
    "Declare a response model or document a scoped exception for a raw response.": "応答モデルを指定するか、直接返す応答には場所を限定した除外理由を記載してください。",
    "Missing purpose for public access.": "公開理由がありません。",
    "The public endpoint has no stated purpose.": "公開ルートの目的が空です。",
    "Explain why this route is public in Endpoint.purpose.": "Endpoint.purpose に公開理由を記載してください。",
    "FastAPI design": "FastAPI 設計書",
    "Source": "設計の取得元",
    "registered": "登録済みの設計",
    "explicit": "指定された設計",
    "This document describes declarations. Check off review items after verifying them.": "設計の宣言をまとめた文書です。確認できた項目にチェックを入れてください。",
    "Method": "HTTP メソッド",
    "Path": "パス",
    "Authentication": "認証",
    "Purpose": "目的",
    "undefined": "未定義",
    "public": "公開",
    "required": "必須",
    "Endpoint": "エンドポイント",
    "Authentication declared by": "認証の宣言元",
    "Description": "説明",
    "Request": "リクエスト",
    "Response": "レスポンス",
    "Status code": "ステータスコード",
    "Deprecated": "非推奨",
    "Dependencies": "依存関数",
    "Authorization checks": "認可チェック",
    "Unmapped": "未対応",
    "{kind} from {owner}: {values} ({guard})": "{owner} が宣言した{kind}: {values}（{guard}）",
    "roles": "ロール",
    "plans": "プラン",
    "permissions": "権限",
    "Decide whether authentication is required.": "認証を必須にするか決める。",
    "Declare the authentication dependency.": "認証の依存関数を宣言する。",
    "Resolve the conflict with the inherited authentication requirement.": "継承した認証要件との矛盾を解消する。",
    "Bind the {condition} declaration to a rejecting dependency.": "{condition} の宣言を拒否時の依存関数と対応付ける。",
    "Verify {case}": "{case} を検証する。",
    "Review checklist": "レビューのチェックリスト",
    "Suggested denial tests": "拒否テストの候補",
    "Satisfy all other checks and verify denial for each condition.": "ほかの条件をすべて満たし、次の条件を一つずつ変えて拒否を確認します。",
    "Use a different role from {value}.": "{value} 以外のロールにする。",
    "Omit the grant {value}.": "権限 {value} を外す。",
    "Use another owner from {value}.": "{value} から別の所有者 ID を返す。",
    "Return no authenticated actor ID from {value}.": "{value} から認証済みの本人 ID を取得できない状態にする。",
    "Return no owner from {value}.": "{value} から所有者 ID を取得できない状態にする。",
    "(same recorded fields)": "（記録したフィールドは同じ）",
    "Application audit": "アプリの構造監査",
    "Structural audit: {status}": "構造監査: {status}",
    "Behavior tests: {status}": "挙動テスト: {status}",
    "Denial state checks: {status}": "拒否後の状態維持: {status}",
    "missing_comparison": "状態比較の記録なし",
    "state_changed": "状態が変化",
    "unverified_denial": "拒否の確認不足",
    "ambiguous_denial": "拒否条件を特定できません",
    "Behavior tests are required. Provide a NilTest runner.": "挙動テストは必須です。NilTest ランナーを指定してください。",
    "Passed": "合格",
    "Failed": "不合格",
    "Not run": "未実行",
    "Design changes: {count}": "設計変更: {count} 件",
    "Review access changes: {fields}": "認証・認可への影響を確認: {fields}",
    "added": "追加",
    "removed": "削除",
    "changed": "変更",
    "Strict ignores require an Ignore with a reason and location.": "strict_ignores では Ignore に理由と対象箇所を指定してください。",
    "Generated draft from registered FastAPI routes.": "FastAPI に登録済みのルートから生成した下書きです。",
    "Review authentication, authorization and purpose before using this design.": "利用する前に認証、認可、目的を確認してください。",
    "Observed references are comments to keep the design independent of the app.": "観測した参照先をコメントに記録しています。",
    "Skipped {kind} at {path}.": "{path} の {kind} は出力対象外です。",
    "Unsupported method {method} at {path}.": "{path} の {method} は未対応のメソッドです。",
    "Duplicate route {method} at {path}; review route order.": "{method} {path} が重複しています。登録順を確認してください。",
    "Observed handler": "観測したハンドラー",
    "Observed request models": "観測したリクエストモデル",
    "Observed response model": "観測したレスポンスモデル",
    "Observed dependency graph": "観測した依存関係",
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
    "An earlier route also handles requests for this route.": "このルートへのリクエストに先行ルートも一致します。",
    "Earlier registered route: {path}.": "先に登録されたルート: {path}。",
    "Review route order or use distinct paths.": "登録順を見直すか、重複しないパスを設定してください。",
    "A declared dependency is overridden: {name}.": "宣言した依存関数が差し替えられています: {name}。",
    "FastAPI dependency_overrides replaces the declared callable.": "FastAPI の dependency_overrides が宣言された関数を置き換えています。",
    "Remove the override when validating the declared policy.": "宣言されたポリシーを検証する際は差し替えを解除してください。",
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
    "NilTest requires an explicit design or a design recorded by register()": "NilTest には設計の指定が必要です。register() で登録した設計も使えます。",
}
