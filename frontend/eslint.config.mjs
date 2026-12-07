import js from '@eslint/js';
import boundaries from 'eslint-plugin-boundaries';
import importPlugin from 'eslint-plugin-import';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

const TYPE_LITERAL_SELECTOR = {
  selector: 'TSTypeLiteral',
  message: 'Declare an interface instead of an inline object type',
};

const COLOR_SELECTORS = [
  {
    selector: 'Literal[value=/^#[0-9a-fA-F]{3,8}$/]',
    message: 'Use theme tokens instead of raw hex colors',
  },
  {
    selector:
      'Literal[value=/(^|\\s)(bg|text|border|ring|fill|stroke|from|to|via)-(red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|slate|gray|zinc|neutral|stone)-[0-9]{2,3}/]',
    message: 'Use theme token classes instead of Tailwind palette classes',
  },
];

const ALL_LAYERS = ['app', 'pages', 'widgets', 'features', 'entities', 'shared'];

const config = tseslint.config(
  { ignores: ['build', 'dist', 'node_modules', 'docs', 'src/shared/api/generated'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...tseslint.configs.stylistic,
  {
    files: ['**/*.{ts,tsx,mjs}'],
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser, ...globals.node },
    },
    plugins: { import: importPlugin, 'react-hooks': reactHooks },
    rules: {
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'error',
      'import/first': 'error',
      '@typescript-eslint/consistent-type-definitions': ['error', 'interface'],
      '@typescript-eslint/no-explicit-any': 'error',
      '@typescript-eslint/consistent-type-assertions': [
        'error',
        { assertionStyle: 'as', objectLiteralTypeAssertions: 'never' },
      ],
      '@typescript-eslint/no-empty-object-type': ['error', { allowInterfaces: 'with-single-extends' }],
      'max-len': ['error', { code: 140, comments: 80, ignoreUrls: true, ignoreStrings: true }],
    },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    plugins: { boundaries },
    settings: {
      'import/resolver': {
        typescript: { project: './tsconfig.json' },
        node: { extensions: ['.ts', '.tsx', '.js', '.jsx'] },
      },
      'boundaries/elements': [
        { type: 'app', pattern: 'src/app' },
        { type: 'pages', pattern: 'src/pages/*', capture: ['slice'] },
        { type: 'widgets', pattern: 'src/widgets/*', capture: ['slice'] },
        { type: 'features', pattern: 'src/features/*', capture: ['slice'] },
        { type: 'entities', pattern: 'src/entities/*', capture: ['slice'] },
        { type: 'shared', pattern: 'src/shared/*', capture: ['segment'] },
      ],
    },
    rules: {
      'boundaries/dependencies': [
        'error',
        {
          default: 'disallow',
          policies: [
            { from: { element: { type: 'app' } }, allow: { to: { element: { types: ALL_LAYERS } } } },
            { from: { element: { type: 'pages' } }, allow: { to: { element: { types: ['widgets', 'features', 'entities', 'shared'] } } } },
            { from: { element: { type: 'widgets' } }, allow: { to: { element: { types: ['features', 'entities', 'shared'] } } } },
            { from: { element: { type: 'features' } }, allow: { to: { element: { types: ['entities', 'shared'] } } } },
            { from: { element: { type: 'entities' } }, allow: { to: { element: { types: ['shared'] } } } },
            { from: { element: { type: 'shared' } }, allow: { to: { element: { types: ['shared'] } } } },
          ],
        },
      ],
      'boundaries/entry-point': [
        'error',
        {
          default: 'disallow',
          policies: [
            { target: { element: { types: ['pages', 'widgets', 'features', 'entities'] } }, allow: 'index.(ts|tsx)' },
            { target: { element: { types: ['app', 'shared'] } }, allow: '**' },
          ],
        },
      ],
    },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/shared/config/theme*.ts'],
    rules: { 'no-restricted-syntax': ['error', TYPE_LITERAL_SELECTOR, ...COLOR_SELECTORS] },
  },
  {
    // shadcn-generated files keep their upstream style
    files: ['src/shared/ui/**'],
    rules: {
      'no-restricted-syntax': ['error', ...COLOR_SELECTORS],
      '@typescript-eslint/consistent-type-assertions': 'off',
    },
  },
  {
    files: ['**/*.test.ts', '**/*.test.tsx'],
    rules: { 'no-restricted-syntax': ['error', ...COLOR_SELECTORS] },
  },
);

export default config;
