// Usage: NODE_PATH=$(npm root -g) node extract_canara-robeco.js <home_page.html> <out_raw.json>
// Scheme list = fund-details links (with amfiCode) on the allowed host's home page; for each, render the page
// (chromium) and read the "Fund Managers" block (names + "DD Mon YYYY - Present").
const { chromium } = require('playwright'); const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const re = /href="(\/mutual-funds\/[^"]*direct-growth\/fund-details\?amfiCode=\d+)"[^>]*>([^<]*)/g;
const seen = new Map(); let m;
while ((m = re.exec(html))) { if (!seen.has(m[1])) seen.set(m[1], m[2].trim()); }
(async () => {
  const b = await chromium.launch(); const out = [];
  for (const [href, name] of seen) {
    const p = await b.newPage();
    try {
      await p.goto('https://www.canararobeco.com' + href, { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
      await p.waitForTimeout(2500);
      await p.locator('text=Fund Managers').first().click({ timeout: 8000 }).catch(() => {});
      await p.waitForTimeout(1200);
      const t = await p.innerText('body');
      const i = t.indexOf('Fund Managers'), j = t.indexOf('Investment Objective', i);
      const title = (t.match(/CANARA ROBECO\n(.*)\nSelect Plan/) || [])[1] || null;
      out.push({ listed_name: name, href, title, block: i >= 0 ? t.slice(i, j > i ? j : i + 600) : null,
                 aum_line: (t.match(/AUM\n.*\nAs of ([^\n]*)/) || [])[1] || null });
    } finally { await p.close(); }
    await new Promise(r => setTimeout(r, 2000));
  }
  fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1)); await b.close();
})();
