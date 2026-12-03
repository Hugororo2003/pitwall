import { expect, test } from '@playwright/test';

/** Fase 0: la web actual debe pasar esto tal cual. Nunca debe dejar de pasar. */

function trackErrors(page: import('@playwright/test').Page): string[] {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));
  return errors;
}

test('la landing carga sin errores de consola', async ({ page }) => {
  const errors = trackErrors(page);
  const res = await page.goto('/');
  expect(res?.status()).toBe(200);
  await expect(page.locator('h1')).toHaveCount(1);
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  await page.waitForLoadState('networkidle');
  expect(errors).toEqual([]);
});

test('el panel demo carga y pinta 20 pilotos', async ({ page }) => {
  const errors = trackErrors(page);
  const res = await page.goto('/app.html');
  expect(res?.status()).toBe(200);
  await expect(page.locator('#tower tr')).toHaveCount(20, { timeout: 15_000 });
  await expect(page.locator('#conn')).toContainText('Demo');
  expect(errors).toEqual([]);
});
