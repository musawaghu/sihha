// Pull everything the video reuses from the live site: its compiled stylesheet,
// the public demo data, and the real rendered markup of each component. The
// video animates the site's own DOM and CSS instead of a redraw.
const fs = require("fs");
const puppeteer = require("puppeteer-core");

const SITE = process.env.SITE_URL || "https://sihha-sooty.vercel.app";
const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";

(async () => {
  // The stylesheet's filename changes with every deploy, so save it under a
  // stable name that video.html can link to.
  fs.mkdirSync("site", { recursive: true });
  const index = await (await fetch(`${SITE}/`)).text();
  const css = index.match(/assets\/index-[^"]+\.css/)[0];
  fs.writeFileSync("site/site.css", await (await fetch(`${SITE}/${css}`)).text());
  for (const name of ["preview.json", "cohort.json"]) {
    fs.writeFileSync(`site/${name}`, await (await fetch(`${SITE}/${name}`)).text());
  }
  console.log(`stylesheet ${css} -> site/site.css; preview.json, cohort.json`);

  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080 });
  await page.goto(`${SITE}/`, { waitUntil: "networkidle0" });
  await page.click(".cohort tbody tr"); // open Admission 01's contributors

  const parts = await page.evaluate(() => {
    const html = (selector) => document.querySelector(selector)?.outerHTML ?? null;
    return {
      nav: html(".nav"),
      heroCaption: html(".hero .caption"),
      heroTitle: html(".hero h1"),
      heroLede: html(".hero .hero-lede"),
      heroTechnical: html(".hero .hero-technical"),
      demoNote: html(".demo-note"),
      demoRecord: html(".demo-record"),
      cohortTable: html(".cohort-table"),
      cohortDetail: html(".cohort-detail"),
      numbers: html(".numbers"),
      caveats: html(".caveats"),
      buttonPrimary: html(".hero .button-primary"),
    };
  });
  const missing = Object.keys(parts).filter((key) => !parts[key]);
  if (missing.length) throw new Error(`not found on the live page: ${missing.join(", ")}`);
  fs.writeFileSync("parts.json", JSON.stringify(parts, null, 2));
  console.log(`markup: ${Object.keys(parts).length} components -> parts.json`);
  await browser.close();
})();
