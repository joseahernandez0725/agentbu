import { expect, test } from "@playwright/test";

test("manifest is served and linked", async ({ page, request }) => {
  const res = await request.get("/manifest.json");
  expect(res.ok()).toBe(true);
  expect((await res.json()).display).toBe("standalone");
  await page.goto("/");
  await expect(page.locator('link[rel="manifest"]')).toHaveCount(1);
});
