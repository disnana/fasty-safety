<script setup lang="ts">
import { computed, ref } from 'vue'
import { useData, withBase } from 'vitepress'

const { lang } = useData()
const en = computed(() => lang.value.startsWith('en'))
const authenticated = ref(true)
const admin = ref(true)
const read = ref(false)
const status = computed(() => {
  if (!authenticated.value) return '401 Unauthorized'
  return admin.value && read.value ? '200 OK' : '403 Forbidden'
})
</script>

<template>
  <section class="report">
    <header><strong>GET</strong> /admin/report</header>
    <fieldset>
      <legend>{{ en ? 'Try an access rule' : '認可条件を切り替えてみる' }}</legend>
      <label><input type="checkbox" v-model="authenticated"> {{ en ? 'Authenticated' : '認証済み' }}</label>
      <label><input type="checkbox" v-model="admin" :disabled="!authenticated"> {{ en ? 'Admin role' : '管理者ロール' }}</label>
      <label><input type="checkbox" v-model="read" :disabled="!authenticated"> report:read</label>
    </fieldset>
    <footer>
      <output :class="{ allowed: status === '200 OK' }">{{ status }}</output>
      <a :href="withBase(en ? '/en/examples.html' : '/examples.html')">
        {{ en ? 'Run the sample' : '実行例を見る' }} →
      </a>
    </footer>
  </section>
</template>

<style scoped>
.report {
  width: min(100%, 440px);
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  border-radius: 16px;
  box-shadow: 0 14px 38px rgba(0, 80, 70, .09);
  text-align: left;
  overflow: hidden;
  font-size: 14px;
}
header, footer { padding: 14px 20px; background: var(--vp-c-bg-soft); }
header, output { font-family: var(--vp-font-family-mono); }
strong, a, .allowed { color: var(--vp-c-brand-1); }
fieldset { margin: 18px 20px; border: 0; padding: 0; }
legend { margin-bottom: 8px; font-weight: 600; }
label { display: flex; align-items: center; gap: 12px; min-height: 34px; cursor: pointer; }
input { appearance: auto; width: 17px; height: 17px; accent-color: #007463; }
footer { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; }
output { color: var(--vp-c-warning-1); font-weight: 600; }
</style>
