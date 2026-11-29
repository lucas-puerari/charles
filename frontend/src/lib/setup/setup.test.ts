import type { ProviderOut } from "@/lib/api";

import {
  agentCliState,
  agentName,
  editorState,
  entryPointState,
  gitState,
  itemUrl,
  missingOf,
  profileState,
  providerState,
  setupUrl,
  terminalState,
} from "./setup";

const tool = { installed: true, path: null, version: null, min_version: "1", supported: true, terminals: 0 };

describe("setup states", () => {
  it("is ready, missing or off, off only for what can be switched off or left unchosen", () => {
    expect(entryPointState({ folders: ["/w"], repos: [] })).toBe("ready");
    expect(entryPointState({ folders: [], repos: [] })).toBe("missing");
    expect(terminalState({ ...tool, ready: true })).toBe("ready");
    expect(terminalState({ ...tool, ready: false })).toBe("missing");
    expect(gitState({ ...tool, ready: true })).toBe("ready");
    expect(gitState({ ...tool, ready: false })).toBe("missing");
    expect(editorState({ selected: null, ready: false, editors: [] })).toBe("off");
    expect(editorState({ selected: "zed", ready: true, editors: [] })).toBe("ready");
    expect(editorState({ selected: "zed", ready: false, editors: [] })).toBe("missing");
    expect(profileState({ name: "Ada", language: "English" })).toBe("ready");
    expect(profileState({ name: "", language: "English" })).toBe("missing");
    expect(profileState({ name: "Ada", language: "" })).toBe("missing");
  });

  it("calls an agent CLI ready once installed with credentials, and off when switched off", () => {
    const cli = { cli: "pi", enabled: true, installed: true, configured: true, path: null };
    expect(agentCliState(cli)).toBe("ready");
    expect(agentCliState({ ...cli, configured: false })).toBe("missing");
    expect(agentCliState({ ...cli, installed: false })).toBe("missing");
    expect(agentCliState({ ...cli, enabled: false, installed: false })).toBe("off");
  });

  it("calls a provider ready when it syncs, missing when on but not syncing, off when switched off", () => {
    const p = (enabled: boolean, active: boolean) => ({ enabled, active }) as ProviderOut;
    expect(providerState(p(true, true))).toBe("ready");
    expect(providerState(p(true, false))).toBe("missing");
    expect(providerState(p(false, false))).toBe("off");
  });

  it("keeps only what is missing", () => {
    const item = { card: "a", title: "A", page: "integrations" as const };
    expect(missingOf([{ ...item, state: "ready" }, { ...item, card: "b", state: "missing" }, { ...item, state: "off" }])).toEqual([
      { ...item, card: "b", state: "missing" },
    ]);
  });
});

describe("setup links", () => {
  it("opens a page, a tab, a card", () => {
    expect(setupUrl("preferences")).toBe("/preferences");
    expect(setupUrl("integrations", "code")).toBe("/integrations?tab=code");
    expect(setupUrl("preferences", undefined, "profile")).toBe("/preferences?card=profile");
    expect(itemUrl({ card: "git", title: "Git", page: "integrations", tab: "system", state: "missing" })).toBe(
      "/integrations?tab=system&card=git",
    );
  });

  it("names the agent CLIs it knows, any other by its command", () => {
    expect(agentName("claude")).toBe("Claude Code");
    expect(agentName("gemini")).toBe("gemini");
  });
});
