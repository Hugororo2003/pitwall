import { expect, test } from '@playwright/test';

/** v0.2: instalador de Windows (enlace estable) y app de escritorio sin notificaciones del navegador. */

const SETUP = 'https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-setup.exe';

test('la landing enlaza el instalador en el hero y en #usalo', async ({ page }) => {
  await page.goto('/');
  for (const scope of ['#top', '#usalo']) {
    const link = page.locator(scope).locator(`a[href="${SETUP}"]`).first();
    await expect(link, scope).toBeAttached();
    await expect(link, scope).toHaveAttribute('rel', /noopener/);
  }
  await expect(page.locator('#usalo')).toContainText('Más información');
});

test('la guía empieza por el instalador y explica WebView2', async ({ page }) => {
  await page.goto('/instalar.html');
  const first = page.locator('ol.steps.guide > li').first();
  await expect(first.locator(`a[href="${SETUP}"]`)).toBeVisible();
  await expect(page.locator('#problemas')).toContainText('WebView2');
  await expect(page.locator('#problemas')).toContainText('pitwall.log');
});

test('en la app de escritorio no se ofrece el botón de notificaciones', async ({ page }) => {
  await page.goto('/app.html?desktop');
  await expect(page.locator('#alerts-sound')).toBeAttached();
  await expect(page.locator('#alerts-notify')).toBeHidden();
});

test('en el navegador el botón de notificaciones sigue', async ({ page }) => {
  await page.goto('/app.html');
  await page.locator('#help-close').click();
  await expect(page.locator('#alerts-notify')).toBeVisible();
});

const DEB = 'https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-linux-amd64.deb';

test('Linux: la landing y la guía enlazan el .deb y explican cómo instalarlo', async ({ page }) => {
  await page.goto('/');
  for (const scope of ['#top', '#usalo']) {
    const link = page.locator(scope).locator(`a[href="${DEB}"]`).first();
    await expect(link, scope).toBeAttached();
    await expect(link, scope).toHaveAttribute('rel', /noopener/);
  }
  await page.goto('/instalar.html');
  const section = page.locator('#mac-linux');
  await expect(section.locator('#linux')).toBeVisible();
  await expect(section.locator('#macos')).toBeVisible();
  await expect(section.locator(`a[href="${DEB}"]`).first()).toBeVisible();
  await expect(section).toContainText('sudo apt install ./pitwall-linux-amd64.deb');
  await expect(section).toContainText('./iniciar.sh');
});
