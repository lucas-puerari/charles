import next from "eslint-config-next";
import tseslint from "typescript-eslint";

// Strict, type-aware linting: Next's rules plus typescript-eslint's strictest presets.
// Every relaxation below is deliberate and says why.
const config = tseslint.config(
  { ignores: [".next/**", "out/**", "coverage/**", "next-env.d.ts"] },
  ...next,
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      // `onClick={() => setOpen(false)}` is idiomatic React; flag only the confusing forms.
      "@typescript-eslint/no-confusing-void-expression": ["error", { ignoreArrowShorthand: true }],
      // Numbers interpolate predictably; everything else must be converted explicitly.
      "@typescript-eslint/restrict-template-expressions": ["error", { allowNumber: true }],
      // `text.trim() || null` treats an empty string as missing on purpose.
      "@typescript-eslint/prefer-nullish-coalescing": ["error", { ignorePrimitives: { string: true } }],
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
      // `x != null` is the one idiomatic loose comparison: null or undefined.
      eqeqeq: ["error", "always", { null: "ignore" }],
      "no-console": "error",
      "prefer-const": "error",
      "no-param-reassign": "error",
      "object-shorthand": "error",
    },
  },
  {
    // Tests stub callbacks with no-op and async fakes that satisfy an interface without awaiting.
    files: ["**/*.test.ts", "**/*.test.tsx", "src/test-utils/**"],
    rules: {
      "@typescript-eslint/no-empty-function": "off",
      "@typescript-eslint/require-await": "off",
      "@typescript-eslint/unbound-method": "off",
      // A missing element or entry fails the test anyway; a guard would only add noise.
      "@typescript-eslint/no-non-null-assertion": "off",
    },
  },
  {
    // Plain JS config files are outside the TypeScript project.
    files: ["**/*.mjs", "**/*.js"],
    ...tseslint.configs.disableTypeChecked,
  },
);

export default config;
