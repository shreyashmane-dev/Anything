const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const USER_DATA_DIR = path.join(__dirname, "temp-chrome-idle-test");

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
    '--remote-debugging-port=9246',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--window-size=1440,900',
    `--user-data-dir=${USER_DATA_DIR}`,
    'http://localhost:3000'
  ];

  const proc = spawn(CHROME_PATH, args);
  
  let page = null;
  for (let i = 0; i < 10; i++) {
    await sleep(800);
    try {
      const res = await fetch("http://127.0.0.1:9246/json");
      const list = await res.json();
      page = list.find(p => p.type === 'page') || list[0];
      if (page && page.webSocketDebuggerUrl) break;
    } catch {}
  }

  if (!page) {
    console.error("Could not connect to Chrome");
    proc.kill();
    return;
  }

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(resolve => ws.addEventListener('open', resolve));

  await sendCDP(ws, "Page.enable");
  await sleep(3000);

  const snap = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync("d:\\Freelancing\\Fusion\\docs\\verification\\final-acceptance\\idle_core_snapshot.png", Buffer.from(snap.data, "base64"));
  console.log("Idle snapshot successfully saved.");
  ws.close();
  proc.kill();
}

main();

