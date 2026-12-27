// Exercises the same static build and synthetic accounts as phase24-visual.mjs.
// No test submits a lifecycle, billing or account change.
import { expect } from "@playwright/test";

export async function inspectKeyboard(page, screen) {
  const button = (name) => page.getByRole("button", { name, exact: true });
  const press = (key) => page.keyboard.press(key);
  const dialog = page.getByRole("dialog");
  await expect(page.getByRole("main").first()).toBeVisible();
  if (screen === "home") {
    const theme = page.locator(".theme-toggle").first();
    const before = await page.locator("html").getAttribute("data-theme");
    await theme.press("Enter");
    await expect(page.locator("html")).not.toHaveAttribute(
      "data-theme",
      before,
    );
    await page.reload();
    await expect(page.locator("html")).not.toHaveAttribute(
      "data-theme",
      before,
    );
    await theme.press("Enter");
    await page.setViewportSize({ width: 360, height: 800 });
    await button("Open navigation").press("Enter");
    await expect(
      page.getByRole("navigation", { name: "Mobile navigation" }),
    ).toBeVisible();
    await press("Escape");
    await expect(button("Open navigation")).toBeFocused();
  }
  if (screen === "overview") {
    await page.setViewportSize({ width: 390, height: 844 });
    await button("Open navigation").press("Enter");
    await expect(page.locator("#app-sidebar")).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(() => document.activeElement?.closest("aside")?.id),
      )
      .toBe("app-sidebar");
    await press("Escape");
    await expect(button("Open navigation")).toBeFocused();
  }
  if (screen === "admin") {
    await page.getByRole("tab", { name: "Fleet & health" }).press("ArrowRight");
    await expect(
      page.getByRole("tab", { name: "Model cache" }),
    ).toHaveAttribute("aria-selected", "true");
  }
  if (screen === "customers") {
    await button("Suspend").press("Enter");
    await expect(dialog).toHaveAccessibleName("Suspend customer access?");
    await expect(button("Suspend access")).toBeDisabled();
    await dialog.getByLabel("Audit reason").fill("Test without submission");
    await expect(button("Suspend access")).toBeEnabled();
    await press("Escape");
    await expect(button("Suspend")).toBeFocused();
  }
  if (screen === "instance") {
    await button("Terminate").first().press("Enter");
    await expect(dialog).toHaveAccessibleName(
      "Permanently terminate this instance?",
    );
    await expect(dialog).toContainText("All instance data will be destroyed");
    for (let i = 0; i < 7; i++) {
      await press("Tab");
      await expect
        .poll(() =>
          page.evaluate(
            () => !!document.activeElement?.closest("[role=dialog]"),
          ),
        )
        .toBe(true);
    }
    await press("Escape");
    await expect(dialog).toHaveCount(0);
  }
  if (screen === "feedback") {
    await expect(dialog).toHaveAccessibleName("Share Founding Beta feedback");
    await expect(
      dialog.getByRole("textbox", { name: "Feedback" }),
    ).toBeFocused();
  }
  if (screen === "api") {
    await expect(button("Enable API access")).toBeVisible();
    await expect(page.getByLabel("Base URL")).toHaveAttribute("readonly", "");
    await page.getByRole("tab", { name: "Python" }).press("Home");
    await expect(page.getByLabel("curl example")).toContainText(
      "$CORESOME_API_KEY",
    );
  }
  if (screen === "image") {
    const input = page.getByRole("tab", { name: "Inputs" });
    await page.getByRole("tab", { name: "Outputs" }).press("ArrowLeft");
    await expect(input).toHaveAttribute("aria-selected", "true");
    await expect(input).toBeFocused();
  }
  if (screen === "playground") {
    await expect(page.locator("#result-panel pre")).toContainText("torch.cuda");
    await expect(page.locator("#turn-list button")).toHaveCount(1);
  }
  if (screen === "login") {
    const show = page.locator(".password-visibility-toggle");
    await show.press("Enter");
    await expect(
      page.locator('input[autocomplete="current-password"]'),
    ).toHaveAttribute("type", "text");
  }
  if (screen === "checkout")
    await expect(dialog).toHaveAccessibleName("Add USD service credits");
  const tree = await page.getByRole("main").first().ariaSnapshot();
  if (!tree.includes("heading") && !(await dialog.count()))
    throw Error("Missing heading in accessibility tree");
  console.log("Keyboard and accessible names passed", screen);
}
