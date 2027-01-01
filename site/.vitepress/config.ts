import { defineConfig } from 'vitepress'
import { tokenize } from './search'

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
  base: '/fasty-safety/',
  srcDir: 'content',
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
