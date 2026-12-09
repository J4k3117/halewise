// @ts-check
// SPDX-License-Identifier: AGPL-3.0-only
/**
 * ESLint flat config of the Halewise frontend.
 *
 * Besides the usual TypeScript/React rules it enforces the module boundaries
 * (eslint-plugin-boundaries):
 * - a feature (`src/features/<id>/`) never imports another feature or the app shell,
 * - widgets (`src/widgets/`) never import features or the app shell,
 * - shared code (`src/lib/`) never imports features, widgets or the app shell,
 * - only `src/lib/chat/` imports the AI SDK packages (`ai`, `@ai-sdk/*`).
 */
import js from "@eslint/js";
import boundaries from "eslint-plugin-boundaries";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

/** Module specifiers of the Vercel AI SDK. */
const AI_SDK = ["ai", "@ai-sdk/*"];

export default defineConfig([
  globalIgnores(["dist/", "coverage/", "node_modules/", "src/lib/api/gen/", "playwright-report/", "test-results/"]),

  {
    name: "halewise/typescript",
    files: ["**/*.{ts,tsx,js,mjs}"],
    ignores: ["public/**"],
    extends: [js.configs.recommended, tseslint.configs.strictTypeChecked, tseslint.configs.stylisticTypeChecked],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      "@typescript-eslint/consistent-type-imports": ["error", { fixStyle: "inline-type-imports" }],
      "@typescript-eslint/no-import-type-side-effects": "error",
      // A `default` branch is a deliberate catch-all (e.g. stream parts this client ignores).
      "@typescript-eslint/switch-exhaustiveness-check": ["error", { considerDefaultExhaustiveForUnions: true }],
      eqeqeq: ["error", "always"],
      "no-console": ["error", { allow: ["warn", "error"] }],
    },
  },

  {
    name: "halewise/react",
    files: ["src/**/*.{ts,tsx}"],
    extends: [reactHooks.configs.flat["recommended-latest"], reactRefresh.configs.vite],
    languageOptions: { globals: globals.browser },
  },

  {
    name: "halewise/node",
    files: ["*.{js,ts}", "scripts/**/*.mjs", "tests/**/*.ts"],
    languageOptions: { globals: globals.node },
    rules: { "no-console": "off" },
  },

  {
    name: "halewise/public-scripts",
    files: ["public/**/*.js"],
    extends: [js.configs.recommended],
    languageOptions: { sourceType: "script", globals: globals.browser },
  },

  {
    name: "halewise/tests",
    files: ["src/**/*.test.{ts,tsx}", "src/test/**/*.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-non-null-assertion": "off",
      "react-refresh/only-export-components": "off",
    },
  },

  {
    name: "halewise/boundaries",
    files: ["src/**/*.{ts,tsx}"],
    plugins: { boundaries },
    settings: {
      "import/resolver": { node: { extensions: [".ts", ".tsx", ".js", ".json"] } },
      "boundaries/include": ["src/**/*"],
      // First match wins: `lib/chat` before the rest of `lib`.
      "boundaries/elements": [
        { type: "app", pattern: "src/app" },
        { type: "feature", pattern: "src/features/*", capture: ["feature"] },
        { type: "widgets", pattern: "src/widgets" },
        { type: "chat-client", pattern: "src/lib/chat" },
        { type: "lib", pattern: "src/lib" },
        { type: "test-support", pattern: "src/test" },
      ],
    },
    rules: {
      "boundaries/dependencies": [
        "error",
        {
          default: "allow",
          checkAllOrigins: true,
          policies: [
            {
              from: { element: { type: "feature" } },
              disallow: { to: { element: { types: { anyOf: ["feature", "app"] } } } },
              message:
                "Features are independent: import shared code from src/lib/ instead of another feature (or the app shell).",
            },
            {
              from: { element: { type: "widgets" } },
              disallow: { to: { element: { types: { anyOf: ["feature", "app"] } } } },
              message: "Widgets only receive data; they must not import features or the app shell.",
            },
            {
              from: { element: { types: { anyOf: ["lib", "chat-client"] } } },
              disallow: { to: { element: { types: { anyOf: ["feature", "widgets", "app"] } } } },
              message: "Shared code in src/lib/ must not depend on features, widgets or the app shell.",
            },
            {
              from: { element: { type: "!chat-client" } },
              disallow: { to: { module: { origin: "external", source: AI_SDK } } },
              message: "Only src/lib/chat/ may import the AI SDK (ai, @ai-sdk/*); use its exports instead.",
            },
          ],
        },
      ],
    },
  },
]);
