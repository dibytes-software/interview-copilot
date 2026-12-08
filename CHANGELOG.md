# Changelog

The version shows in the app (above the answers) and when it starts. Starting a new version stops the older one
running in the background by itself (versions before 1.8.0 ran in a window: close that window first).

## 1.11.0 (2026-12-08)

- **Code on the phone reads as one paragraph, to make the most of the screen.** Instead of a line per line with
  its indentation, the lines run on: **→** for each indent level, **·** for each space and **↵** at the end of
  each line (a blank line is an extra ↵). The symbols are fainter than the code, the spaces faintest. The same code
  takes about 40% fewer rows, so more of it shows at once, short coding answers fit at a bigger size, and the line
  you're typing still lights up. The computer shows the code as usual, and **Copy code** copies it exactly.
- A fresh install now keeps the Anthropic SDK below 2.0. Version 2 talks to a newer version of Claude's API that
  this app hasn't been tested with yet.

## 1.10.1 (2026-12-08)

- **Bigger code on the phone.** Code was shrunk with the rest of the answer to fit the screen, down to 9px. It's
  now the size of the buttons' text (about 15–17px, bigger with A+), and shrinks to 14px at most to fit. A longer
  answer scrolls instead, following what you type.
- A code line too long for the phone's width now goes on in from its own indent instead of back at the left edge,
  so the indentation still reads.

## 1.10.0 (2026-12-08)

- **The phone follows what you type, the way it follows your voice.** While Screen is watching and you type an
  answer into a code editor, an answer box or a document, each look at your screen also works out how far you've
  got. On the phone, the lines you've typed dim, the next line to type lights up, and long code scrolls by itself to
  keep that line a third of the way down. So you can type a long solution without touching the phone. It goes back
  too if you do, and it copes with small differences (other names, skipped comments, a half-typed line).
- While you're typing an answer, talking (thinking out loud) doesn't pull the phone away from the line you're on.
  Once all of it is typed, it follows your voice again. **Follow** switches both off.
- A look while you type now also sends the newest answer's text to the fast model (a few hundred words), a small
  extra cost per look.

## 1.9.2 (2026-12-08)

- **The answer fits the phone's screen, so you don't have to touch it.** The phone shows only the newest answer and
  sizes it to fit the room it has, upright or sideways: the biggest size at which all of it shows, down to 12px
  text and 9px code. Only an answer too long even then scrolls, along with your voice as before. A− / A+ on the
  phone now set the biggest size; the answer still shrinks to fit.
- **Nothing covers the answer any more.** Warnings and errors used to float over the answer and the buttons. On the
  phone, a warning now takes the header's row while it shows, and info messages ("Transcript saved…") stay on the
  computer.
- On a phone held sideways, **Answer now** and **Screen** stand in a column on the right, so the answer gets the
  full height.
- The header buttons on the phone no longer grow with A+ (at large sizes they could squash into each other), and
  code uses a clear monospace font instead of thin Courier on iPhone.

## 1.9.1 (2026-12-08)

- **The phone view fits the phone.** Text is sized from the screen instead of a fixed size, so every phone shows
  the same layout: a small phone no longer shows three huge words per line, and code shrinks with it. On its side,
  the height sets the size.
- **The phone keeps its own text size.** A− / A+ on the phone is remembered on the phone, and A− / A+ on the computer
  no longer makes the phone's text bigger or smaller (and the other way round).
- **No accidental zoom.** A double tap (on the answer, or on A+ twice quickly) no longer zooms the page in, and an
  iPhone no longer enlarges the text when you turn it sideways. Pinch to zoom still works.

## 1.9.0 (2026-12-08)

- **Code to copy for coding tasks.** When Screen sees a coding task (a problem, a function to finish, a bug to
  fix, a SQL query), the answer is one bold line on the approach, the complete working code, then its time and
  space complexity. The code uses the language, function name, signature and starter code on your screen, is tested
  on the examples shown first when it can be, and is never cut short with "...". Spoken answers include the full
  code too when you're asked to write some.
- **Copy code** button on every code block, with its language: it copies just the code, ready to paste. **Copy**
  next to the timing still copies the whole answer.
- **Phone view fixed.** Nothing runs off the right edge any more: long code lines wrap at a readable size instead
  of being cut off, and a wide code block no longer stretches the whole answer past the screen. The question wraps
  onto its own lines instead of being squeezed beside the timing, the screen line shows up to two lines, and
  **Answer now** and **Screen** share the bottom row as two big buttons. On a phone held sideways (bigger phones
  included) the headings make way so the answer gets the height. The phone's read-along skips code, since code is
  typed, not read out.

## 1.8.0 (2026-12-07)

- **Runs in the background.** `run.bat` (`run.command`) starts the app with no window of its own, opens your
  browser and closes, so there's no terminal window to keep open. Closing the browser tab doesn't stop it: start it
  again to open it, or go to http://127.0.0.1:8765.
- **Quit app** in Settings, or `run.bat stop` (`./run.command stop`), ends it. A recording in progress is saved first.
- Updating: starting a newer version stops the older one running in the background by itself.
- What it prints goes to `data/server.log`. If it can't start, the window shows the end of that log.

## 1.7.0 (2026-12-07)

- **Screen says what you did.** Each check compares your screen with its last look and says so above the
  answers: "Scrolled down. Already answered…", "Zoomed in.", "Zoomed out.", "Went to the next question. Read the
  question…", "Picked option C.", "Switched to another window.". The check now sends the last look's pictures
  too, which roughly doubles its (tiny) cost.

## 1.6.0 (2026-12-07)

- **Answer now looks at your screen while Screen is watching.** It reads the screen afresh and answers what's on
  it, even a question it already answered, with the conversation as context. No more switching Screen off and on
  to make it look again, and no "No interviewer question yet" during an exam with nothing recorded.

## 1.5.0 (2026-12-07)

- **Screen shows what it's doing.** Above the answers: "Reading your screen…", then the question it read
  ("Read Q7. Answering it below.") or why it didn't answer ("Still Q6, already answered").
- **Answers appear as soon as the question is read**, with "Thinking it through… 6s" or "Running Python… 9s" until
  the first words arrive, instead of nothing for 10 to 15 seconds.
- **Fix: a next question could be missed.** Moving to the next question just as a check took its pictures could
  make it look like the question already answered. Each check now compares later changes with exactly the
  pictures it saw, and any change that holds still counts (the check decides whether it's a new question).
- The version number, in the app and at startup. Starting it while an older version still runs now says so
  instead of opening the old one.

## 1.4.0 (2026-12-07)

- **Screen checks for a new question first.** A fast model (Claude Haiku) looks at each screen change and only
  a question you haven't had an answer for gets one. Going back to an earlier question, picking an option or
  typing doesn't.
- **Screen answers think harder and run Python** (Claude Sonnet at high effort, Anthropic's code-execution
  sandbox), and lead with the answer. Set **Claude effort for Screen** to `max` for the hardest questions.
- A question that appears while an earlier answer is still being written is no longer skipped.

## 1.3.0 (2026-12-07)

- **Screen button**: answers from pictures of your screens, then keeps watching and looks again when the screen
  really changes.
- A practice exam to try it on: `tests/fixtures/practice-exam.html`.

## 1.2.0 (2026-10-16)

- Runs on macOS, Linux and Windows on ARM.

## 1.1.0 (2026-10-15)

- Phone view: scan a QR code to read answers on your phone, as a low-glare teleprompter that follows your voice.

## 1.0.0 (2026-10-15)

- Live two-speaker transcript, question detection and streamed answers from your own files, with Claude or ChatGPT.
