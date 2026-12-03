import { expect, test } from '@playwright/test';

/** Panel en modo demo: diálogo de ayuda (primera visita) y banner de demo. */

test('banner de demo visible en el panel', async ({ page }) => {
  await page.goto('/app.html');
  const banner = page.locator('#demo-banner');
  await expect(banner).toBeVisible();
  await expect(banner).toContainText('Demo · replay de Canadá 2024');
  await expect(banner.getByRole('link', { name: /GitHub/ })).toHaveAttribute('href', /Hugororo2003\/pitwall/);
});

test('la ayuda se abre sola en la primera visita, se cierra y no vuelve a abrirse', async ({ page }) => {
  await page.goto('/app.html');
  const dlg = page.locator('#help');
  await expect(dlg).toBeVisible();
  await expect(dlg.getByRole('heading', { name: '¿Qué es pitwall?' })).toBeVisible();
  await expect(page.locator('#help-demo')).toBeVisible();

  await page.locator('#help-close').click();
  await expect(dlg).toBeHidden();

  await page.reload();
  await expect(page.locator('#help-open')).toBeVisible();
  await expect(dlg).toBeHidden();

  await page.getByRole('button', { name: 'Ayuda' }).click();
  await expect(dlg).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dlg).toBeHidden();
});

test('la ayuda se cierra al hacer clic en el fondo', async ({ page }) => {
  await page.goto('/app.html');
  const dlg = page.locator('#help');
  await expect(dlg).toBeVisible();
  await page.mouse.click(5, 5);
  await expect(dlg).toBeHidden();
});

test('botones de velocidad y pausa exponen aria-pressed', async ({ page }) => {
  await page.goto('/app.html');
  await page.keyboard.press('Escape');
  await expect(page.locator('#speeds .speed[aria-pressed="true"]')).toHaveCount(1);
  await expect(page.locator('#pause')).toHaveAttribute('aria-pressed', /true|false/);
});
