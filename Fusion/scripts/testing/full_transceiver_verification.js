const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const USER_DATA_DIR = path.join(__dirname, "temp-chrome-full-test");

const outDir = path.join(__dirname, "..", "docs", "verification", "transceiver");
if (!fs.existsSync(outDir)) {
  fs.mkdirSync(outDir, { recursive: true });
}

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
    '--remote-debugging-port=9248',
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
  for (let i = 0; i < 12; i++) {
    await sleep(800);
    try {
      const res = await fetch("http://127.0.0.1:9248/json");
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
  await sendCDP(ws, "Runtime.enable");
  await sleep(2500);

  // 1. Snapshot: Idle State
  const snapIdle = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(outDir, "transceiver_idle.png"), Buffer.from(snapIdle.data, "base64"));
  console.log("1. Captured idle state snapshot.");

  // 2. Type text using React native value setter
  const typeResult = await sendCDP(ws, "Runtime.evaluate", {
    expression: `
      (() => {
        const input = document.querySelector('.minimal-input-field');
        if (!input) return { error: 'input not found' };
        
        const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        setter.call(input, "Report system diagnostic overview");
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));

        const sendBtn = document.querySelector('.minimal-send-btn');
        return {
          inputValue: input.value,
          sendBtnDisabled: sendBtn ? sendBtn.disabled : null,
          sendBtnBg: window.getComputedStyle(sendBtn).backgroundImage || window.getComputedStyle(sendBtn).backgroundColor
        };
      })()
    `,
    returnByValue: true
  });
  console.log("2. Typed text into input:", typeResult.result.value);
  await sleep(800);

  // 3. Snapshot: Active Typing State (Solid vibrant amber button with Send ->)
  const snapTyping = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(outDir, "transceiver_typing_active.png"), Buffer.from(snapTyping.data, "base64"));
  console.log("3. Captured active typing state snapshot.");

  // 4. Submit the form via send button click
  console.log("4. Submitting command to backend agent...");
  await sendCDP(ws, "Runtime.evaluate", {
    expression: `
      (() => {
        const sendBtn = document.querySelector('.minimal-send-btn');
        if (sendBtn) {
          sendBtn.click();
        }
      })()
    `
  });

  // Wait for backend response to return and render
  await sleep(2500);

  // 5. Inspect response card and assistant state
  const responseCheck = await sendCDP(ws, "Runtime.evaluate", {
    expression: `
      (() => {
        const respCard = document.querySelector('.minimal-response-card');
        const respBody = document.querySelector('.minimal-response-body');
        return {
          hasResponseCard: !!respCard,
          responseText: respBody ? respBody.textContent : null
        };
      })()
    `,
    returnByValue: true
  });
  console.log("5. Assistant Response Card:", responseCheck.result.value);

  const snapResponse = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(outDir, "transceiver_response_card.png"), Buffer.from(snapResponse.data, "base64"));
  console.log("Captured response card snapshot.");

  // 6. Mobile Viewport Check
  await sendCDP(ws, "Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true
  });
  await sleep(1000);

  const snapMobile = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(outDir, "transceiver_mobile.png"), Buffer.from(snapMobile.data, "base64"));
  console.log("6. Captured mobile viewport snapshot.");

  ws.close();
  proc.kill();
}

main().catch(console.error);

