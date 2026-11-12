const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const USER_DATA_DIR = path.join(__dirname, "temp-chrome-core-verified");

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
    '--remote-debugging-port=9234',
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

  try {
    const res = await fetch("http://127.0.0.1:9234/json");
    const list = await res.json();
    const page = list.find(p => p.type === 'page') || list[0];
    const ws = new WebSocket(page.webSocketDebuggerUrl);

    await new Promise((resolve) => ws.addEventListener('open', resolve));

    await sendCDP(ws, "Runtime.enable");
    const evalRes = await sendCDP(ws, "Runtime.evaluate", {
      expression: "document.body.innerText"
    });
    console.log("Page innerText:", evalRes.result?.value);

    const hasCanvas = await sendCDP(ws, "Runtime.evaluate", {
      expression: "!!document.querySelector('canvas')"
    });
    console.log("Has canvas:", hasCanvas.result?.value);

    // Wait 3 seconds for Three.js animation
    await sleep(3000);

    const snap = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
    const buffer = Buffer.from(snap.data, "base64");
    fs.writeFileSync("C:\\Users\\sansk\\.gemini\\antigravity\\brain\\c0dd3a9c-bd26-4d74-baf7-49d30894adf7\\verified_core_snapshot.png", buffer);
    console.log("Updated screenshot captured, length:", buffer.length);

    ws.close();
  } catch (err) {
    console.error("Error:", err);
  } finally {
    proc.kill();
  }
}

main();

