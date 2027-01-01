import { defineConfig } from 'vitepress'
import { tokenize } from './search'

const origin = 'https://disnana.github.io'
const base = '/fasty-safety/'
const projectUrl = `${origin}${base}`
const repositoryUrl = 'https://github.com/disnana/fasty-safety'

function navigation(en: boolean) {
  const label = (ja: string, english: string) => en ? english : ja
  const page = (slug: string, ja: string, english: string) => ({
    text: label(ja, english), link: (en ? '/en/' : '/') + slug,
  })
  const docs = page('overview', 'ドキュメント', 'Documentation')
  const start = page('recipes', 'やりたいことから探す', 'Find a task')
  const features = page('features', '機能と指摘 ID', 'Features and rule IDs')
  const examples = page('examples', '実行サンプル', 'Runnable examples')
  return {
    nav: [docs, page('examples', '実行サンプル', 'Examples'), page('features', '機能と指摘 ID', 'Features')],
    sidebar: [
      { text: label('はじめに', 'Start here'), items: [
        page('', 'ホーム', 'Home'), docs, start,
        page('usage', 'インストールと基本操作', 'Installation and usage'),
        page('walkthrough', '総合サンプル', 'End-to-end walkthrough'), examples,
      ] },
      { text: label('実装とテスト', 'Develop and test'), items: [
        page('guards', 'ロール・権限・所有権', 'Roles, permissions and ownership'),
        page('authorization-testing', 'NilTest と pytest', 'NilTest and pytest'),
        page('baseline', '設計変更を CI で確認', 'Review design changes in CI'),
        page('validation', 'セッションの検証例', 'Session tests'),
      ] },
      { text: label('リファレンス', 'Reference'), items: [
        features, page('architecture', '判定の仕組み', 'How it works'),
        page('changelog', '変更履歴', 'Changelog'),
      ] },
    ],
    outline: { label: label('このページ', 'On this page'), level: [2, 3] as [number, number] },
    docFooter: { prev: label('前へ', 'Previous'), next: label('次へ', 'Next') },
    sidebarMenuLabel: label('メニュー', 'Menu'),
    returnToTopLabel: label('先頭へ', 'Back to top'),
  }
}

export default defineConfig({
  title: 'fasty-safety',
  titleTemplate: ':title | fasty-safety',
  base,
  srcDir: 'content',
  cleanUrls: true,
  sitemap: { hostname: projectUrl },
  transformHead({ pageData }) {
    const relativePath = pageData.relativePath.replace(/\\/g, '/')
    const route = relativePath.replace(/(^|\/)index\.md$/, '$1').replace(/\.md$/, '')
    const canonical = `${projectUrl}${route}`
    const english = relativePath.startsWith('en/')
    const locale = english ? 'en_US' : 'ja_JP'
    const title = typeof pageData.frontmatter.title === 'string'
      ? pageData.frontmatter.title
      : pageData.title
    const description = typeof pageData.frontmatter.description === 'string'
      ? pageData.frontmatter.description
      : 'fasty-safety audits FastAPI routes and tests authorization policies in Python.'
    const image = `${projectUrl}og-image-${english ? 'en' : 'ja'}.png`
    const homepage = relativePath === 'index.md' || relativePath === 'en/index.md'
    const translatedRoute = relativePath === 'index.md'
      ? 'en/'
      : relativePath === 'en/index.md'
        ? ''
        : english
          ? relativePath.slice(3).replace(/(^|\/)index\.md$/, '$1').replace(/\.md$/, '')
          : `en/${route}`
    const translatedUrl = `${projectUrl}${translatedRoute}`
    const software = {
      '@context': 'https://schema.org',
      '@type': 'SoftwareSourceCode',
      name: 'fasty-safety',
      description: english
        ? 'A Python library for declaring FastAPI access policies, auditing routes, and testing authorization decisions.'
        : 'FastAPI のアクセス設計を宣言し、ルート監査とリクエストテストで認可を確認する Python ライブラリです。',
      url: projectUrl,
      codeRepository: repositoryUrl,
      programmingLanguage: 'Python',
      runtimePlatform: 'Python 3.11 or later',
      license: 'https://opensource.org/license/mit',
      isAccessibleForFree: true,
    }

    return [
      ['link', { rel: 'canonical', href: canonical }],
      ['link', { rel: 'alternate', hreflang: english ? 'en' : 'ja', href: canonical }],
      ...(relativePath !== 'changelog.md'
        ? [
            ['link', { rel: 'alternate', hreflang: english ? 'ja' : 'en', href: translatedUrl }],
            ['link', { rel: 'alternate', hreflang: 'x-default', href: homepage ? projectUrl : translatedUrl }],
          ]
        : []),
      ['meta', { property: 'og:site_name', content: 'fasty-safety' }],
      ['meta', { property: 'og:type', content: homepage ? 'website' : 'article' }],
      ['meta', { property: 'og:url', content: canonical }],
      ['meta', { property: 'og:locale', content: locale }],
      ['meta', { property: 'og:title', content: title }],
      ['meta', { property: 'og:description', content: description }],
      ['meta', { property: 'og:image', content: image }],
      ['meta', { property: 'og:image:width', content: '1200' }],
      ['meta', { property: 'og:image:height', content: '630' }],
      ['meta', { property: 'og:image:alt', content: english
        ? 'fasty-safety, a Python library for FastAPI authorization audits and tests'
        : 'fasty-safety。FastAPI のルート監査と認可テストを行う Python ライブラリ' }],
      ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
      ['meta', { name: 'twitter:title', content: title }],
      ['meta', { name: 'twitter:description', content: description }],
      ['meta', { name: 'twitter:image', content: image }],
      ['meta', { name: 'twitter:image:alt', content: english
        ? 'fasty-safety, a Python library for FastAPI authorization audits and tests'
        : 'fasty-safety。FastAPI のルート監査と認可テストを行う Python ライブラリ' }],
      ...(homepage
        ? [['script', { type: 'application/ld+json' }, JSON.stringify(software)]]
        : []),
    ]
  },
  locales: {
    root: { label: '日本語', lang: 'ja-JP', themeConfig: navigation(false) },
    en: { label: 'English', lang: 'en-US', themeConfig: navigation(true) },
  },
  themeConfig: {
    socialLinks: [{ icon: 'github', link: 'https://github.com/disnana/fasty-safety' }],
    search: {
      provider: 'local',
      options: {
        miniSearch: { options: { tokenize }, searchOptions: { tokenize } },
        translations: { button: { buttonText: '検索', buttonAriaLabel: '検索' } },
        locales: { en: { translations: { button: { buttonText: 'Search', buttonAriaLabel: 'Search' } } } },
      },
    },
  },
})
