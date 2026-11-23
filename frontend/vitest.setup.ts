import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";

import { clearToasts } from "@/lib/toast";

// Toasts live in a module store: a case must not see the previous one's.
afterEach(() => clearToasts());
