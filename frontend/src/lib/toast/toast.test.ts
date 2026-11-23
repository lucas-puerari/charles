import { clearToasts, currentToast, dismissToast, errorText, subscribeToasts, toast } from "./toast";

describe("toast", () => {
  it("shows the newest toast, replacing the one on screen", () => {
    toast.success("Saved");
    const saved = currentToast()!;
    expect(saved).toMatchObject({ severity: "success", text: "Saved" });
    toast.error(new Error("glab: 405"));
    expect(currentToast()).toMatchObject({ severity: "error", text: "glab: 405" });
    expect(currentToast()!.id).toBeGreaterThan(saved.id);
  });

  it("hides a toast once dismissed, but not a newer one that replaced it", () => {
    toast.success("Saved");
    const old = currentToast()!;
    toast.success("Merged");
    dismissToast(old.id);
    expect(currentToast()).toMatchObject({ text: "Merged" });
    dismissToast(currentToast()!.id);
    expect(currentToast()).toBeNull();
  });

  it("tells subscribers about every change until they leave", () => {
    const listener = vi.fn();
    const leave = subscribeToasts(listener);
    toast.success("Saved");
    clearToasts();
    expect(listener).toHaveBeenCalledTimes(2);
    leave();
    toast.success("Again");
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("reads the text of anything thrown", () => {
    expect(errorText(new Error("boom"))).toBe("boom");
    expect(errorText("Network down")).toBe("Network down");
  });
});
