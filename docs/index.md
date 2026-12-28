# fasty-safety

[English](en/index.md)

**FastAPI のルートが、意図した認証・認可で動いているかを確かめる Python ライブラリです。** 既存のルートを一覧し、設計とのずれを見つけ、実際のリクエストで拒否・許可を確認できます。

- [何ができるか](overview.md) — 導入場面と、確認できること
- [仕組み](architecture.md) — 設計・ルート・監査・認可テストの関係
- [機能一覧](features.md) — 提供する API と監査項目
- [使い方](usage.md) — インストール、CLI、Python API、起動時監査
- [認可テスト](authorization-testing.md) — NilTest と pytest で必須ケースを実行する
- [試験アプリでの検証](validation.md) — ログアウト、別アカウント、トークン更新と同時実行の例
