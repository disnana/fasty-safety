# 総合サンプルで認可を確認する

[目次](index.md) · [English](en/walkthrough.md)

管理レポートの API を一つ使い、認可の宣言、実リクエストでの検証、CI での失敗判定まで順に試します。**管理者ロールと閲覧権限の両方が必要**、という条件を確認します。

## 準備

Python 3.11 以上の仮想環境で 0.6.0 とテスト用の依存関係を入れます。

```sh
python -m pip install "fasty-safety[niltest]==0.6.0" httpx httpx2
```

0.6.0 のサンプルを `demo.py` という名前で新しい作業ディレクトリに保存し、以降のコマンドはそこで実行します。サンプルはテスト専用の利用者とメモリ上のデータを使います。 [サンプルの全コード](https://github.com/disnana/fasty-safety/blob/v0.6.0/docs/examples/niltest_authorization.py) · [Python ファイルを開く](https://raw.githubusercontent.com/disnana/fasty-safety/v0.6.0/docs/examples/niltest_authorization.py)

PowerShell の場合

```powershell
$env:NILTEST_MODE = "test"
```

Bash の場合

```bash
export NILTEST_MODE=test
```

## ルートの宣言を読む

`AdminEndpoint` に認証と管理者ロールをまとめ、`AdminReport` でレポート閲覧権限を追加します。下は `demo.py` の宣言部分です。

```python
class AdminEndpoint(Endpoint):
    prefix = "/admin"
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role("admin", current_role=current_role)


class AdminReport(AdminEndpoint, method=GET, path="/report"):
    checks = require_permission(
        "report:read", current_permissions=current_permissions,
    )
    authorization_cases = (REPORT_REQUIRES_PERMISSION,)


@AdminReport.bind
def report() -> dict[str, str]:
    return {"report": "example"}
```

`register()` がこの宣言を `GET /admin/report` として登録します。登録時の依存関係を端末で読むか、設計を Markdown で表示します。

```sh
fasty-safety inspect demo:app --text --lang ja
fasty-safety export demo:app --format md --lang ja
```

## 4通りの利用者から実際に呼ぶ

`GuardEvidenceConfig` は標準ガードによる拒否の証拠を必須にします。 `run_guard_evidence` は実リクエストを送り、どのガードが拒否したかを記録します。

```sh
fasty-safety audit demo:app --config demo:GuardEvidenceConfig --niltest demo:run_guard_evidence
```

| 利用者 | 管理者 | 閲覧権限 | 期待する応答 |
| --- | --- | --- | --- |
| 未認証 | — | — | 401 |
| 一般メンバー | なし | あり | 403 |
| 閲覧権限のない管理者 | あり | なし | 403 |
| 閲覧権限のある管理者 | あり | あり | 200 |

構造監査は合格、NilTest は4件成功、**ガード証拠は2件中2件確認済み**になります。2つの403は、それぞれ他方の条件を満たしているケースです。

## CIが見落としを検出するところまで試す

同じ4件を実行しつつ、ガードの証拠を記録しない `run_authorization_cases` に切り替えます。

```sh
fasty-safety audit demo:app --config demo:GuardEvidenceConfig --niltest demo:run_authorization_cases --summary
```

NilTest は4件とも成功しますが、監査の終了コードは **1** です。JSON を次の順に読むと、原因と確認先が分かります。

1. `application.behavior` が `passed` でも、`application.reasons` には `guard_evidence_failed` が出ます。
2. `application.guard_evidence_review.problems` に、ロールと閲覧権限の未検証条件が出ます。
3. `review_queue` のメソッドとパスを使うと、`fasty-safety audit demo:app --context GET /admin/report` で宣言元と登録内容を追えます。同じ構成と NilTest ランナーを付ければ、ルート詳細に観測結果も表示されます。

最初の `run_guard_evidence` に戻すと終了コードは **0** になります。

## 次に読むページ

- レビュー済みの設計を保存し、ルートや権限の変更を照合する。 [設計の基準](baseline.md)
- 所有権・拒否後の状態維持・pytest 連携を確認する。 [認可テスト](authorization-testing.md)
- 個別の監査項目の根拠や適用範囲を調べる。 [機能と指摘ID](features.md) · [判定の仕組み](architecture.md)
