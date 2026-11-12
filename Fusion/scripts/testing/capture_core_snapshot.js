const puppeteer = require('puppeteer');

(async () => {
  const browser = await puppeteer.launch({
    headless: 'new',
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080 });
  
  await page.goto('http://localhost:3000', { waitUntil: 'networkidle2' });
  await new Promise(r => setTimeout(r, 2500));
  
  const destPath = 'C:/Users/sansk/.gemini/antigravity/brain/c0dd3a9c-bd26-4d74-baf7-49d30894adf7/core_verification_final.png';
  await page.screenshot({ path: destPath, fullPage: false });
  console.log('Successfully captured screenshot to', destPath);
  
  await browser.close();
})();

