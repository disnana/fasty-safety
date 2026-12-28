# 設計変更を CI で確認する

[目次](index.md) · [English](en/baseline.md)

## 基準を一度だけ保存する

```sh
fasty-safety export main:app --format json --check --output reviewed.json
```

終了コードが 0 で設計をレビューしたら、このファイルをバージョン管理に含めます。比較のたびに作り直すと変更を検出できません。更新するときは別名で書き出し、差分を確認してから置き換えます。

## CLI または pytest で比較する

```sh
fasty-safety audit main:app --baseline reviewed.json --json
python -m pytest --fasty-safety-app main:app --fasty-safety-baseline reviewed.json
```

変更がなければ `design_changes` は空配列です。追加・削除・変更があると構造監査が合格でも総合判定は失敗します。CLI は差分ありで 1、読み込みエラーや非対応のスキーマで 2 を返します。

## AI やレビュー支援ツールで読む

管理レポートのガードを変更した場合の JSON 抜粋です。

```json
{
  "passed": false,
  "structure_passed": true,
  "behavior": "not_run",
  "design_changes": [
    {"method": "GET", "path": "/admin/report", "kind": "changed", "fields": ["checks"]}
  ]
}
```

まず `method` と `path` で対象を特定し、前後の JSON の `fields` に挙がった項目を比較します。変更の種類は `added`、`removed`、`changed` です。ルートの並び順や監査メッセージは比較対象外です。各宣言の説明文、関数名、依存の順番も差分になります。関数内部の変更は [NilTest](authorization-testing.md) で確認します。
