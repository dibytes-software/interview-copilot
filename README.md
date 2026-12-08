# Interview Copilot

Live answers to interview questions while you're on the call. Interview Copilot listens to your video call on Windows, Mac or Linux (Intel/AMD or ARM), spots when the interviewer asks a question, and streams an answer built from your own CV and the job description, about two seconds after they stop talking.

[![Watch the 50-second demo](media/demo-poster.jpg)](media/demo.mp4)

<p align="center"><a href="media/demo.mp4"><b>▶ Watch the 50-second demo</b></a></p>

## Features

- **Two audio sources at once.** Your **microphone** and your **computer's sound output** (Zoom, Meet, Teams…) are captured together.
- **Live transcript.** Deepgram transcribes both as you talk, labeling every line **Me** or **Interviewer**.
- **Question detection.** The app watches the interviewer's turns and decides when a question was asked.
- **Answers from your files.** **Claude** or **ChatGPT** (switchable) streams an answer built from the files you uploaded: CV, job description, notes, course material.
- **Sees your screen.** Press **Screen** and it answers from a picture of your screens, then keeps watching: a fast model checks every change for a question you haven't had an answer for, like the next exam question or a coding problem, and the answer model works it out carefully, running Python for the numbers. For a coding task you get complete, tested code with a **Copy code** button.
- **Phone teleprompter.** Scan a QR code to read answers on your phone. The text follows your voice as you read.

```
Mic ──────────┐                         ┌─ Live transcript (Me / Interviewer)
              ├─ stereo ─► Deepgram ────┤
PC speakers ──┘  (L=Me,     (per-channel)└─ Interviewer turn ends ─► "Is it a question?" ─► Answer agent ─► Answers panel
                  R=Interviewer)                                        (rules + fast model)   (your files cached)
```

### How it tells you and the interviewer apart

Your mic and the PC's sound are recorded as two separate channels, and Deepgram transcribes each channel on its own. So "who said this" comes from *where the audio came from*, not from guessing voices. That makes it reliable from the first word, with no voice training.

> [!TIP]
> Wear **headphones**. If you use laptop speakers, your mic also hears the interviewer. The app detects and drops those echo lines, but headphones avoid the problem entirely.

## Requirements

- **Windows 10 or 11, macOS or Linux**, on Intel/AMD or ARM
- **Python 3.12** from python.org (3.10 or newer works). On Windows, tick **Add python.exe to PATH** during install. On Linux, your distribution's `python3` and `python3-venv` packages are fine.
- A **Deepgram** API key for transcription: https://console.deepgram.com
- An **Anthropic** key (https://console.anthropic.com) and/or an **OpenAI** key (https://platform.openai.com)

## Getting started

1. Clone this repo, or unzip it anywhere, for example `Documents\interview-copilot`.
2. Start it:
   - **Windows:** double-click **`run.bat`**.
   - **Mac:** double-click **`run.command`**. The first time, macOS may say it can't check the file: open System Settings > Privacy & Security, click **Open Anyway**, then double-click it again. When you first press Record, allow Terminal to use the microphone.
   - **Linux:** run `./run.command` in a terminal.

   The first run installs everything (a minute or two), then your browser opens at `http://127.0.0.1:8765`. The app runs in the background, so the terminal window can close (on a Mac, just close it). It keeps running when you close the browser tab: to open it again, double-click `run.bat` (`run.command`) again, or go to `http://127.0.0.1:8765`.

   **To quit:** click **Quit app** in Settings (a recording in progress is saved first), or run `run.bat stop` (`./run.command stop`). It also stops when you shut down or sign out.
3. Click **Settings**, paste your keys, pick Claude or ChatGPT, and click **Save settings**.
4. Click **Files** and add your CV, the job description or any material the interview is based on. You can also paste text.
5. Click **Try a demo interview** to check everything works. With an AI key set, the demo gives real answers.
6. Join your call, then press **Record**. Check the two level bars: **Me** moves when you talk, **Interviewer** moves when they talk.

### Mac: one extra step for the interviewer's audio

Windows and Linux can record what the computer plays directly. A Mac can't, so it needs the free **BlackHole** driver to pass the call audio to the app:

1. Install **BlackHole 2ch** from https://existential.audio/blackhole/ (or `brew install blackhole-2ch`).
2. Open **Audio MIDI Setup**, click **+** and choose **Create Multi-Output Device**. Tick your headphones and **BlackHole 2ch**.
3. In System Settings > Sound, pick that **Multi-Output Device** as the output. You still hear the call, and BlackHole gets a copy.
4. The app picks BlackHole for **Interviewer** by itself; you can check it in Settings > Call audio.

## Usage

- Answers appear on the right as soon as a question is detected. The newest is large, with its key line highlighted.
- **Answer now** (or press **A**) forces an answer to the interviewer's latest turn, useful if a question was missed. While Screen is **Watching**, it looks at your screen afresh instead and answers what's on it, even a question it already answered, with the conversation as context.
- **Screen** (or press **S**) takes a picture of each of your screens and answers from what's on them, with the conversation so far as context. The button then reads **Watching**: it checks your screens once a second, and when something changes all at once and holds still for 2 seconds, a fast model (Claude Haiku) looks at new pictures and decides whether they show a question you haven't had an answer for yet, like the next exam question or a coding problem. Only a new question gets an answer, from the answer model (Claude Sonnet) thinking harder than for spoken answers and running Python in Anthropic's sandbox to work out any numbers: it leads with the answer, then the key steps. For a coding task (a problem, a function to finish, a bug to fix) it gives the approach in one line, then the complete code in the language and with the function signature or starter code on your screen, tested on the examples shown when it can be, then its time and space complexity. Click **Copy code** above the code to copy just the code and paste it into your editor. Picking an option, typing, going back to an earlier question, a playing video, your mouse or a clock get no answer, and a new question gets one even while an earlier answer is still being written. Above the answers it shows what it's doing: **Reading your screen…**, then **Read the question on your screen** (its answer card appears at once, showing *Thinking it through* or *Running Python* and the seconds so far until the first words come) or **Already answered** with the question it sees. It also says what you did since its last look, by comparing the two pictures: **Scrolled down.**, **Zoomed in.**, **Zoomed out.**, **Went to the next question.**, **Picked option C.**, **Switched to another window.** and so on. Each check takes about 1.5 seconds and costs a small fraction of a cent; it checks at most once every 3 seconds. Screen answers start after about 4 to 8 seconds; for the hardest questions, set **Claude effort for Screen** to `max` in Settings > Models (slower). If it ever misses a question, or you want a fresh answer, press **Answer now** (or **A**): it looks again right away and answers, no need to switch Screen off and on. With ChatGPT, the question-check model does the check and there's no Python. Press **Screen** (or **S**) again to stop. The app's own window counts as part of your screen, so keep it behind your call window or use the phone. To include your screen with every spoken answer too, tick **Also look at my screen for every answer** in Settings; it adds about a third of a second. The pictures go to the AI and are never saved. On a Mac, allow Terminal under System Settings > Privacy & Security > **Screen Recording**, or the picture shows only your desktop background. On Linux it needs an X11 session; under Wayland the picture can come out blank.
- Type into the box to ask anything, e.g. "give me a stronger example" or "explain that more simply".
- **A− / A+** change the text size.
- When you press **Stop**, the transcript and answers are saved to `data\sessions\`.

### On your phone

Click **Phone** and scan the QR code with your phone's camera. The phone shows the same live transcript and answers, and its buttons work too (Answer now, Screen, Ask, Record). Screen on the phone looks at the computer's screens. Your phone must be on the same Wi-Fi as the computer.

The first time you click **Phone**, Windows asks for permission once ("Network Command Shell"): click **Yes**. That adds one firewall rule letting devices on your own Wi-Fi reach the app, on any network type, so there's no need to change your Wi-Fi to Private. A Mac may ask whether Python can accept incoming connections: click **Allow**. On Linux with the `ufw` firewall turned on, run `sudo ufw allow 8765/tcp`. If the phone still can't connect, the Wi-Fi may stop devices from reaching each other, which is common on guest networks.

On the phone the app becomes an answers-only teleprompter: a black screen with dim amber text, so it gives off as little light as possible (it won't show up as a bright reflection in glasses; turning your phone's brightness down helps too). While you read an answer out loud, it follows your voice from your microphone transcript: words you've read dim, the next few light up, and the answer scrolls to keep your place a third of the way down. It copes with misheard words and skipped lines, and if you go off-script it keeps moving at your speaking pace, then holds still when you stop. Touch the answer to scroll yourself (following pauses for a few seconds), or tap **Follow** to turn it off and on. The phone shows only the newest answer, sized so all of it fits on the screen, upright or sideways, so you don't have to touch the phone; only an answer too long to fit even at a small size scrolls, along with your voice. Code shows at the size of the buttons' text (14px at least) as one paragraph to make the most of the screen: → for each indent level, · for each space and ↵ at the end of each line. It isn't part of the read-along; copy it on the computer with **Copy code**. Typing it out instead? While **Screen** is watching, the phone follows what you type: the lines you've typed dim, the next one lights up, and long code scrolls by itself to keep it in view. **A−** / **A+** on the phone set the biggest text size, on the phone only. Warnings show in the header's place for a few seconds instead of covering the answer. **Record** works from the phone too: it starts and stops the recording on the computer.

Only this computer and devices that scanned the QR code can open the app; anyone else on the Wi-Fi gets "access denied". To lock out phones you used before, delete `data\phone_key` and restart.

> [!NOTE]
> Phone browsers try a secure `https://` link first, and the app answers both `https` and plain `http`. Most browsers quietly use the plain link. A browser that insists on `https://` shows "Your connection is not private" once, because the app made its own certificate instead of buying one for a website: tap **Advanced** (iPhone: **Show Details**), then **Proceed** (iPhone: **visit this website**). On the plain link, someone else on a public Wi-Fi could in principle see what's sent between the computer and your phone, so use phone access on your own Wi-Fi when you can.

### Settings worth knowing

| Setting | What it does |
|---|---|
| Answer style | Talking points (default), a full answer to read out, or 2–3 sentences |
| Extra instructions | Anything the AI should always know, e.g. the role you're applying for |
| Answer automatically | Turn off to only get answers when you press **Answer now** |
| Call audio output | The headphones/speakers your call plays through. "System default" follows your system |
| Key terms | Names and jargon (company, tech stack, your school) so transcription spells them right |
| Language | `en` by default; `multi` if the interview switches between Deepgram's multilingual languages (English, Spanish, French, German, Hindi, and a few others) |
| Models | Defaults: `claude-sonnet-5-5` for answers and `claude-haiku-5-5` for the question check and the screen check; for OpenAI `gpt-6.1-sol` and `gpt-6-luna`. Change them if the providers rename models. **Claude effort** is `low` for quick spoken answers; **Claude effort for Screen** is `high` (`xhigh` or `max` think longer) |

## Troubleshooting

- **Which version am I running?** It shows above the answers (for example *Claude · version 1.8.0*) and when it starts. What changed in each version is in [CHANGELOG.md](CHANGELOG.md). After updating, just start it again: it stops the older version running in the background by itself. Versions before 1.8.0 ran in a terminal window; close that window first.
- **It didn't start, or something went wrong:** what it printed is in `data\server.log` (`data/server.log` on a Mac or Linux), which starts fresh each time the app starts. If it didn't start, the end of that log shows in the window. To watch it live instead, run `.venv\Scripts\python -m app.server` (`.venv/bin/python -m app.server`) in a terminal: it then runs in that window until you press Ctrl+C.
- **Interviewer bar doesn't move:** in Settings, set *Call audio output* to the device your call plays through. Bluetooth headsets switch to a separate "Hands-Free" device during calls, so pick that one. On a Mac, check that the sound output is the Multi-Output Device that includes BlackHole (see above). On Linux, pick the "Monitor of …" entry for your headphones.
- **Me bar doesn't move:** Windows Settings → Privacy & security → Microphone → allow desktop apps to use the microphone. Mac: System Settings → Privacy & Security → Microphone → turn on Terminal. Then pick your mic in Settings.
- **Linux: "Audio capture needs … PulseAudio or PipeWire":** install `libpulse0` (on PipeWire systems also `pipewire-pulse`). Most desktop distributions have both already.
- **"Deepgram rejected the API key":** re-paste the key in Settings.
- **"Model not found":** the model name in Settings → Models no longer exists; change it to a current one from your provider's model list.
- **Setup failed on PyAudioWPatch:** install Python 3.12 64-bit, delete the `.venv` folder, and run `run.bat` again.

## How it works

| File | Role |
|---|---|
| `app/audio_capture.py` | Opens your mic and a loopback of your speakers (PyAudioWPatch on Windows x64; SoundCard on Mac, Linux and Windows on ARM), resamples both to 16 kHz, and interleaves them into one stereo stream |
| `app/transcriber.py` | Streams the audio to Deepgram (`multichannel=true`, interim results, utterance-end events) with auto-reconnect |
| `app/turns.py` | Builds speaker turns, closes a turn after ~1 s of silence or when the other person starts talking, filters mic echo |
| `app/prompts.py` | Quick rules for "is this a question?" plus the prompts for the question check and answer agent |
| `app/llm.py` | Claude / OpenAI streaming. Your files and the finished part of the transcript are prompt-cached, so repeat answers start faster and cost less. Screen answers can run Python in Anthropic's code-execution sandbox |
| `app/screen.py` | Pictures of your screens, and a cheap once-a-second watch for changes worth a screen check |
| `app/core.py` | Ties it together: session, answer agent, events to the browser |
| `app/server.py` + `static/index.html` | Local web app; `--background` (what `run.bat` uses) starts it with no window, `--stop` ends it |
| `static/follow.js` | The phone teleprompter's voice follower |

Latency you can expect: words appear on screen within about half a second; an answer starts streaming roughly 1.5–3 seconds after the interviewer finishes. The time to first words is shown on every answer.

## Development

Run the tests (any OS, no keys needed; on Mac/Linux use `.venv/bin/python`):

```bat
.venv\Scripts\python -m pip install pytest httpx
.venv\Scripts\python -m pytest -q
node --test
```

Browser checks for the phone view (Playwright; run while the app is running, after `npm install` and `npx playwright install chromium`):

```bat
node tests\phone.cjs
node tests\teleprompter.cjs
```

Try **Screen** on a practice exam: open `tests\fixtures\practice-exam.html` in your browser (double-click it). It's a timed, 20-question exam in engineering math, electronics, physics and machine learning, with multiple choice, select-all, fill-in-the-blank, a truth table, matching, ordering, a hands-on circuit and written explanations, then marks it with worked explanations. `node tests\exam.cjs` checks it (no app needed).

Estimate what an interview costs (no keys needed): `.venv\Scripts\python tests\bench_tokens.py transcript.txt cv.pdf job.pdf` replays an Otter-style transcript through the app with a mocked Claude API and prints the simulated cost in thousandths of a dollar. Set which speakers are you and the interviewer in `ME` / `INTERVIEWER` at the top of that file.

Check how human the answers sound: `.venv\Scripts\python tests\bench_human.py --out answers.md` answers 10 questions from that transcript with your real key (about $0.30), counts AI tells and has a second model rate each answer 1-10.

## Privacy and responsible use

Audio goes to Deepgram and text goes to the AI provider you choose; nothing else leaves your PC. Your keys are stored in `data\settings.json` and `.env`, so don't share those files.

> [!WARNING]
> Recording laws in many places require the other person's consent, and many employers and schools don't allow AI help during interviews or exams, so check before using it in a real one.
