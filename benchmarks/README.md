# 1,000 ルートの比較 / 1,000-route comparison

## 0.5.0

| Version | Audit (ms) | Baseline + summary (ms) | Summary (bytes) | Design (bytes) |
| --- | ---: | ---: | ---: | ---: |
| 0.5.0.dev0 (efab353) | 46.39 | 174.91 | 65,091 | 972,743 |
| 0.5.0 | 15.94 | 60.48 | 65,091 | 584,740 |

固定パスで正規表現の再生成を省き、監査内で宣言を再利用しました。設計 JSON の項目は維持し、空白を減らしました。動的パス中心のアプリでは結果が変わります。

These paired local medians use the setup below. Static paths skip regex compilation and one audit reuses its declarations. The smaller JSON retains every field. Dynamic paths still require converter validation.

## 開発中の比較 / Earlier measurements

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
