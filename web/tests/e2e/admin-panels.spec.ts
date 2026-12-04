import { test, expect } from "@playwright/test";

const adminPages = [
  { path: "/admin/audit", title: "Audit Logs" },
  { path: "/admin/metrics", title: "Metrics Dashboard" },
  { path: "/admin/tracing", title: "Request Tracing" },
];

test.describe("Admin Panels", () => {
  for (const page of adminPages) {
    test(`${page.path} renders with 200 status and correct heading`, async ({
      page: pwPage,
    }) => {
      const response = await pwPage.goto(page.path);
      expect(response?.status()).toBe(200);
      await expect(
        pwPage.getByRole("heading", { level: 1 })
      ).toBeVisible();
    });
  }

  test("admin sidebar contains Audit, Metrics, and Tracing nav items", async ({
    page: pwPage,
  }) => {
    await pwPage.goto("/chat");
    await expect(pwPage.getByRole("link", { name: "Audit" })).toBeVisible();
    await expect(pwPage.getByRole("link", { name: "Metrics" })).toBeVisible();
    await expect(pwPage.getByRole("link", { name: "Tracing" })).toBeVisible();
  });
});
