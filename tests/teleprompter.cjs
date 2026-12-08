// Phone teleprompter check: answers-only low-glare view that follows your voice through the answer.
// Run while the app is running:  node tests/teleprompter.cjs [http://127.0.0.1:8765] [screenshot-dir]
// Feeds the page a real answer and the words actually said while reading it (as live "Me" speech).
const { chromium, devices } = require("playwright");
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const { Follower, norm } = require("../static/follow.js");

const ANSWER = `**So I'd label at two levels, what the student wrote and which misconception it shows, and I'd have the math specialists double-label everything.**

- The labels are a verbatim transcription of each crop with mistakes kept, then misconception codes from that lesson's pack with the evidence for each one, or an abstain when nothing fits. Tying codes to a pack keeps the labels consistent across specialists.
- The process is that two specialists label each submission independently in Label Studio, and a third one resolves disagreements. I'd start with about 1,000 consented submissions, plus 300 worksheets where specialists plant known mistakes.
- To coordinate the team, I'd run a short calibration round first on a shared batch, so we agree on code definitions before scaling. Then I'd track agreement every week and add flagged cases to the set.
- I'd keep a golden set that never goes into training, because it's what we measure launch gates against.`;
// An answer fits the phone's screen whenever it can (U8), so following your voice is checked on one too long to fit
const LONG_ANSWER = ANSWER + `
- For quality I'd sample ten percent of every batch for a second review, and I'd look at the disagreement rate by code, because a code that people keep disagreeing on usually means the definition is unclear rather than the labelers being careless.
- On tooling, I'd keep the setup simple at first, with Label Studio and a shared spreadsheet of code definitions and examples, and only build something custom once we know which parts of the workflow actually slow people down.
- For the timeline, I'd plan about two weeks for the pilot batch and calibration, then four to six weeks for the full set, depending on how many specialists we can get and how long each submission takes to label.
- I'd also keep a log of every change to the code definitions, so when we retrain we know which labels were made under which version, and we can relabel the affected items if a definition changed a lot.
- If the budget is tight, I'd prioritize double-labeling the hardest lessons first, since that's where the model is weakest, and single-label the easier ones with spot checks instead.
- And finally I'd share a short weekly summary with the team, with agreement numbers, open questions about definitions, and examples of tricky cases, so everyone stays aligned without a lot of meetings.`;
const SAID = `So I labeled I label it at two levels, what the student wrote and which misconception it shows. And I have the math specialist double label everything. But The labels are a verbatim transcription of its crap with with mistakes kept then misconception codes from that lessons pack with the evidence of for each one as an abs... Or an abstain when nothing fits, trying to codes tying codes to a pack keeps the levels consistent across specialist. So the process is that two specialists label its submission independently. In Label Studio or something like that. And the third one resolved this agreement. So I start with about 1,000 consented submissions plus 300 worksheets for specialist plus non... Plat down mistakes.`.split(/\s+/);

const lum = rgb => {
  const m = rgb.match(/[\d.]+/g).map(Number);
  if (m.length === 4 && m[3] === 0) return 0;
  const c = m.slice(0, 3).map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};

async function answer(page, id, md) {
  await page.evaluate(([id, md]) => {
    handle({ type: "answer_start", answer: { id, question: "How would you label this dataset?", turn_id: null, created: 0, provider: "claude", model: "test", manual: false, latency_ms: 900 } });
    handle({ type: "answer_delta", id, text: md });
    handle({ type: "answer_done", id, latency_ms: 900 });
  }, [id, md]);
}
const say = (page, turnId, words) => page.evaluate(([id, text]) =>
  handle({ type: "turn", turn: { id, speaker: "me", final: "", interim: text, closed: false, started: 0 } }), [turnId, words.join(" ")]);
const state = page => page.evaluate(() => {
  const box = document.querySelector("#answers"), words = [...document.querySelectorAll(".answer.latest .w")];
  const now = words.findIndex(w => w.classList.contains("now"));
  const nowTop = now >= 0 ? words[now].getBoundingClientRect().top - box.getBoundingClientRect().top : null;
  return { scroll: box.scrollTop, height: box.clientHeight, now, nowTop, read: words.filter(w => w.classList.contains("read")).length, total: words.length };
});
// Visible elements with a light background (what would glow in your glasses).
const litBackgrounds = async page => (await page.evaluate(() => [...document.querySelectorAll("body, body *")]
  .filter(el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el); return cs.display !== "none" && cs.visibility !== "hidden" && r.width > 0 && r.height > 0; })
  .map(el => [el.tagName + (el.id ? "#" + el.id : "") + (typeof el.className === "string" && el.className ? "." + el.className.split(" ").join(".") : ""), getComputedStyle(el).backgroundColor])))
  .filter(([, bg]) => lum(bg) > 0.05);
const expectedPos = words => { const f = new Follower(LONG_ANSWER.replace(/\*\*/g, "").replace(/^\s*-\s+/gm, "").split(/\s+/).filter(w => norm(w))); words.forEach(w => f.feed(w)); return f.pos; };

(async () => {
  const local = process.argv[2] || "http://127.0.0.1:8765";
  const shots = process.argv[3];
  const browser = await chromium.launch();
  const results = [];
  const ok = (row, cond, detail) => { results.push(`${cond ? "PASS" : "FAIL"} ${row} ${detail}`); };
  try {
    const pcPage = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    await pcPage.goto(local);
    const { url } = await (await pcPage.request.get(`${local}/api/phone`)).json();
    const js = await pcPage.request.get(`${local}/static/follow.js`);

    // ---- phone: layout, glare, following
    const phoneCtx = await browser.newContext({ ...devices["iPhone 13"] });
    const phone = await phoneCtx.newPage();
    await phone.goto(url);
    await phone.waitForFunction(() => typeof handle === "function" && document.querySelector("#status").textContent !== "");
    const phoneJs = await phone.request.get(new URL("/static/follow.js", url).href);
    ok("D1", js.status() === 200 && phoneJs.status() === 200, `follow.js PC ${js.status()} phone ${phoneJs.status()}`);

    await answer(phone, "tp1", LONG_ANSWER);
    const layout = await phone.evaluate(() => {
      const vis = el => { const r = el.getBoundingClientRect(); return getComputedStyle(el).display !== "none" && r.width > 0 && r.height > 0; };
      const col = document.querySelector(".answers-col").getBoundingClientRect();
      return { transcript: vis(document.querySelector("#transcript")), answersShare: col.height / innerHeight };
    });
    ok("F1", !layout.transcript && layout.answersShare >= 0.75, `transcript visible=${layout.transcript} answers=${Math.round(layout.answersShare * 100)}% of screen`);

    const colors = await phone.evaluate(() => {
      const bright = [];
      for (const el of document.querySelectorAll("body, body *")) {
        const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
        if (cs.display === "none" || cs.visibility === "hidden" || r.width === 0 || r.height === 0) continue;
        bright.push([el.tagName + (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string" ? "." + el.className.split(" ").join(".") : ""), cs.backgroundColor]);
      }
      const w = document.querySelector(".answer.latest .w:not(.read):not(.now)") || document.querySelector(".answer.latest .body");
      return { body: getComputedStyle(document.body).backgroundColor, bgs: bright, text: getComputedStyle(w).color };
    });
    const lit = colors.bgs.filter(([, bg]) => lum(bg) > 0.05);
    ok("U1", lum(colors.body) === 0 && lit.length === 0, `body ${colors.body}; light backgrounds: ${JSON.stringify(lit.slice(0, 4))}`);
    const tl = lum(colors.text), contrast = (tl + 0.05) / 0.05;
    ok("U2", tl <= 0.30 && contrast >= 4.5, `unread text ${colors.text} luminance ${tl.toFixed(3)} contrast ${contrast.toFixed(1)}:1`);

    // F6/U5/U6: Record works from the phone (requests intercepted: nothing really records) and stays dark
    let started = 0, stopped = 0;
    await phone.route("**/api/start", r => { started++; r.fulfill({ json: { ok: true } }); });
    await phone.route("**/api/stop", r => { stopped++; r.fulfill({ json: { ok: true, saved: null } }); });
    const recShown = await phone.evaluate(() => { const b = document.querySelector("#recBtn"), r = b.getBoundingClientRect(); return getComputedStyle(b).display !== "none" && r.width > 0; });
    const share = await phone.evaluate(() => document.querySelector(".answers-col").getBoundingClientRect().height / innerHeight);
    await phone.click("#recBtn");
    await phone.evaluate(() => handle({ type: "status", state: "recording", message: "", started_at: Date.now() / 1000, demo: false }));
    const recLabel = await phone.textContent("#recLabel");
    const litRecording = await litBackgrounds(phone);
    if (shots) await phone.screenshot({ path: path.join(shots, "phone-recording.png") });
    await phone.click("#recBtn");
    await phone.evaluate(() => handle({ type: "status", state: "idle", message: "", started_at: null, demo: false }));
    await phone.unroute("**/api/start"); await phone.unroute("**/api/stop");
    ok("F6", recShown && started === 1 && recLabel === "Stop" && stopped === 1, `shown=${recShown} start requests=${started} label while recording="${recLabel}" stop requests=${stopped}`);
    ok("U5", litRecording.length === 0, `light backgrounds while recording: ${JSON.stringify(litRecording.slice(0, 4))}`);
    ok("U6", share >= 0.75, `answers ${Math.round(share * 100)}% of screen with Record in the header`);

    // F2: read along: position marked, kept in the upper part of the window while scrolling
    const part = SAID.slice(0, 95);
    for (let i = 3; i <= part.length; i += 3) await say(phone, 900, part.slice(0, i));
    await phone.waitForTimeout(900);
    const s2 = await state(phone), want = expectedPos(part);
    ok("F2", Math.abs(s2.now - want) <= 1 && s2.read >= want - 1 && s2.scroll > 0 && s2.nowTop >= 0 && s2.nowTop <= s2.height * 0.5,
      `now=${s2.now} expected ${want} read=${s2.read} scroll=${s2.scroll} nowTop=${Math.round(s2.nowTop)}/${s2.height}`);
    if (shots) await phone.screenshot({ path: path.join(shots, "teleprompter-phone.png") });

    // F4: touch pauses following; Follow button off stops it, on resumes
    const before = s2.scroll;
    await phone.dispatchEvent("#answers", "touchstart");
    for (let i = part.length + 3; i <= part.length + 24; i += 3) await say(phone, 900, SAID.slice(0, i));
    await phone.waitForTimeout(600);
    const paused = (await state(phone)).scroll;
    await phone.click("#followBtn");
    const pressedOff = await phone.getAttribute("#followBtn", "aria-pressed");
    await phone.waitForTimeout(4500);  // touch pause over, but Follow is off
    for (let i = part.length + 27; i <= SAID.length; i += 3) await say(phone, 900, SAID.slice(0, i));
    await phone.waitForTimeout(600);
    const offScroll = (await state(phone)).scroll;
    await phone.click("#followBtn");
    await phone.waitForTimeout(900);
    const onScroll = (await state(phone)).scroll;
    ok("F4", paused === before && pressedOff === "false" && offScroll === paused && onScroll > offScroll,
      `touch-paused ${before}->${paused}, follow off (aria-pressed=${pressedOff}) ${offScroll}, back on ${onScroll}`);

    // F5: a new answer starts at its top and ignores what was said before it
    await say(phone, 901, ["So", "the", "submission", "ID"]);
    await answer(phone, "tp2", "**So the submission ID is the idempotency key, and I'd enforce it at the write.**\n\n- Worker claims job first, conditional write on submission ID");
    const s5a = await state(phone);
    await say(phone, 901, ["So", "the", "submission", "ID", "So", "the", "submission", "ID", "is", "the"]);
    const s5b = await state(phone);
    ok("F5", s5a.scroll === 0 && s5a.read === 0 && s5b.read === 6, `on arrival scroll=${s5a.scroll} read=${s5a.read}; after 6 new words read=${s5b.read}`);

    // H2: answer text is never parsed as HTML by the word marking
    await answer(phone, "tp3", "Use <img src=x onerror=window.__pwned=1> literally");
    const pwned = await phone.evaluate(() => [window.__pwned === 1, document.querySelectorAll(".answer.latest .body img").length]);
    ok("H2", !pwned[0] && pwned[1] === 0, `script ran=${pwned[0]} img elements=${pwned[1]}`);

    // F3: talking off-script keeps scrolling at your pace; silence holds still
    const clockCtx = await browser.newContext({ ...devices["iPhone 13"] });
    const cp = await clockCtx.newPage();
    await cp.clock.install();
    await cp.goto(url);
    await cp.waitForFunction(() => typeof handle === "function");
    await answer(cp, "tp4", LONG_ANSWER);
    await cp.clock.runFor(100);  // one frame: it sizes the answer to the screen
    await say(cp, 949, part);  // read along first, so your place sits on the reading line
    await cp.waitForTimeout(1000);
    const reading = (await state(cp)).scroll;
    const filler = "well you know honestly it really depends on the team and how much time we have for it".split(" ");
    for (let i = 1; i <= filler.length; i++) { await say(cp, 950, filler.slice(0, i)); await cp.clock.runFor(400); }
    const crept = (await state(cp)).scroll;
    await cp.clock.runFor(4000);
    const held = (await state(cp)).scroll;
    ok("F3", reading > 0 && crept > reading && held === crept,
      `at reading line ${reading}, after talking off-script ${crept}, after 4 s silence ${held}`);

    // U4: reduced motion jumps straight to the spot (no smooth animation)
    const rmCtx = await browser.newContext({ ...devices["iPhone 13"], reducedMotion: "reduce" });
    const rm = await rmCtx.newPage();
    await rm.goto(url);
    await rm.waitForFunction(() => typeof handle === "function");
    await answer(rm, "tp5", LONG_ANSWER);
    await say(rm, 960, part);
    const r1 = (await state(rm)).scroll;
    await rm.waitForTimeout(500);
    const r2 = (await state(rm)).scroll;
    ok("U4", r1 > 0 && r1 === r2, `scroll right away ${r1}, 0.5 s later ${r2}`);

    // C1: a coding answer fits a small phone (long lines wrap, nothing wider than the screen) and the code
    // isn't part of the read-along; C2: on the computer, Copy code copies just the code
    const CODE = "def longest_subarray(nums: list[int], k: int) -> int:\n    left = total = best = 0\n    for right, x in enumerate(nums):\n        total += x\n        while total > k:  # shrink until the window fits the budget again, one element at a time\n            total -= nums[left]\n            left += 1\n        best = max(best, right - left + 1)\n    return best";
    const CODE_ANSWER = `**Sliding window: grow the right end, and shrink the left end while the sum is over k.**\n\n\`\`\`python\n${CODE}\n\`\`\`\n\nO(n) time, O(1) extra space.`;
    const small = await (await browser.newContext({ viewport: { width: 320, height: 640 }, isMobile: true, hasTouch: true })).newPage();
    await small.goto(url);
    await small.waitForFunction(() => typeof handle === "function");
    await answer(small, "tp7", CODE_ANSWER);
    const fit = await small.evaluate(() => ({
      page: document.documentElement.scrollWidth - innerWidth,
      answers: (b => b.scrollWidth - b.clientWidth)(document.querySelector("#answers")),
      codeWords: document.querySelectorAll(".answer.latest pre .w").length,
      words: document.querySelectorAll(".answer.latest .w").length,
    }));
    ok("C1", fit.page <= 0 && fit.answers <= 0 && fit.codeWords === 0 && fit.words > 0,
      `wider than the screen by ${fit.page}px (page) ${fit.answers}px (answers); words to read ${fit.words}, of them in code ${fit.codeWords}`);
    const copyCtx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
    await copyCtx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: local });
    const cpc = await copyCtx.newPage();
    await cpc.goto(local);
    await cpc.waitForFunction(() => typeof handle === "function");
    await answer(cpc, "tp8", CODE_ANSWER);
    await cpc.click(".answer.latest [data-copy-code]");
    const copied = (await cpc.evaluate(() => navigator.clipboard.readText())).replace(/\r\n/g, "\n");
    const lang = await cpc.textContent(".answer.latest .code-head span");
    const pcCode = await cpc.evaluate(() => { const pre = document.querySelector(".answer.latest pre"), l = pre.querySelector("[data-l]");
      return { ws: getComputedStyle(pre).whiteSpace, nl: getComputedStyle(l, "::after").content }; });  // the paragraph is the phone's
    ok("C2", copied === CODE && lang === "python" && pcCode.ws === "pre" && pcCode.nl === "none",
      `language "${lang}"; clipboard ${copied === CODE ? "is exactly the code" : JSON.stringify(copied.slice(0, 60))}; computer shows it as code (${pcCode.ws}, no ↵: ${pcCode.nl})`);

    // U7: text is sized from the screen, so a small phone shows the same layout as a big one, and a double tap
    // doesn't zoom the page in; F7: the phone keeps its own A−/A+ size, apart from the computer's
    const wide = await (await browser.newContext({ viewport: { width: 412, height: 915 }, isMobile: true, hasTouch: true })).newPage();
    await wide.goto(url);
    await wide.waitForFunction(() => typeof handle === "function");
    await answer(wide, "tp9", CODE_ANSWER);
    const size = p => p.evaluate(() => ({ px: parseFloat(getComputedStyle(document.body).fontSize), w: innerWidth,
      touch: getComputedStyle(document.documentElement).touchAction }));
    const [s1, s2w] = [await size(small), await size(wide)];
    const ratio = (s1.px / s1.w) / (s2w.px / s2w.w);
    ok("U7", Math.abs(ratio - 1) < 0.03 && s1.touch === "manipulation",
      `text ${s1.px.toFixed(1)}px on a ${s1.w}px screen, ${s2w.px.toFixed(1)}px on ${s2w.w}px (same share of the width within ${Math.round(Math.abs(ratio - 1) * 100)}%); touch-action ${s1.touch}`);

    // U8: the newest answer fits on the screen with nothing to scroll or touch, and nothing on screen overlaps,
    // on a small, a medium and a sideways phone, with a warning showing too (it takes the header's row)
    const fitRows = [];
    for (const [w, h] of [[360, 640], [390, 664], [750, 340]]) {
      const pg = await (await browser.newContext({ viewport: { width: w, height: h }, isMobile: true, hasTouch: true })).newPage();
      await pg.goto(url);
      await pg.waitForFunction(() => typeof handle === "function");
      for (const [id, md, warn] of [["fit1", ANSWER, false], ["fit2", CODE_ANSWER, true]]) {
        await answer(pg, id, md);
        if (warn) await pg.evaluate(() => toast("Screen: couldn't read your screen this time, trying again in a moment.", "warn", 60000));
        await pg.waitForTimeout(300);
        fitRows.push(await pg.evaluate(([w, h, warn]) => {
          const q = s => document.querySelector(s), box = q("#answers");
          const a = q(".answer.latest").getBoundingClientRect(), b = box.getBoundingClientRect();
          const parts = [...document.querySelectorAll(".bar > *, .toast, #screenState, #answers, .ask > button")]
            .filter(e => e.getClientRects().length).map(e => [e.id || e.className.split(" ")[0], e.getBoundingClientRect()]);
          const hit = (p, r) => p.left < r.right - 1 && r.left < p.right - 1 && p.top < r.bottom - 1 && r.top < p.bottom - 1;
          const overlaps = parts.flatMap(([n, p], i) => parts.slice(i + 1).filter(([, r]) => hit(p, r)).map(([m]) => `${n}×${m}`));
          const fits = a.bottom <= b.bottom + 1 && box.scrollHeight <= box.clientHeight + 1;
          const ok = fits && !overlaps.length && document.documentElement.scrollWidth <= innerWidth;
          return [ok, `${w}x${h}${warn ? "+warning" : ""}: ${fits ? "fits" : `needs scrolling (${Math.round(a.height)}px in ${Math.round(b.height)}px)`} at ${parseFloat(getComputedStyle(q(".answer.latest .body")).fontSize).toFixed(1)}px${overlaps.length ? ", overlaps " + overlaps.join(" ") : ""}`];
        }, [w, h, warn]));
      }
    }
    ok("U8", fitRows.every(([good]) => good), fitRows.map(([, d]) => d).join("; "));

    // Typing the answer on screen (Screen says how far, by line number): the phone follows what you've typed.
    // T1: the phone numbers the lines as the server does (test_app.py: 59 for this answer)
    const TYPED = fs.readFileSync(path.join(__dirname, "fixtures", "typed-answer.md"), "utf8").replace(/\r\n/g, "\n");
    const codeLines = TYPED.split("```")[1].split("\n").slice(1).filter(l => l.trim());
    const ty = await (await browser.newContext({ viewport: { width: 360, height: 640 }, isMobile: true, hasTouch: true, reducedMotion: "reduce" })).newPage();
    await ty.goto(url);
    await ty.waitForFunction(() => typeof handle === "function");
    await answer(ty, "ty1", TYPED);
    await ty.waitForTimeout(300);
    const numbered = await ty.evaluate(() => [...document.querySelectorAll(".answer.latest [data-l]")].map(e => [Number(e.dataset.l), e.tagName, e.textContent]));
    const spans = numbered.filter(([, tag]) => tag === "SPAN");
    ok("T1", numbered.length === 59 && numbered.every(([l], i) => l === i + 1) && spans.length === codeLines.length
      && spans.every(([, , t], i) => t === codeLines[i]),
      `${numbered.length} numbered lines in order, ${spans.length} of them code lines matching the answer's`);
    // C3: code reads as one paragraph to make the most of the screen (→ per indent level, · per space, ↵ per new
    // line), at 14px or more even in an answer too long to fit
    const codeLook = await ty.evaluate(() => {
      const pre = document.querySelector(".answer.latest pre"), lh = parseFloat(getComputedStyle(pre).lineHeight);
      const ls = [...pre.querySelectorAll("[data-l]")], pseudo = (e, p) => getComputedStyle(e, p).content;
      const rows = new Set([...pre.querySelectorAll("[data-l]")].flatMap(s => [...s.getClientRects()].map(r => Math.round(r.top)))).size;
      const twoDeep = ls.find(s => s.textContent.startsWith("        ") && !s.textContent.startsWith("         "));
      const sp = pre.querySelector(".sp");
      const apart = ls.filter(s => s.dataset.t).filter(s => {  // a line's → on one row, its code on the next
        const t = [...s.childNodes].find(c => c.nodeType === 3 && c.textContent.trim()), r = document.createRange();
        r.setStart(t, 0); r.setEnd(t, 1);
        return Math.abs(r.getBoundingClientRect().top - s.getClientRects()[0].top) > 2;
      }).length;
      return { px: parseFloat(getComputedStyle(pre).fontSize), lines: ls.length, rows, apart,
        flows: Math.round(ls[1].getClientRects()[0].top) === Math.round([...ls[0].getClientRects()].at(-1).top),
        nl: ls.every(s => pseudo(s, "::after") === '"↵"'), indent: pseudo(twoDeep, "::before"), space: pseudo(sp, "::before"),
        spaceRoom: Math.round(sp.getBoundingClientRect().width / (parseFloat(getComputedStyle(pre).fontSize) * 0.6) * 10) / 10 };
    });
    ok("C3", codeLook.px >= 14 && codeLook.flows && codeLook.nl && codeLook.indent === '"→→"' && codeLook.space === '"·"'
      && codeLook.spaceRoom <= 1.1 && codeLook.rows < codeLook.lines && codeLook.apart === 0,  // a line a row (or more) before
      `code ${codeLook.px}px as one paragraph: ${codeLook.lines} lines in ${codeLook.rows} rows, next line on the same row ${codeLook.flows}, `
      + `↵ ${codeLook.nl}, two levels in ${codeLook.indent}, a space ${codeLook.space} taking ${codeLook.spaceRoom} characters, `
      + `${codeLook.apart} indents left apart from their code`);
    // T2: too long to fit even small (56 lines of code): typed lines dim, the next one lights up and sits on the
    // reading line, forward and back; your voice (thinking out loud) doesn't pull it away while you type
    const typed = (pg, id, line) => pg.evaluate(([id, line]) => handle({ type: "typed", id, line }), [id, line]);
    const at = (pg, line) => pg.evaluate(line => {
      const box = document.querySelector("#answers"), s = document.querySelector(`.answer.latest [data-l="${line}"]`);
      const els = [...document.querySelectorAll(".answer.latest [data-l]")];
      return { scroll: Math.round(box.scrollTop), fits: box.classList.contains("fits"), share: (s.getBoundingClientRect().top - box.getBoundingClientRect().top) / box.clientHeight,
        typed: els.filter(e => e.classList.contains("typed")).length, next: els.filter(e => e.classList.contains("next")).map(e => Number(e.dataset.l)),
        color: getComputedStyle(s).color, dim: els[0] && getComputedStyle(els.find(e => e.tagName === "SPAN" && e.classList.contains("typed")) || els[0]).color };
    }, line);
    const steps = [];
    for (const n of [20, 45, 30]) { await typed(ty, "ty1", n); await ty.waitForTimeout(100); steps.push([n, await at(ty, n + 1)]); }
    const onLine = steps.every(([n, s]) => !s.fits && s.typed === n && s.next.join() === String(n + 1) && Math.abs(s.share - 0.3) < 0.03 && s.color !== s.dim);
    const moved = steps[1][1].scroll > steps[0][1].scroll && steps[2][1].scroll < steps[1][1].scroll;
    const wasAt = steps[2][1].scroll;
    const thinking = "so I keep a hash map from key to node and a doubly linked list in use order get and put are O(1) time O(1) for get and put space O(capacity)".split(" ");
    for (let i = 1; i <= thinking.length; i++) { await say(ty, 990, thinking.slice(0, i)); await ty.waitForTimeout(150); }
    await ty.waitForTimeout(2500);
    const afterTalk = (await at(ty, 31)).scroll;
    ok("T2", onLine && moved && afterTalk === wasAt,
      steps.map(([n, s]) => `typed ${n}: line ${n + 1} at ${Math.round(s.share * 100)}% (scroll ${s.scroll})`).join(", ") + `; after talking while typing ${afterTalk}`);
    // T3: all typed: everything dims, nothing is "next", and your voice leads again; a phone opened mid-typing
    // starts at the same place
    await typed(ty, "ty1", 59);
    const done = await at(ty, 59);
    await ty.evaluate(md => handle({ type: "snapshot", status: { type: "status", state: "idle", message: "", started_at: null, demo: false }, turns: [], detections: {}, screen_watch: true, screen_state: {},
      answers: [{ id: "ty2", question: "LRU cache", turn_id: null, created: 0, provider: "claude", model: "test", manual: false, screen: true, latency_ms: 900, text: md, done: true, typed: 40 }] }), TYPED);
    await ty.waitForTimeout(300);
    const reopened = await at(ty, 41);
    ok("T3", done.typed === 59 && !done.next.length && reopened.typed === 40 && Math.abs(reopened.share - 0.3) < 0.03,
      `all typed: ${done.typed} dim, next ${done.next.length ? done.next : "none"}; reopened at line 40: line 41 at ${Math.round(reopened.share * 100)}%`);
    // T4: an answer that fits just dims as you type, and nothing moves
    await answer(ty, "ty3", CODE_ANSWER);
    await typed(ty, "ty3", 4);
    await ty.waitForTimeout(200);
    const short = await at(ty, 5);
    ok("T4", short.fits && short.scroll === 0 && short.typed === 4 && short.next.join() === "5",
      `fits=${short.fits} scroll=${short.scroll} typed ${short.typed}, next ${short.next}`);
    let posts = 0;
    await small.route("**/api/settings", r => { if (r.request().method() === "POST") posts++; r.continue(); });
    await small.waitForFunction(() => state.info);
    await small.click("#bigger"); await small.click("#bigger");
    await small.evaluate(() => renderInfo({ ...state.info, settings: { ...state.info.settings, font_scale: 1.6 } }));  // the computer's size arrives
    const kept = await small.evaluate(() => state.scale);
    await small.reload();
    await small.waitForFunction(() => typeof handle === "function");
    const reloaded = await small.evaluate(() => state.scale);
    ok("F7", posts === 0 && kept === 1.2 && reloaded === 1.2,
      `A+ twice on the phone: size ${kept} after the computer's 1.6 arrived, ${reloaded} after reload; sent to the computer ${posts} times`);

    // U3: desktop keeps its layout and colors, and doesn't scroll on its own
    await answer(pcPage, "tp6", ANSWER);
    await say(pcPage, 970, part);
    await pcPage.waitForTimeout(700);
    const desk = await pcPage.evaluate(() => ({
      transcript: getComputedStyle(document.querySelector("#transcript")).display !== "none",
      bg: getComputedStyle(document.body).backgroundColor,
      scroll: document.querySelector("#answers").scrollTop,
      follow: getComputedStyle(document.querySelector("#followBtn")).display,
    }));
    ok("U3", desk.transcript && lum(desk.bg) > 0.5 && desk.scroll === 0 && desk.follow === "none",
      `transcript=${desk.transcript} bg=${desk.bg} scroll=${desk.scroll} followBtn=${desk.follow}`);
  } catch (e) {
    results.push(`ERROR ${e.message.split("\n")[0]}`);
  } finally {
    await browser.close();
  }
  console.log(results.join("\n"));
  process.exit(results.every(r => r.startsWith("PASS")) ? 0 : 1);
})();
