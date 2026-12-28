import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import { h } from 'vue'
import ReportExample from './ReportExample.vue'
import { tokenize } from '../search'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout: () => h(DefaultTheme.Layout, null, {
    'home-hero-image': () => h(ReportExample),
  }),
  enhanceApp({ siteData }) {
    // Functions used by the build-time index also need to run in the browser.
    const search = siteData.value.themeConfig.search
    if (search?.provider === 'local') {
      search.options.miniSearch = { options: { tokenize }, searchOptions: { tokenize } }
    }
  },
} satisfies Theme
