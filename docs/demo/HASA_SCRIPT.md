# Recording script for the demo video (Hasa)

Final script for the 2-minute video. Theme: **Safer two-wheeler riders (theme 2)**. Structure: **0:00-0:20 problem, 0:20-1:30 solution working live, 1:30-2:00 impact and next steps**. The beats below add up to 230 words, which is a calm pace with short pauses (the average is about 115 words a minute, and no beat is faster than about 130). It was written from [SCRIPT.md](SCRIPT.md) and [SHOTLIST.md](SHOTLIST.md).

Live dashboard: https://nearmiss-dashboard.vercel.app

## Rules for what you say

- Say only what is written here. Every number comes from the repository's results files or the README: six sites, 59 of 60, almost three times (0.42x to 2.96x), the top three places, 46.2% (MoRTH, Road Accidents in India 2024).
- Never say: "predicts crashes", "reduces accidents", "accurate to", or any event count as a headline.
- The honest limits are in the last part. Do not drop them.

## Before you record (setup checklist)

- [ ] Open https://nearmiss-dashboard.vercel.app/ in Chrome or Edge. The badge in the header must read **SIX-SITE RESULTS**, not SAMPLE.
- [ ] Set the screen to 1920x1080 (Settings > Display). Browser full screen (F11), zoom 125%, light theme.
- [ ] Close every other tab and program. Turn on Focus assist. No bookmarks bar, no personal names or email on screen.
- [ ] Visit each page once before recording (Overview, Sites, DEL3, Robustness, Interventions, Method), so no "Loading data" shows on camera.
- [ ] Terminal: font size 20 or larger, short prompt, run `cls`. You need the repository cloned and set up once (`README.md`, Quick start, about 10 minutes). If you cannot, see the fallback under beat 3.
- [ ] Record the screen with OBS (display capture, 1080p, 30 fps) or the Windows Game Bar (Win + Alt + R). Record your voice in a quiet room, either at the same time or afterwards over the screen recording.
- [ ] Each page gets a 2-second pause at the start and the end, so it can be cut cleanly.

## The script

Times are when each part starts and ends in the finished video. Speak the words in the quotes exactly.

| Time | Part | Words to speak | On screen | Words | Seconds |
|---|---|---|---|---|---|
| 0:00-0:08 | PROBLEM | "Our theme is safer two-wheeler riders. Forty-six percent of road deaths in India are riders." | Overview page (`/`), top of the page: the headline and the 46.2% figure. Do not scroll. | 15 | 8 |
| 0:08-0:20 | PROBLEM | "Crash records show where people already died. We look earlier, for near misses, so an agency knows where to look first." | Same page. Scroll down slowly once, so the ranking strip comes into view. | 21 | 12 |
| 0:20-0:31 | SOLUTION | "Our tool starts from vehicle paths taken from drone video. This one command runs it on a sample from our repository." | Terminal, large font, repository folder open. Type the command and press Enter at 0:22. Leave the "done" line on screen.<br>Command: `python -m nearmiss.pipeline --sample --out results/sample` | 21 | 11 |
| 0:31-0:42 | SOLUTION | "It measures how close road users come: time to collision, time between crossings, braking needed, and side clearance. These are standard measures." | Method page (`https://nearmiss-dashboard.vercel.app/method`). Show the pipeline diagram, then scroll to the table of measures. | 22 | 11 |
| 0:42-0:54 | SOLUTION | "Here are six recordings from Delhi and the surrounding region. Two sites stand apart. The other four are tied, and we show them as tied." | Overview page (`https://nearmiss-dashboard.vercel.app/`), scroll to the site ranking figure. Move the cursor along the bracket marked TIED. | 25 | 12 |
| 0:54-1:03 | SOLUTION | "Open one site. The map shows where conflicts concentrate. We trust the top three places, not an exact order." | Click **Sites**, then **DEL3** (`https://nearmiss-dashboard.vercel.app/sites/DEL3`). Scroll to the hotspot map (FIG. 03). | 19 | 9 |
| 1:03-1:12 | SOLUTION | "Pick a conflict and replay it. Two riders, side by side. Time to collision: half a second." | Same page, scroll to the replay (FIG. 06). Click **Play** (speed 0.5x), then **Closest moment**. | 17 | 9 |
| 1:12-1:24 | SOLUTION | "We changed box size, smoothing, noise and thresholds. The ranking held in fifty-nine of sixty tests. The raw counts moved by almost three times." | Click **Robustness** (`https://nearmiss-dashboard.vercel.app/robustness`). Show 59 / 60 and the matrix. Scroll a little to show the one cross. | 24 | 12 |
| 1:24-1:30 | SOLUTION | "So we trust the ranking. We do not trust the counts." | Stay on Robustness. | 11 | 6 |
| 1:30-1:41 | IMPACT | "An agency can use this to choose which place to inspect first. The suggested fixes are recommendations, not proven." | Click **Interventions** (`https://nearmiss-dashboard.vercel.app/interventions`). Stay on the DEL3 rules and the line "recommendation, not model-proven". | 19 | 11 |
| 1:41-1:51 | IMPACT | "The limits: midblock sites only, vehicles from drone data, and the score is not a probability. No crash-reduction claim." | Click **Method**, scroll to the limits list (`https://nearmiss-dashboard.vercel.app/method#limitations`). | 19 | 10 |
| 1:51-2:00 | IMPACT | "Next, a pilot at one real site. Rank the places, test the ranking, then go and look." | Back to the Overview headline (`https://nearmiss-dashboard.vercel.app/`). Hold still. Fade out. Add the end card (below) for the last 2 seconds. | 17 | 9 |

Total: 230 words in 120 seconds, about 115 words a minute on average. The fastest beat is 127 words a minute, so speak calmly and pause between beats.

Fallback for beat 3 (0:20-0:31) if the terminal is not ready: open https://github.com/NikhilMamilla/Road-Safety-Hackathon, scroll to the Quick start in the README, then open the folder `data/sample/results`. Say the same words, but replace "This one command runs it" with "This is how it runs".

End card (last 2 seconds, plain text on a dark background): `Data: Ali, Rao, Bhaskar, Chatterjee, Zenodo, CC BY 4.0  |  github.com/NikhilMamilla/Road-Safety-Hackathon`

## Three backup lines (if you make a mistake)

Do not stop the recording. Pause for two seconds, then say one of these and repeat the sentence you got wrong from its first word. The mistake is cut out afterwards.

1. "Let me say that again."
2. "One moment, the page is loading." Use it when a page is slow; cut it out if it is not needed. While it loads, say: "The ranking is shown with its uncertainty, not as one exact order."
3. If you are running long: skip the sentence "Pick a conflict and replay it." in beat 7 and go straight to the replay. If you are still long, end with only: "Rank the places, test the ranking, then go and look."

## After recording

1. Cut the mistakes and join the beats. Add the end card.
2. Check the length in the file properties: **2:00 or shorter**. Do not judge it by feel.
3. Watch it once with the sound off (is it clear?) and once with only the sound.
4. Check that the header badge says SIX-SITE RESULTS in every dashboard shot, and that no private tab, name or email is visible.

## Upload

- **YouTube (unlisted):** studio.youtube.com > Create > Upload video > Visibility: **Unlisted** > Save. Copy the link.
- **Google Drive:** upload the file > right-click > Share > General access: **Anyone with the link** (Viewer) > Copy link.
- Test the link in a private (incognito) window where you are not signed in. If it plays, it is correct.
- Send the link to Nikhil. It goes into the README ("Demo video") and the Unstop form.
