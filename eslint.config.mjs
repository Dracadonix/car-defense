import js from "@eslint/js";
import next from "@next/eslint-plugin-next";
import a11y from "eslint-plugin-jsx-a11y";
import hooks from "eslint-plugin-react-hooks";
import ts from "typescript-eslint";

export default ts.config(
  { ignores: ["**/node_modules/", "**/.next/", "**/dist/", "**/release/", "**/*.gen.ts", "**/next-env.d.ts", "backend/", "tests/e2e/{test-results,playwright-report}/"] },
  js.configs.recommended,
  ...ts.configs.recommended,
  {
    files: ["apps/**/*.{ts,tsx}", "packages/**/*.{ts,tsx}"],
    plugins: { "react-hooks": hooks, "jsx-a11y": a11y },
    rules: { ...hooks.configs.recommended.rules, ...a11y.flatConfigs.recommended.rules, "jsx-a11y/no-noninteractive-tabindex": ["error", { roles: ["tabpanel", "region"], tags: ["pre"] }] },
  },
  { files: ["apps/web/**/*.{ts,tsx}"], plugins: { "@next/next": next }, rules: { ...next.configs.recommended.rules, "@next/next/no-html-link-for-pages": "off" } },
);
