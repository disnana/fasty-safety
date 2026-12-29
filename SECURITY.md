# Security policy / セキュリティ方針

## 非公開で報告する

認証・認可、監査結果、配布物に関係するセキュリティ上の問題は [GitHub の非公開報告フォーム](https://github.com/disnana/fasty-safety/security/advisories/new) から、日本語または英語でお知らせください。修正が公開されるまで詳細は非公開で扱ってください。

- fasty-safety、Python、FastAPI、Starlette のバージョンと実行環境
- 期待した動作、確認した動作、影響する機能
- 可能なら架空のデータを使った最小構成とテスト結果

トークン、鍵、実データ、個人情報は取り除いてください。メンテナーは非公開で内容を確認し、修正と公開時期を報告者と調整します。修正は原則として最新の安定版を対象とします。

## Report privately

Use [GitHub private vulnerability reporting](https://github.com/disnana/fasty-safety/security/advisories/new) for security issues involving authentication, authorization, audits or distributions. Reports in English and Japanese are welcome. Keep details private until coordinated disclosure.

Include package and runtime versions, expected and observed behavior, the affected feature and, if possible, a minimal example with synthetic data. Remove credentials, keys and personal information. Maintainers will review reports privately and coordinate fixes and disclosure with the reporter. Fixes normally target the latest stable release.

Structural checks cover the declared configuration. Request tests cover the expectations in the executed cases. See the [audit scope](docs/en/architecture.md) and [監査の範囲](docs/architecture.md).
