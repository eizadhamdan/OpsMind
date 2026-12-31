import { ApiError, auth, del, fileUrl, get, post, put, rows } from "@/lib/api";

describe("API client", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("stores and clears authentication tokens", () => {
    auth.set("access-token", "refresh-token");
    expect(auth.token).toBe("access-token");
    expect(localStorage.getItem("opsmind.refresh")).toBe("refresh-token");
    auth.clear();
    expect(auth.token).toBeNull();
  });

  it("unwraps arrays and paginated rows", () => {
    expect(rows([1, 2])).toEqual([1, 2]);
    expect(rows({ results: [3, 4] })).toEqual([3, 4]);
    expect(rows({})).toEqual([]);
  });

  it("builds artifact URLs with the access token", () => {
    auth.set("abc", "refresh");
    expect(fileUrl("page/key")).toBe("/api/files/page/key?token=abc");
    expect(fileUrl()).toBe("");
  });

  it("adds authorization and JSON request options", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    auth.set("token", "refresh");

    await post("/example/", { name: "opsmind" });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/example/",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ Authorization: "Bearer token", "Content-Type": "application/json" }),
        body: JSON.stringify({ name: "opsmind" }),
      }),
    );
  });

  it("reports server error details", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "No access" }), { status: 403, headers: { "Content-Type": "application/json" } }),
    );

    await expect(get("/forbidden/")).rejects.toEqual(expect.objectContaining({
      status: 403,
      message: "No access",
    }));
  });

  it("handles 204 responses and delete requests", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await expect(del("/item/1")).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith("/api/item/1", expect.objectContaining({ method: "DELETE" }));
  });

  it("supports PUT JSON payloads", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ updated: true }), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    await put("/item/1", { enabled: true });
    expect(fetchMock.mock.calls[0][1]?.body).toBe(JSON.stringify({ enabled: true }));
  });
});
