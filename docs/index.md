# fasty-safety

[English](en/index.md)

**FastAPI のルートが、意図した認証・認可で動いているかを確かめる Python ライブラリです。** 既存のルートを一覧し、設計とのずれを見つけ、実際のリクエストで拒否・許可を確認できます。

[総合サンプル](walkthrough.md) · [開発レシピ](recipes.md) · [すぐに実行する](examples.md) · [設計差分を CI で確認する](baseline.md)

[できること一覧](overview.md)

## 目的から選ぶ

| 目的 | 手順・コード | 判断に使う情報 |
| --- | --- | --- |
| 既存 API を調べる | [検査・照合・書き出し](usage.md) | [指摘 ID と機能](features.md) |
| 型補完を使って実装する | [実行できる例](examples.md) | [登録と継承の仕組み](architecture.md) |
| 操作を制限する | [認可ガード](guards.md) | [管理レポートの判定例](examples.md) |
| CI で許可と拒否を確認する | [NilTest と pytest](authorization-testing.md) | [セッションの検証結果](validation.md) |
| AI に認可のレビューを頼む | [ルート単位で JSON を書き出す](recipes.md#ai-review) | [設計差分とテスト結果](baseline.md) |

## ドキュメント一覧

- [何ができるか](overview.md) — 導入場面と、確認できること
- [仕組み](architecture.md) — 設計・ルート・監査・認可テストの関係
- [機能一覧](features.md) — 提供する API と監査項目
- [使い方](usage.md) — インストール、CLI、Python API、起動時監査
- [認可テスト](authorization-testing.md) — NilTest と pytest で必須ケースを実行する
- [試験アプリでの検証](validation.md) — ログアウト、別アカウント、トークン更新と同時実行の例

## よくある質問

### fasty-safety は何をするライブラリですか？

Python で FastAPI のアクセス設計を宣言し、実際に登録されたルートと照合します。ロール、権限、所有者を確認する認可ガードと、許可・拒否のリクエストをテストする仕組みも提供します。

### fasty-safety は認証プロバイダーを提供しますか？

いいえ。認証方式や利用者情報の取得はアプリで用意します。fasty-safety は、そのアプリが宣言したルートとアクセス条件の監査、認可チェック、テストを支援します。

### CI で認可ルールを検証できますか？

できます。NilTest と pytest の連携で必須の許可・拒否ケースを実行し、設計 JSON の比較でルートや権限の変更を CI から確認できます。 [認可テスト](authorization-testing.md) · [設計差分](baseline.md)

### どのように始めますか？

Python 3.11 以降で `python -m pip install fasty-safety` を実行し、アプリのディレクトリから `fasty-safety inspect main:app` を実行します。 [利用ガイド](usage.md)
