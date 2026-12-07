import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { clearToasts } from "@/lib/toast";

// Toasts live in a module store: a case must not see the previous one's.
afterEach(() => clearToasts());

// jsdom does not lay pages out, so it has no scrollIntoView: a link to a card scrolls to it.
// Node-environment tests (the proxy) have no DOM at all.
if (typeof Element !== "undefined") Element.prototype.scrollIntoView = vi.fn();

// findBy*/waitFor give up after 1s by default: too short for heavy MUI renders on the slower CI runners.
configure({ asyncUtilTimeout: process.env.CI ? 10_000 : 1_000 });
