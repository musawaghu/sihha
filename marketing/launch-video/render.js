// Render video.html frame by frame in headless Chrome.
//   node render.js stills [--vertical] 1.2 5.0 ...  -> stills[-vertical]/t-<time>.png
//   node render.js frames [--vertical]              -> frames[-vertical]/f-00000.png ... at 30 fps
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");

const FPS = 30;
const args = process.argv.slice(2);
const vertical = args.includes("--vertical");
const [mode, ...times] = args.filter((a) => a !== "--vertical");
const format = vertical ? "vertical" : "landscape";
const [width, height] = vertical ? [1080, 1920] : [1920, 1080];
const suffix = vertical ? "-vertical" : "";

(async () => {
  const parts = JSON.parse(fs.readFileSync("parts.json", "utf8"));
  const doc = JSON.parse(fs.readFileSync("site/preview.json", "utf8")).document;

  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
    args: ["--allow-file-access-from-files", "--font-render-hinting=none"],
  });
  const page = await browser.newPage();
  await page.setViewport({ width, height, deviceScaleFactor: 1 });
  page.on("pageerror", (err) => console.error("page error:", err.message));
  await page.goto("file://" + path.resolve("video.html").replace(/\\/g, "/"), { waitUntil: "networkidle0" });
  // Wait for both Plex faces, every weight used, before setup measures layout
  // and before any frame is taken.
  await page.evaluate(async () => {
    await document.fonts.ready;
    for (const f of ['400 16px "IBM Plex Sans"', '500 16px "IBM Plex Sans"', '600 16px "IBM Plex Sans"', '400 16px "IBM Plex Mono"', '500 16px "IBM Plex Mono"']) {
      await document.fonts.load(f);
    }
  });
  const fontsOk = await page.evaluate(() => document.fonts.check('600 16px "IBM Plex Sans"') && document.fonts.check('400 16px "IBM Plex Mono"'));
  if (!fontsOk) throw new Error("IBM Plex did not load");
  console.log("setup:", JSON.stringify(await page.evaluate((p, d, f) => window.setup(p, d, f), parts, doc, format)));

  const duration = await page.evaluate(() => window.DURATION);
  const shoot = async (t, file) => {
    await page.evaluate((t) => window.renderAt(t), t);
    await page.screenshot({ path: file, type: "png" });
  };

  if (mode === "stills") {
    fs.mkdirSync(`stills${suffix}`, { recursive: true });
    for (const t of times.map(Number)) await shoot(t, `stills${suffix}/t-${t.toFixed(2)}.png`);
    console.log(`stills: ${times.length}`);
  } else {
    fs.mkdirSync(`frames${suffix}`, { recursive: true });
    const total = Math.round(duration * FPS);
    for (let i = 0; i < total; i++) {
      await shoot(i / FPS, `frames${suffix}/f-${String(i).padStart(5, "0")}.png`);
      if (i % 90 === 0) console.log(`frame ${i}/${total}`);
    }
    console.log(`frames: ${total} (${duration.toFixed(3)} s)`);
  }
  await browser.close();
})();
