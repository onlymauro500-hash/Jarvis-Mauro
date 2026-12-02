// Renders public/icon.svg to the PNG sizes the PWA manifest needs (uses the preinstalled Playwright).
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
(async () => {
  const pub = path.join(__dirname, "..", "frontend", "public");
  const svg = fs.readFileSync(path.join(pub, "icon.svg"), "utf8");
  const browser = await chromium.launch();
  for (const size of [192, 512]) {
    const page = await browser.newPage({ viewport: { width: size, height: size } });
    await page.setContent(`<html><body style="margin:0;background:#03060d">${svg.replace("<svg ", `<svg width="${size}" height="${size}" `)}</body></html>`);
    await page.screenshot({ path: path.join(pub, `icon-${size}.png`) });
    await page.close();
  }
  await browser.close();
})();
