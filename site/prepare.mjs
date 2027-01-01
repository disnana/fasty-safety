import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import { posix } from 'node:path'

const source = 'https://github.com/disnana/fasty-safety/blob/main/'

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
      : page
    await writeFile('content/' + locale + file, content)
  }
  const changelog = await readFile('../CHANGELOG.md', 'utf8')
  await writeFile('content/' + locale + 'changelog.md', changelog)
}
