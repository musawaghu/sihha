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
  fs.writeFileSync("site/preview.json", await (await fetch(`${SITE}/preview.json`)).text());
  // The nav's logo, and the 180px icon for the outro, where the 64px one would blur.
  for (const name of ["logo-64.png", "apple-touch-icon.png"]) {
    const image = await fetch(`${SITE}/${name}`);
    if (!image.ok) throw new Error(`${name} — ${image.status}`);
    fs.writeFileSync(`site/${name}`, Buffer.from(await image.arrayBuffer()));
  }
  console.log(`stylesheet ${css} -> site/site.css; preview.json; logo-64.png; apple-touch-icon.png`);

  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080 });
  const html = (selector) => page.$eval(selector, (el) => el.outerHTML).catch(() => null);

  // The hero lives on the home page (About us); the demo, cohort and numbers
  // on How it works.
  await page.goto(`${SITE}/`, { waitUntil: "networkidle0" });
  const parts = {
    nav: await html(".nav"),
    heroCaption: await html(".hero .caption"),
    heroTitle: await html(".hero h1"),
    heroLede: await html(".hero .hero-lede"),
    heroTechnical: await html(".hero .hero-technical"),
    buttonPrimary: await html(".hero .button-primary"),
  };
  await page.goto(`${SITE}/#/how-it-works`, { waitUntil: "networkidle0" });
  // A hash change re-renders in place, so wait for the page rather than the load.
  await page.waitForSelector(".cohort tbody tr");
  await page.click(".cohort tbody tr"); // open Admission 01's contributors
  Object.assign(parts, {
    demoNote: await html(".demo-note"),
    demoRecord: await html(".demo-record"),
    cohortTable: await html(".cohort-table"),
    cohortDetail: await html(".cohort-detail"),
    numbers: await html(".numbers"),
    caveats: await html(".caveats"),
  });
  const missing = Object.keys(parts).filter((key) => !parts[key]);
  if (missing.length) throw new Error(`not found on the live page: ${missing.join(", ")}`);
  // The site's logo path is relative to the site; point it at the saved copy.
  const logo = /src="[^"]*logo-64\.png"/;
  if (!logo.test(parts.nav)) throw new Error("the nav's logo was not found");
  parts.nav = parts.nav.replace(logo, 'src="site/logo-64.png"');
  fs.writeFileSync("parts.json", JSON.stringify(parts, null, 2));
  console.log(`markup: ${Object.keys(parts).length} components -> parts.json`);
  await browser.close();
})();
