const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const USER_DATA_DIR = path.join(__dirname, "temp-chrome-transceiver-test");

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
    '--remote-debugging-port=9247',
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
      const res = await fetch("http://127.0.0.1:9247/json");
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
  await sleep(3000);

  // 1. Inspect elements and visibility in DOM
  const evalResult = await sendCDP(ws, "Runtime.evaluate", {
    expression: `
      (() => {
        const voiceBtn = document.querySelector('.minimal-voice-btn');
        const inputField = document.querySelector('.minimal-input-field');
        const sendBtn = document.querySelector('.minimal-send-btn');
        const bar = document.querySelector('.minimal-command-bar');
        
        const getBox = el => el ? el.getBoundingClientRect() : null;
        const getStyles = el => el ? window.getComputedStyle(el) : null;
        
        return {
          bar: {
            exists: !!bar,
            box: getBox(bar)
          },
          voiceBtn: {
            exists: !!voiceBtn,
            box: getBox(voiceBtn),
            display: getStyles(voiceBtn)?.display,
            color: getStyles(voiceBtn)?.color,
            background: getStyles(voiceBtn)?.backgroundColor,
            width: getStyles(voiceBtn)?.width,
            height: getStyles(voiceBtn)?.height
          },
          inputField: {
            exists: !!inputField,
            box: getBox(inputField),
            placeholder: inputField?.placeholder,
            width: getStyles(inputField)?.width
          },
          sendBtn: {
            exists: !!sendBtn,
            box: getBox(sendBtn),
            display: getStyles(sendBtn)?.display,
            color: getStyles(sendBtn)?.color,
            background: getStyles(sendBtn)?.backgroundImage || getStyles(sendBtn)?.backgroundColor,
            width: getStyles(sendBtn)?.width,
            height: getStyles(sendBtn)?.height,
            disabled: sendBtn?.disabled
          }
        };
      })()
    `,
    returnByValue: true
  });

  console.log("=== TRANSCEIVER DOM INSPECTION ===");
  console.log(JSON.stringify(evalResult.result.value, null, 2));

  // 2. Capture screenshot of idle state (empty input, mic and amber button visible)
  const snap1 = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync("d:\\Freelancing\\Fusion\\docs\\verification\\final-acceptance\\transceiver_idle_verified.png", Buffer.from(snap1.data, "base64"));
  console.log("Saved idle transceiver snapshot.");

  // 3. Test typing into input
  await sendCDP(ws, "Runtime.evaluate", {
    expression: `
      (() => {
        const input = document.querySelector('.minimal-input-field');
        if (input) {
          input.value = "Status report on system memory";
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.dispatchEvent(new Event('change', { bubbles: true }));
        }
      })()
    `
  });
  await sleep(600);

  // 4. Capture screenshot of active typing state (solid glowing amber button)
  const snap2 = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync("d:\\Freelancing\\Fusion\\docs\\verification\\final-acceptance\\transceiver_typing_verified.png", Buffer.from(snap2.data, "base64"));
  console.log("Saved typing transceiver snapshot.");

  // 5. Test Mobile viewport
  await sendCDP(ws, "Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true
  });
  await sleep(1000);

  const snapMobile = await sendCDP(ws, "Page.captureScreenshot", { format: "png" });
  fs.writeFileSync("d:\\Freelancing\\Fusion\\docs\\verification\\final-acceptance\\transceiver_mobile_verified.png", Buffer.from(snapMobile.data, "base64"));
  console.log("Saved mobile transceiver snapshot.");

  ws.close();
  proc.kill();
}

main().catch(console.error);
