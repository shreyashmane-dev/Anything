const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const USER_DATA_DIR = path.join(__dirname, "temp-chrome-console-audit");

async function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

function sendCDP(ws, method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = Math.floor(Math.random() * 1000000);
    const handler = (event) => {
      const data = JSON.parse(event.data);
      if (data.id === id) {
        ws.removeEventListener('message', handler);
        if (data.error) reject(data.error);
        else resolve(data.result);
      }
    };
    ws.addEventListener('message', handler);
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function main() {
  const args = [
    '--headless=new',
    '--remote-debugging-port=9244',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--window-size=1440,900',
    `--user-data-dir=${USER_DATA_DIR}`,
    'http://localhost:3000'
  ];

  const proc = spawn(CHROME_PATH, args);
  await sleep(2500);

  const consoleLogs = [];
  const networkErrors = [];

  try {
    const res = await fetch("http://127.0.0.1:9244/json");
    const list = await res.json();
    const page = list.find(p => p.type === 'page') || list[0];
    const ws = new WebSocket(page.webSocketDebuggerUrl);

    await new Promise((resolve) => ws.addEventListener('open', resolve));

    ws.addEventListener('message', (event) => {
      const data = JSON.parse(event.data);
      if (data.method === 'Console.messageAdded') {
        consoleLogs.push(data.params.message);
      }
      if (data.method === 'Network.responseReceived') {
        const status = data.params.response.status;
        if (status >= 400) {
          networkErrors.push({
            url: data.params.response.url,
            status: status
          });
        }
      }
    });

    await sendCDP(ws, "Console.enable");
    await sendCDP(ws, "Network.enable");
    await sendCDP(ws, "Page.enable");

    await sleep(3000); // Let the application run and poll endpoints

    console.log("=== BROWSER CONSOLE MESSAGES ===");
    console.log("Total console messages:", consoleLogs.length);
    consoleLogs.forEach(m => console.log(`[${m.level}] ${m.text}`));

    console.log("=== NETWORK ERRORS (HTTP >= 400) ===");
    console.log("Total failed requests:", networkErrors.length);
    networkErrors.forEach(e => console.log(`FAILED ${e.status}: ${e.url}`));

    // Test clicking core
    await sendCDP(ws, "Runtime.evaluate", {
      expression: "window.dispatchEvent(new CustomEvent('fusion:toggle-mic'))"
    });
    await sleep(1000);

    const snap = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
    const buffer = Buffer.from(snap.data, "base64");
    fs.writeFileSync("d:\\Freelancing\\Fusion\\docs\\verification\\final-acceptance\\console_audit_snapshot.png", buffer);
    console.log("Wrote audit screenshot to docs/verification/final-acceptance/console_audit_snapshot.png");

    ws.close();
  } catch (err) {
    console.error("Audit error:", err);
  } finally {
    proc.kill();
  }
}

main();

