import { copyFile, mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import { posix } from 'node:path'

const source = 'https://github.com/disnana/fasty-safety/blob/main/'
const descriptions = {
  'architecture.md': [
    'fasty-safety が Python の設計宣言を FastAPI のルート登録、構造監査、認可テストでどう再利用するかを説明します。',
    'Learn how fasty-safety reuses a Python design for FastAPI route registration, structural audits, and authorization tests.',
  ],
  'authorization-testing.md': [
    'NilTest と pytest を使い、FastAPI の認可ルールをリクエストで検証して CI で必須ケースを確認する方法です。',
    'Use NilTest and pytest to verify FastAPI authorization through requests and require cases in CI.',
  ],
  'baseline.md': [
    'fasty-safety の設計 JSON を基準として保存し、FastAPI のルートや認可設計の変更を CI で確認します。',
    'Save a fasty-safety design JSON baseline and review FastAPI route or authorization changes in CI.',
  ],
  'examples.md': [
    'fasty-safety のサンプルアプリを実行して、FastAPI のルート監査と認可テストを試します。',
    'Run the fasty-safety example apps to try FastAPI route audits and authorization tests.',
  ],
  'features.md': [
    'fasty-safety が提供する Python API、CLI コマンド、FastAPI の監査項目を一覧します。',
    'Browse the fasty-safety Python APIs, CLI commands, and FastAPI audit checks.',
  ],
  'guards.md': [
    'FastAPI の依存関係を使って、ロール、権限、リソース所有者を検査する認可ガードの使い方です。',
    'Use FastAPI dependencies to check roles, permissions, and resource ownership with authorization guards.',
  ],
  'overview.md': [
    '既存 FastAPI の検査、認可ガード、CI テストなど、fasty-safety でできることを目的別に紹介します。',
    'Explore fasty-safety by task, including inspecting FastAPI apps, authorization guards, and CI tests.',
  ],
  'recipes.md': [
    'fasty-safety のインストール、API 監査、認可テスト、AI レビュー連携の実行レシピです。',
    'Practical fasty-safety recipes for installation, API audits, authorization tests, and AI-assisted reviews.',
  ],
  'usage.md': [
    'fasty-safety のインストール方法と、FastAPI アプリを検査・登録・監査する基本操作です。',
    'Install fasty-safety and learn the core steps to inspect, register, and audit a FastAPI app.',
  ],
  'validation.md': [
    'セッション認証を使う FastAPI 試験アプリで、ルート宣言から認可リクエストまでを検証した例です。',
    'See fasty-safety exercised against a session-authenticated FastAPI trial app, from route declarations to authorization requests.',
  ],
  'changelog.md': [
    'fasty-safety のリリースごとの機能追加、修正、変更履歴です。',
    'Release notes for fasty-safety, including new features, fixes, and changes.',
  ],
}

function home(en) {
  const text = (ja, english) => en ? english : ja
  const base = en ? '/en/' : '/'
  const frontmatter = {
    layout: 'home',
    hero: {
      name: 'fasty-safety',
      text: text('FastAPI の認可を、設計からテストまで。', 'From FastAPI policies to request tests'),
      tagline: text('共通の認証をクラスにまとめ、ルートごとの権限と実際の応答を確認できます。', 'Share authentication across routes and check access rules against real responses.'),
      actions: [
        { theme: 'brand', text: text('使い始める', 'Get started'), link: base + 'usage' },
        { theme: 'alt', text: text('総合サンプル', 'Walkthrough'), link: base + 'walkthrough' },
      ],
    },
    title: text('FastAPI の認証・認可を監査・テストする Python ライブラリ', 'Audit and test authentication and authorization in FastAPI'),
    description: text(
      'fasty-safety は FastAPI の認証・認可設計を宣言し、ルート監査とリクエストテストで権限の許可・拒否を確認する Python ライブラリです。',
      'fasty-safety is a Python library for declaring FastAPI access policies, auditing routes, and testing authorization decisions with real requests.',
    ),
    features: [
      {
        title: text('共通の認証をまとめる', 'Share access rules'),
        details: text('管理画面の URL とロールを一度書き、個々の操作に権限を追加します。', 'Define a common prefix and role. Add permissions per operation.'),
        link: base + 'recipes',
      },
      {
        title: text('許可と拒否を試す', 'Test access decisions'),
        details: text('4種類の利用者で同じ API を呼び、401・403・200 を照合します。', 'Call one endpoint as four users and check 401, 403 and 200 responses.'),
        link: base + 'walkthrough',
      },
      {
        title: text('設計変更を見つける', 'Review design changes'),
        details: text('レビューした設計と比較し、変わったルートや権限を CI で確認します。', 'Compare a reviewed design with the current declarations in CI.'),
        link: base + 'baseline',
      },
      {
        title: text('AI に認可のレビューを頼む', 'Review authorization with AI'),
        details: text('対象ルートの設計、監査の指摘、拒否テスト候補を JSON で渡せます。', 'Share a route declaration, audit findings, and suggested denial tests as JSON.'),
        link: base + 'recipes#ai-review',
      },
    ],
  }
  return '---\n' + JSON.stringify(frontmatter, null, 2) + '\n---\n'
}

for (const locale of ['', 'en/']) {
  const folder = 'docs/' + locale
  await mkdir('content/' + locale, { recursive: true })
  for (const file of await readdir('../' + folder)) {
    if (!file.endsWith('.md') || file === 'design.md') continue
    const markdown = await readFile('../' + folder + file, 'utf8')
    const page = markdown
      .replace(/\]\(([^)]+\.py)\)/g, (_, path) => '](' + source + posix.join(folder, path) + ')')
      .replace(/^\[(目次|Contents)\].+$/m, '')
    const content = file === 'index.md'
      ? home(Boolean(locale)) + page.slice(page.indexOf('## '))
      : `---\ndescription: ${JSON.stringify(descriptions[file]?.[locale ? 1 : 0] ?? descriptions['changelog.md'][locale ? 1 : 0])}\n---\n${page}`
    await writeFile('content/' + locale + file, content)
  }
  const changelog = await readFile('../CHANGELOG.md', 'utf8')
  await writeFile('content/' + locale + 'changelog.md', changelog)
}

await mkdir('content/public', { recursive: true })
for (const file of ['og-image-ja.png', 'og-image-en.png', 'robots.txt']) {
  await copyFile('public/' + file, 'content/public/' + file)
}
