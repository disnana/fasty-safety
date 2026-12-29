# 1,000 ルートの比較 / 1,000-route comparison

[測定コード](audit_routes.py) は同じ Pydantic 応答モデルを使う固定パスの GET を 1,000 件登録します。各処理を一度実行してから 7 回の中央値を取りました。Windows、Python 3.11、FastAPI 0.170.1、Pydantic 2.14.4 の同一仮想環境で fasty-safety だけを切り替えました。

| Metric | 0.4.0 | 0.5.0.dev0 |
| --- | ---: | ---: |
| Structural audit (ms) | 42.35 | 39.76 |
| Audit with unchanged baseline and JSON summary (ms) | 185.98 | 152.47 |
| Compact summary (bytes) | 65,091 | 65,091 |
| Design JSON without audit (bytes) | 532,743 | 972,743 |

上の値は 93f70bd 時点のサンプルです。13d5838 で再計測した結果は以下のとおりです。実行順と負荷で差が出るため、速度向上は断定できません。JSON のサイズは同じでした。

| Order | 0.4 audit (ms) | 0.5 audit (ms) | 0.4 baseline (ms) | 0.5 baseline (ms) |
| --- | ---: | ---: | ---: | ---: |
| 0.4 → 0.5 | 46.74 | 57.97 | 180.45 | 210.19 |
| 0.5 → 0.4 | 47.31 | 52.22 | 212.51 | 159.84 |

各版が出力した基準を同じ版で照合しています。CLI 起動、アプリの初回読み込み、リクエスト処理、NilTest は時間に含みません。完全な設計 JSON は登録型とフィールドをルートごとに持つため大きくなります。AI に渡す場合はまず `--summary`、対象を選んだ後に `--context` を使います。

Each version reads its own baseline. The script measures in-process work after warm-up, excluding interpreter startup, first import, request handling and NilTest. The full design repeats registered models and fields per route. Use the summary to select routes before requesting context. These local medians are a comparison sample, not a latency guarantee.

Run from the checkout with 0.4.0 installed in an isolated environment. The second command uses this checkout.

```sh
python benchmarks/audit_routes.py
PYTHONPATH=src python benchmarks/audit_routes.py
```
