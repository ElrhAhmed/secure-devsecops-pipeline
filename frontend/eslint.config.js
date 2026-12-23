import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["node_modules", "test-results"] },
  js.configs.recommended,
  tseslint.configs.strict,
  {
    files: ["public/*.js"],
    languageOptions: {
      globals: { matchMedia: "readonly", localStorage: "readonly", document: "readonly", addEventListener: "readonly" },
    },
  },
  reactHooks.configs.flat.recommended,
);
