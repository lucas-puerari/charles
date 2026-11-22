import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { ProfileSettings } from "@/components/ProfileSettings";
import { requestBody } from "@/test-utils/fetch";

function mockApi(fail = false) {
  const puts: unknown[] = [];
  let saved = { name: "the user", language: "English" };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
    if (init?.method === "PUT") {
      if (fail) return new Response(JSON.stringify({ detail: "Give a language on one line" }), { status: 400 });
      saved = requestBody(init) as typeof saved;
      puts.push(saved);
    }
    return new Response(JSON.stringify(saved), { status: 200 });
  });
  return puts;
}

function renderCard() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ProfileSettings />
    </QueryClientProvider>,
  );
}

describe("ProfileSettings", () => {
  it("saves the trimmed name and language as each field is left, with no Save button", async () => {
    const puts = mockApi();
    renderCard();
    const name = await screen.findByLabelText("Name");
    expect(name).toHaveValue("the user");
    expect(screen.getByText("Ready")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    fireEvent.blur(name);
    expect(puts).toEqual([]); // nothing changed, nothing sent
    fireEvent.change(name, { target: { value: "  Lucas " } });
    fireEvent.blur(name);
    await waitFor(() => expect(puts).toEqual([{ name: "Lucas", language: "English" }]));
    const language = screen.getByLabelText("Reply language");
    fireEvent.change(language, { target: { value: "Italian" } });
    fireEvent.blur(language);
    await waitFor(() => expect(puts).toEqual([{ name: "Lucas", language: "English" }, { name: "Lucas", language: "Italian" }]));
  });

  it("saves a language picked from the list without leaving the field", async () => {
    const puts = mockApi();
    renderCard();
    const language = await screen.findByLabelText("Reply language");
    fireEvent.change(language, { target: { value: "Fren" } });
    fireEvent.click(await screen.findByRole("option", { name: "French" }));
    await waitFor(() => expect(puts).toEqual([{ name: "the user", language: "French" }]));
  });

  it("keeps a blank field as a draft and flags it", async () => {
    const puts = mockApi();
    renderCard();
    const name = await screen.findByLabelText("Name");
    fireEvent.change(name, { target: { value: " " } });
    fireEvent.blur(name);
    expect(screen.getByText("Required")).toBeInTheDocument();
    expect(puts).toEqual([]);
  });

  it("flags a blank reply language too", async () => {
    const puts = mockApi();
    renderCard();
    const language = await screen.findByLabelText("Reply language");
    fireEvent.change(language, { target: { value: " " } });
    fireEvent.blur(language);
    expect(screen.getByText("Required")).toBeInTheDocument();
    expect(puts).toEqual([]);
  });

  it("shows what the server refused", async () => {
    mockApi(true);
    renderCard();
    const language = await screen.findByLabelText("Reply language");
    fireEvent.change(language, { target: { value: "1" } });
    fireEvent.blur(language);
    expect(await screen.findByText("Give a language on one line")).toBeInTheDocument();
  });

  it("shows why the profile could not be loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ detail: "Profile store unavailable" }), { status: 500 }),
    );
    renderCard();
    expect(await screen.findByText("Profile store unavailable")).toBeInTheDocument();
    expect(screen.queryByLabelText("Name")).toBeNull();
  });
});
