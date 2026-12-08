// Practice exam check: answer every question through the page like a student would, then check the marking.
// Run: node tests/exam.cjs [screenshot-dir]   (no app needed; it opens tests/fixtures/practice-exam.html)
const { chromium, devices } = require("playwright");
const assert = require("assert");
const path = require("path");
const { pathToFileURL } = require("url");

const url = pathToFileURL(path.join(__dirname, "fixtures", "practice-exam.html")).href;
const shots = process.argv[2];
const SHOT = new Set(["M2", "E1", "E4", "E5", "P1", "P4", "L2", "L4"]);
// typed the way people do: either order, pi, a fraction, a thousands comma, a unit, a decimal comma, a percent
const TYPED = { M2: ["2", "5"], M3: ["pi"], E1: ["36/7"], E3: ["1,000"], P2: ["40.8 m"], P3: ["2,48"], L2: ["0.80", "67%", "0.73"] };
const ESSAYS = {
  M5: "The partial sums overshoot near each jump by about 9% of the jump. More terms squeeze the ringing closer to the jump, but it does not go away. The convergence is not uniform: continuous partial sums can't converge uniformly to a discontinuous function. It still converges pointwise, to the midpoint of the jump.",
  P5: "Its speed decreases, since v = sqrt(GM/r). The period increases (Kepler's third law). The total energy increases, it becomes less negative, so the engines must do work.",
  L5: "The training set is used to fit the model's parameters. The validation set is used to tune hyperparameters and choose between models. The test set gives an unbiased estimate on unseen data. Tuning on the test set overfits to it, so the score is optimistic.",
};

async function open(browser, ctx) {
  const page = await (await browser.newContext(ctx)).newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => m.type() === "error" && errors.push(m.text()));
  await page.goto(url);
  return { page, errors };
}

async function answer(page, q) {
  const pick = i => page.locator(".opt").nth(i).click();
  const selects = page.locator("#answer select");
  switch (q.type) {
    case "mc": return pick(q.answer);
    case "multi": for (const i of q.answers) await pick(i); return;
    case "blanks": for (const [i, v] of TYPED[q.id].entries()) await page.locator("#answer input").nth(i).fill(v); return;
    case "table": case "match": for (const [i, v] of q.answers.entries()) await selects.nth(i).selectOption(String(v)); return;
    case "slider":
      await page.focus("#pot");
      await page.keyboard.press("Home");
      for (let i = 0; i < 40; i++) await page.keyboard.press("ArrowRight");  // 1.0 -> 5.0 kΩ
      assert.strictEqual(await page.textContent("#reading"), "5.00 V");
      return;
    case "order":
      for (const [pos, item] of q.items.entries()) {
        while ((await page.locator("ol.order li span").allTextContents()).indexOf(item) > pos)
          await page.click(`button[aria-label="Move up: ${item}"]`);
      }
      return;
    case "essay": return page.fill("#essay", ESSAYS[q.id]);
  }
}

(async () => {
  const browser = await chromium.launch();
  const laptop = { viewport: { width: 1366, height: 860 } };
  try {
    // 1. Every answer right, with a reload part way through.
    const { page, errors } = await open(browser, laptop);
    await page.click("#start");
    assert.match(await page.textContent("#timer"), /^(59|60):\d\d$/);
    const qs = await page.evaluate(() => JSON.parse(JSON.stringify(examApi.QUESTIONS)));
    assert.strictEqual(qs.length, 20);
    assert.deepStrictEqual(new Set(qs.map(q => q.type)).size, 8, "all eight question types");
    for (const [i, q] of qs.entries()) {
      if (shots && SHOT.has(q.id)) await page.screenshot({ path: path.join(shots, `exam-${q.id}.png`), fullPage: true });
      await answer(page, q);
      if (i === 2) {  // answers, place and timer survive a reload
        await page.reload();
        assert.strictEqual(await page.textContent("#progress"), "Answered 3 of 20");
        assert.strictEqual(await page.inputValue("#answer input"), "pi");
      }
      await page.click("#next");  // the last one is "Review & submit"
    }
    await page.click("#doSubmit");
    assert.strictEqual(await page.textContent("#total"), "64 / 64");
    assert.strictEqual(await page.locator(".rq.full").count(), 20);
    if (shots) await page.screenshot({ path: path.join(shots, "exam-results.png") });
    console.log("ok: all 20 answered through the page, reload kept them, marked 64 / 64");

    // 2. Partial marks, flag, the submit warning, time running out, and ticking an essay point by hand.
    await page.click("#retake");
    await page.click("#start");
    await page.locator(".opt").nth(0).click();          // M1 wrong
    await page.click('.pal[data-i="3"]');               // M4: two of the three right ones
    await page.locator(".opt").nth(0).click();
    await page.locator(".opt").nth(2).click();
    await page.click("#flag");
    assert.strictEqual(await page.locator(".pal.flagged").count(), 1);
    await page.click('.pal[data-i="19"]');              // L5: an essay that hits none of the marking points
    await page.fill("#essay", "Splitting the data is good practice.");
    await page.click("#submitTop");
    assert.match(await page.textContent("#confirmText"), /17 unanswered and 1 flagged question\./);
    await page.click("#keepGoing");
    await page.evaluate(() => {  // the clock runs out while the page is closed
      const s = JSON.parse(localStorage.getItem("practice-exam-v1"));
      localStorage.setItem("practice-exam-v1", JSON.stringify({ ...s, endsAt: Date.now() - 1000 }));
    });
    await page.reload();
    assert.match(await page.textContent("#main h2"), /time ran out/);
    assert.strictEqual(await page.textContent("#total"), "2 / 64");
    assert.strictEqual(await page.textContent("#r-M4 .pts"), "2 / 3");
    assert.strictEqual(await page.getAttribute("#r-M1", "class"), "rq zero");
    assert.strictEqual(await page.textContent("#r-L5 .pts"), "0 / 5");
    assert(await page.locator("#r-P5 .rubric input").first().isDisabled(), "a blank essay can't be ticked");
    await page.locator("#r-L5 .rubric input").first().check();
    assert.strictEqual(await page.textContent("#total"), "3.3 / 64");
    assert.deepStrictEqual(errors, [], "no page errors");
    console.log("ok: partial marks 2 / 64, flag + warning, time-up submit, hand-ticked essay point -> 3.3 / 64");

    // 3. Dark mode and a phone: every question fits the screen width.
    const dark = await open(browser, { ...laptop, colorScheme: "dark" });
    await dark.page.click("#start");
    await dark.page.click('.pal[data-i="5"]');
    if (shots) await dark.page.screenshot({ path: path.join(shots, "exam-E1-dark.png"), fullPage: true });
    const phone = await open(browser, devices["iPhone 13"]);
    await phone.page.click("#start");
    for (const q of qs) {
      const [w, vw] = await phone.page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
      assert(w <= vw, `${q.id} is wider than the phone (${w} > ${vw})`);
      if (shots && q.id === "E5") await phone.page.screenshot({ path: path.join(shots, "exam-E5-phone.png"), fullPage: true });
      if (q !== qs.at(-1)) await phone.page.click("#next");
    }
    assert.deepStrictEqual([...dark.errors, ...phone.errors], [], "no page errors");
    console.log("ok: dark mode renders, all 20 questions fit an iPhone 13 screen");
  } finally { await browser.close(); }
})().catch(e => { console.error("FAIL", e.message); process.exit(1); });
