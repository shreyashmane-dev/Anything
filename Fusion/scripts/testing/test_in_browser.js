const fs = require("fs");
const { spawn } = require("child_process");

async function run() {
  console.log("1. Spawning Chrome in headless mode with remote debugging...");
  const chromeProc = spawn(
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    [
      "--headless=new",
      "--remote-debugging-port=9222",
      "--remote-debugging-address=127.0.0.1",
      "--window-size=1920,1080",
      "--user-data-dir=C:\\Users\\sansk\\.fusion_cdp_profile_v4",
      "http://localhost:3000",
    ],
    { stdio: "ignore" }
  );

  // Wait 3s for Chrome to initialize
  await new Promise((r) => setTimeout(r, 3000));

  console.log("2. Fetching Chrome targets from http://127.0.0.1:9222/json...");
  let targets = [];
  for (let i = 0; i < 8; i++) {
    try {
      const res = await fetch("http://127.0.0.1:9222/json");
      targets = await res.json();
      if (targets.length > 0) break;
    } catch (e) {
      await new Promise((r) => setTimeout(r, 1000));
    }
  }

  const pageTarget = targets.find((t) => t.type === "page") || targets[0];
  if (!pageTarget) {
    console.error("No page target found!");
    chromeProc.kill();
    return;
  }

  console.log("Connected to page:", pageTarget.url);
  const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);

  ws.onopen = () => {
    ws.send(JSON.stringify({ id: 1, method: "Runtime.enable" }));
    ws.send(JSON.stringify({ id: 2, method: "Page.enable" }));
    ws.send(
      JSON.stringify({
        id: 3,
        method: "Emulation.setDeviceMetricsOverride",
        params: { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false },
      })
    );

    // Wait 5s for WebGL Three.js to render
    setTimeout(() => {
      console.log("3. Capturing Collapsed Reference Interface screenshot...");
      ws.send(JSON.stringify({ id: 10, method: "Page.captureScreenshot", params: { format: "png" } }));
    }, 5000);
  };

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);

    if (msg.id === 10 && msg.result?.data) {
      console.log("Saving collapsed screenshot...");
      const buf = Buffer.from(msg.result.data, "base64");
      fs.writeFileSync("D:/Freelancing/Fusion/verified_interface3_collapsed.png", buf);
      fs.writeFileSync(
        "C:/Users/sansk/.gemini/antigravity/brain/c0dd3a9c-bd26-4d74-baf7-49d30894adf7/verified_interface3_collapsed.png",
        buf
      );

      // Trigger click on .rail-toggle-pill to open sidebar
      console.log("4. Triggering click on rail-toggle-pill...");
      ws.send(
        JSON.stringify({
          id: 20,
          method: "Runtime.evaluate",
          params: {
            expression: `document.querySelector('.rail-toggle-pill')?.click();`,
          },
        })
      );

      // Wait 1.2s for slide transition, then capture Expanded Screenshot
      setTimeout(() => {
        console.log("5. Capturing Expanded Sidebar screenshot...");
        ws.send(JSON.stringify({ id: 30, method: "Page.captureScreenshot", params: { format: "png" } }));
      }, 1200);
    }

    if (msg.id === 30 && msg.result?.data) {
      console.log("Saving expanded screenshot...");
      const buf = Buffer.from(msg.result.data, "base64");
      fs.writeFileSync("D:/Freelancing/Fusion/verified_interface3_expanded.png", buf);
      fs.writeFileSync(
        "C:/Users/sansk/.gemini/antigravity/brain/c0dd3a9c-bd26-4d74-baf7-49d30894adf7/verified_interface3_expanded.png",
        buf
      );

      console.log("All screenshots captured successfully!");
      ws.close();
      chromeProc.kill();
      process.exit(0);
    }
  };

  ws.onerror = (err) => {
    console.error("WebSocket error:", err);
    chromeProc.kill();
  };
}

run();
