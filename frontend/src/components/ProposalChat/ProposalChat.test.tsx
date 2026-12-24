import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { ProposalOut } from "@/lib/api";

import { ProposalChat } from "@/components/ProposalChat";
import { mockFetch } from "@/test-utils/fetch";
import { proposal, run } from "@/test-utils/proposals";
import { wrap } from "@/test-utils/render";

const chat = () => within(screen.getByRole("region", { name: "Proposal: Rollout of the new shape" }));
const send = () => chat().getByRole("button", { name: "Send" });

describe("ProposalChat", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows why, the options with what they mean and the recommended one, and a link to the thread", () => {
    mockFetch();
    wrap(<ProposalChat proposal={proposal()} />);
    expect(chat().getByText("Rollout of the new shape")).toBeInTheDocument();
    expect(chat().getByRole("link", { name: /Open thread/ })).toHaveAttribute("href", "https://gl/g/app/-/merge_requests/60#note_1");
    expect(chat().getByText("Old and new signals refuse each other")).toBeInTheDocument();
    const options = within(chat().getByRole("radiogroup", { name: "Options" })).getAllByRole("radio");
    expect(options.map((o) => o.textContent)).toEqual([
      "1.Hard cutover",
      "2.Alias for one releaseBoth names work until 2.0Recommended",
      "DeclineNone of these: close it without starting a session. What you write goes into the chat as why.",
    ]);
    expect(options.every((o) => o.getAttribute("aria-checked") === "false")).toBe(true);
  });

  it("reads as a chat: the reason opens it, the replies follow, the options come last", () => {
    mockFetch();
    const scroll = vi.mocked(Element.prototype.scrollIntoView);
    scroll.mockClear();
    const p = proposal({ messages: [{ role: "user", text: "Why not both?", at: "2026-11-17T09:00:00Z" }] });
    const { unmount } = wrap(<ProposalChat proposal={p} />);
    const log = chat().getByRole("log", { name: "Chat with the agent" });
    expect(log.textContent).toMatch(/Old and new signals refuse each other.*Agent.*Why not both\?.*You/);
    expect(log.compareDocumentPosition(chat().getByRole("radiogroup", { name: "Options" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Inline, the page scrolls as it likes; in a panel it opens on the options.
    expect(scroll).not.toHaveBeenCalled();
    unmount();
    wrap(<ProposalChat proposal={p} header={false} />);
    expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
  });

  it("shows a run stopped by its usage limit apart, and says the answer was not acted on while it is the last word", () => {
    mockFetch();
    const limit = { role: "agent" as const, text: "pi hit its usage limit, so the run stopped: resets 3pm", at: "2026-11-17T09:05:00Z", run_id: 9, usage_limit: true };
    const answered = { role: "user" as const, text: "Option 1: Hard cutover", at: "2026-11-17T09:00:00Z", option: 0 };
    const { unmount } = wrap(<ProposalChat proposal={proposal({ messages: [answered, limit], run: run({ status: "failed", agent_id: 2 }) })} />);
    const note = chat().getByRole("note", { name: "Usage limit reached" });
    expect(note).toHaveTextContent("Usage limit reachedpi hit its usage limit, so the run stopped: resets 3pm");
    const warning = within(chat().getByRole("group", { name: "Your answer" })).getByRole("status");
    expect(warning).toHaveTextContent(/Your answer was not acted on/);
    expect(within(warning).getByRole("link", { name: "Agents" })).toHaveAttribute("href", "/agents?agent=2");
    unmount();
    // Answered again since, or a run with no agent: the note stays in the chat, the warning goes or links to all agents.
    const { unmount: second } = wrap(<ProposalChat proposal={proposal({ messages: [answered, limit, answered] })} />);
    expect(chat().getByRole("note", { name: "Usage limit reached" })).toBeInTheDocument();
    expect(chat().queryByRole("status")).toBeNull();
    second();
    wrap(<ProposalChat proposal={proposal({ messages: [limit] })} />);
    expect(chat().getByRole("link", { name: "Agents" })).toHaveAttribute("href", "/agents");
  });

  it("renders the reason as markdown: links open in a new tab, code blocks keep their text", () => {
    mockFetch();
    const reason = "Asked again in the [same thread](https://gl/g/app/-/merge_requests/60#note_2).\n\n```\n- `Da decidere`: old text\n```";
    wrap(<ProposalChat proposal={proposal({ reason })} header={false} />);
    expect(chat().getByRole("link", { name: "same thread" })).toHaveAttribute("target", "_blank");
    expect(chat().getByText("- `Da decidere`: old text").closest("pre")).not.toBeNull();
    expect(chat().queryByText(/\]\(https/)).toBeNull();
  });

  it("names a link of a run plainly, and leaves the header to a panel that has one", () => {
    mockFetch();
    const { unmount } = wrap(<ProposalChat proposal={proposal({ kind: "run", url: "https://docs/plan" })} />);
    expect(chat().getByRole("link", { name: /Open link/ })).toHaveAttribute("href", "https://docs/plan");
    unmount();
    wrap(<ProposalChat proposal={proposal()} header={false} />);
    expect(chat().queryByText("Rollout of the new shape")).toBeNull();
    expect(chat().queryByRole("link")).toBeNull();
  });

  it("while it waits on someone else, says on what, and lets you write but not pick an option again", async () => {
    const calls = mockFetch(() => proposal({ status: "answered" }));
    wrap(<ProposalChat proposal={proposal({ status: "waiting", messages: [
        { role: "user", text: "Option 1", at: "2026-11-17T08:10:00Z" },
        { role: "agent", text: "Waiting on: merge of g/lib!156\n by a maintainer", at: "2026-11-17T08:12:00Z", waiting: true },
        { role: "agent", text: "Opened g/lib!156.", at: "2026-11-17T08:13:00Z", run_id: 3 },
      ] })} />);
    expect(chat().getByRole("status", { name: "Waiting on others" })).toHaveTextContent("waiting on merge of g/lib!156 by a maintainer");
    expect(chat().getByText("The options")).toBeInTheDocument();
    expect(chat().getByRole("radio", { name: /Hard cutover/ })).toBeDisabled();
    fireEvent.change(chat().getByLabelText("Your answer or a question"), { target: { value: "lib 0.5.0 is out" } });
    fireEvent.click(send());
    await waitFor(() => expect(calls).toContainEqual(expect.objectContaining({ url: "/api/proposals/5/answer", body: { text: "lib 0.5.0 is out" } })));
  });

  it("sends nothing until an option is picked or something is written", async () => {
    const calls = mockFetch(() => proposal({ status: "answered" }));
    wrap(<ProposalChat proposal={proposal()} />);
    expect(send()).toBeDisabled();
    fireEvent.change(chat().getByLabelText("Your answer or a question"), { target: { value: "   " } });
    expect(send()).toBeDisabled();
    // A second click on the picked option takes it back.
    fireEvent.click(chat().getByRole("radio", { name: /Hard cutover/ }));
    expect(chat().getByRole("radio", { name: /Hard cutover/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(chat().getByRole("radio", { name: /Hard cutover/ }));
    expect(chat().getByRole("radio", { name: /Hard cutover/ })).toHaveAttribute("aria-checked", "false");
    expect(send()).toBeDisabled();
    expect(calls).toEqual([]);
  });

  it("sends the picked option with the trimmed words, then clears the form and refreshes the lists", async () => {
    const calls = mockFetch(() => proposal());
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    render(
      <QueryClientProvider client={client}>
        <ProposalChat proposal={proposal()} />
      </QueryClientProvider>,
    );
    fireEvent.click(chat().getByRole("radio", { name: /Alias for one release/ }));
    const box = chat().getByLabelText("Option 2, and anything to add");
    fireEvent.change(box, { target: { value: "  only until 2.0  " } });
    fireEvent.click(send());
    await waitFor(() => expect(calls).toEqual([{ url: "/api/proposals/5/answer", method: "POST", body: { option: 2, text: "only until 2.0" } }]));
    await waitFor(() => expect(chat().getByLabelText("Your answer or a question")).toHaveValue(""));
    expect(chat().getByRole("radio", { name: /Alias for one release/ })).toHaveAttribute("aria-checked", "false");
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["proposals"] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inbox"] });
  });

  it("sends a question without an option", async () => {
    const calls = mockFetch(() => proposal());
    wrap(<ProposalChat proposal={proposal()} />);
    fireEvent.change(chat().getByLabelText("Your answer or a question"), { target: { value: "Who uses the old name?" } });
    fireEvent.click(send());
    await waitFor(() => expect(calls[0]).toEqual({ url: "/api/proposals/5/answer", method: "POST", body: { text: "Who uses the old name?" } }));
  });

  it("keeps what was written when sending fails, and says why", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Proposal already closed" }), { status: 409 }));
    wrap(<ProposalChat proposal={proposal()} />);
    fireEvent.change(chat().getByLabelText("Your answer or a question"), { target: { value: "Go" } });
    fireEvent.click(send());
    expect(await screen.findByText("Proposal already closed")).toBeInTheDocument();
    expect(chat().getByLabelText("Your answer or a question")).toHaveValue("Go");
  });

  it("declines as one more option: Send closes it with none of the others, the words written as why", async () => {
    const calls = mockFetch(() => proposal({ status: "resolved" }));
    const onAnswered = vi.fn();
    const { unmount } = wrap(<ProposalChat proposal={proposal()} onAnswered={onAnswered} />);
    expect(chat().queryByRole("button", { name: "Decline" })).toBeNull();
    // Picking Decline takes the place of a picked option: only the close goes out.
    fireEvent.click(chat().getByRole("radio", { name: /Hard cutover/ }));
    fireEvent.click(chat().getByRole("radio", { name: /^Decline/ }));
    expect(chat().getByRole("radio", { name: /Hard cutover/ })).toHaveAttribute("aria-checked", "false");
    expect(chat().getByRole("radio", { name: /^Decline/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(send());
    await waitFor(() => expect(calls).toEqual([{ url: "/api/proposals/5/resolve", method: "POST", body: { by: "user" } }]));
    await waitFor(() => expect(onAnswered).toHaveBeenCalledOnce());
    unmount();
    calls.length = 0;
    wrap(<ProposalChat proposal={proposal()} />);
    // A second click takes it back, like any option.
    fireEvent.click(chat().getByRole("radio", { name: /^Decline/ }));
    fireEvent.click(chat().getByRole("radio", { name: /^Decline/ }));
    expect(chat().getByRole("radio", { name: /^Decline/ })).toHaveAttribute("aria-checked", "false");
    expect(send()).toBeDisabled();
    fireEvent.click(chat().getByRole("radio", { name: /^Decline/ }));
    fireEvent.change(chat().getByLabelText("Why you decline (optional)"), { target: { value: "  Not needed anymore  " } });
    fireEvent.click(send());
    await waitFor(() => expect(calls).toEqual([{ url: "/api/proposals/5/resolve", method: "POST", body: { by: "user", summary: "Not needed anymore" } }]));
  });

  it("has no Mark resolved, and says when the answer is sent", async () => {
    mockFetch();
    const onAnswered = vi.fn();
    wrap(<ProposalChat proposal={proposal()} onAnswered={onAnswered} />);
    expect(chat().queryByRole("button", { name: "Mark resolved" })).toBeNull();
    fireEvent.change(chat().getByLabelText("Your answer or a question"), { target: { value: "Go" } });
    fireEvent.click(send());
    await waitFor(() => expect(onAnswered).toHaveBeenCalledOnce());
  });

  it("shows the conversation so far, who said what", () => {
    mockFetch();
    const messages: ProposalOut["messages"] = [
      { role: "user", text: "Why not both?", at: "2026-11-17T08:10:00Z" },
      { role: "agent", text: "Because **both** break 1.x", at: "2026-11-17T08:20:00Z" },
      { role: "charles", text: "Closed: the merge request left the inbox", at: "2026-11-17T08:30:00Z" },
    ];
    wrap(<ProposalChat proposal={proposal({ messages })} />);
    expect(chat().getByText("Why not both?")).toBeInTheDocument();
    // The agent writes Markdown.
    expect(chat().getByText("both").tagName).toBe("STRONG");
    expect(chat().getByText(/^You ·/)).toBeInTheDocument();
    // The agent's reason opens the chat, its reply is the second.
    expect(chat().getAllByText(/^Agent ·/)).toHaveLength(2);
    expect(chat().getByText(/^Charles ·/)).toBeInTheDocument();
  });

  it("locks the options while an agent works on the answer, with a way to its session", () => {
    mockFetch();
    const { unmount } = wrap(<ProposalChat proposal={proposal({ status: "answered", run: run({ session_id: 4 }) })} />);
    expect(chat().getByText("An agent is working on your answer")).toBeInTheDocument();
    expect(chat().getByRole("link", { name: "Open session" })).toHaveAttribute("href", "/sessions?session=4");
    expect(chat().getAllByRole("radio").every((r) => (r as HTMLButtonElement).disabled)).toBe(true);
    expect(chat().queryByRole("button", { name: "Send" })).toBeNull();
    expect(chat().queryByRole("button", { name: "Mark resolved" })).toBeNull();
    expect(chat().queryByRole("radio", { name: /^Decline/ })).toBeNull();
    unmount();
    // Before the session exists there is nothing to open yet.
    wrap(<ProposalChat proposal={proposal({ status: "answered", run: run({ session_id: null }) })} />);
    expect(chat().queryByRole("link", { name: "Open session" })).toBeNull();
  });
});
