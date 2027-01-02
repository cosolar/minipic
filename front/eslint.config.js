import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'

export default [
  { ignores: ['dist/**', 'node_modules/**', 'public/**'] },
  js.configs.recommended,
  ...pluginVue.configs['flat/essential'],
  {
    files: ['**/*.{js,vue}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
        ...globals.node,
        // Element Plus 由 unplugin-auto-import 自动引入，无需显式 import
        ElMessage: 'readonly',
        ElMessageBox: 'readonly',
        ElNotification: 'readonly',
        ElLoading: 'readonly',
      },
    },
    rules: {
      // 历史代码较多，未使用变量/空块先降级为告警，不阻塞构建
      'no-unused-vars': ['warn', { args: 'none', caughtErrors: 'none', varsIgnorePattern: '^_' }],
      'no-empty': ['warn', { allowEmptyCatch: true }],
      'no-dupe-keys': 'error',
      'no-undef': 'error',
      'vue/multi-word-component-names': 'off',
      'vue/no-v-html': 'warn',
      // 历史代码兼容：这两条新规则涉及面大，保持告警不阻塞
      'preserve-caught-error': 'off',
      'no-useless-assignment': 'warn',
      'no-useless-escape': 'warn',
    },
  },
]
