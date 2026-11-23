import { currentToast } from "../toast";

import { makeQueryClient, type MutationToasts } from "./queryClient";

/** Runs one mutation through the client's cache, as ``useMutation`` does. */
async function mutate(meta: MutationToasts, fn: () => Promise<unknown>, variables?: unknown) {
  const client = makeQueryClient();
  const mutation = client.getMutationCache().build(client, { mutationFn: fn, meta });
  return mutation.execute(variables).catch(() => undefined);
}

describe("makeQueryClient", () => {
  it("shows every failed write as an error toast", async () => {
    await mutate({}, () => Promise.reject(new Error("glab: 405 not mergeable")));
    expect(currentToast()).toMatchObject({ severity: "error", text: "glab: 405 not mergeable" });
  });

  it("shows a success toast only for a write that has one", async () => {
    await mutate({}, () => Promise.resolve({}));
    expect(currentToast()).toBeNull();
    await mutate({ success: "Saved" }, () => Promise.resolve({}));
    expect(currentToast()).toMatchObject({ severity: "success", text: "Saved" });
  });

  it("builds the success text from the answer and what was sent, or skips it", async () => {
    const success = (data: unknown, variables: unknown) =>
      (data as { failed: boolean }).failed ? null : `Moved to ${variables as string}`;
    await mutate({ success }, () => Promise.resolve({ failed: false }), "Done");
    expect(currentToast()).toMatchObject({ text: "Moved to Done" });
    await mutate({ success: "Other" }, () => Promise.resolve({}));
    await mutate({ success }, () => Promise.resolve({ failed: true }), "Done");
    expect(currentToast()).toMatchObject({ text: "Other" }); // nothing new: the answer reported a failure
  });
});
