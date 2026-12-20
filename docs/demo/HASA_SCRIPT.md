# Recording script for the demo video (Hasa)

Final script for the 2-minute video. Theme: **Safer two-wheeler riders (theme 2)**. Structure: **0:00-0:20 problem, 0:20-1:30 solution working, 1:30-2:00 impact and next steps**. You explain the **slide deck** and then show the **live dashboard** at https://nearmiss-dashboard.vercel.app. The deck is `docs/pitch/deck.pptx`. The beats add up to 232 words: about 116 words a minute on average, and no beat is faster than about 133.

Live dashboard (shown in the video): https://nearmiss-dashboard.vercel.app

## Rules for what you say

- Say only what is written here. Every number is on a slide or on the live dashboard: 46.2% (MoRTH, Road Accidents in India 2024), six recordings, 59 of 60, almost three times (0.42x to 2.96x), 72 seconds.
- Never say: "predicts crashes", "reduces accidents", "accurate to", or any event count as a headline.
- The honest limits are in beats 9 and 11. Do not drop them.

## Set up once (15 minutes, then record in one go)

- [ ] Open `docs/pitch/deck.pptx` in PowerPoint. Check that all 10 slides look right. Start the slideshow with **F5** and stop at slide 1.
- [ ] In Chrome (second window), open https://nearmiss-dashboard.vercel.app/ and click through **Sites, DEL3, Robustness, Interventions** once, so no "Loading data" shows on camera. The badge must read **SIX-SITE RESULTS**. Leave the tab on the Overview page, light theme, zoom 125%.
- [ ] Screen 1920x1080. Close every other program and tab. Turn on Focus assist. No bookmarks bar, no personal names or email on screen.
- [ ] Practise the Alt+Tab between PowerPoint and Chrome twice. In the video it happens at 0:38, 1:17, 1:30 and 1:40.
- [ ] Record the screen with OBS (display capture, 1080p, 30 fps) or the Windows Game Bar (Win + Alt + R). Record your voice in a quiet room, at the same time.
- [ ] Do one complete practice run with a timer. Then record. Two or three takes is normal.

## The script

Times are when each part starts and ends in the finished video. Speak the words in the quotes exactly.

| Time | Part | Words to speak | On screen | Words | Seconds |
|---|---|---|---|---|---|
| 0:00-0:07 | PROBLEM | "We are Team Abhyudaya. Our theme is safer two-wheeler riders. This is nearmiss." | **PowerPoint, slide 1** (title). Slideshow mode (F5). Hold still. | 13 | 7 |
| 0:07-0:20 | PROBLEM | "Forty-six percent of road deaths in India are riders. Crash records speak only after people are hurt. We look earlier, at near misses." | Press → to **slide 2** (46.2%) at 0:07. Press → to **slide 3** (Why now) at 0:13. | 23 | 13 |
| 0:20-0:30 | SOLUTION | "Our tool takes vehicle paths from drone video, measures every close encounter, then ranks places and tests that ranking." | → **slide 4** (Solution). Point at the three steps: Watch, Measure, Rank then test. | 19 | 10 |
| 0:30-0:38 | SOLUTION | "The measures are standard. What we add is breaking the ranking before anyone believes it." | → **slide 7** (What we add). Skip slides 5 and 6 (press → three times quickly, or click slide 7 in the left panel). | 15 | 8 |
| 0:38-0:47 | SOLUTION | "Now the live dashboard, open to anyone at this link. Six recordings: two sites stand apart, and four are tied." | Alt+Tab to Chrome, tab already open on `https://nearmiss-dashboard.vercel.app/`. The address bar must be visible. Scroll slowly to the site ranking figure and move the cursor along the TIED bracket. | 20 | 9 |
| 0:47-0:56 | SOLUTION | "Open one site. The map shows where conflicts concentrate. We trust the top three places, not an exact order." | Click **Sites**, then **DEL3** (`https://nearmiss-dashboard.vercel.app/sites/DEL3`). Scroll to the hotspot map (FIG. 03). | 19 | 9 |
| 0:56-1:05 | SOLUTION | "Pick a conflict and replay it. Two riders, side by side. Time to collision: half a second." | Same page, scroll to the replay (FIG. 06). Click **Play**, then **Closest moment**. | 17 | 9 |
| 1:05-1:17 | SOLUTION | "We changed box size, smoothing, noise and thresholds. The ranking held in fifty-nine of sixty tests. The raw counts moved by almost three times." | Click **Robustness** (`https://nearmiss-dashboard.vercel.app/robustness`). Show 59 / 60 and the matrix. Scroll a little to show the one cross. | 24 | 12 |
| 1:17-1:30 | SOLUTION | "So we trust the ranking, not the counts. Our limits: it is not validated against crashes, and the score is not a probability." | Alt+Tab to PowerPoint, **slide 8** (Evidence). Point at the 59/60 figure, then the "Not validated against crashes" list. | 23 | 13 |
| 1:30-1:40 | IMPACT | "An agency can use this to choose which place to inspect first. The suggested fixes are recommendations, not proven." | Alt+Tab to Chrome. Click **Interventions** (`https://nearmiss-dashboard.vercel.app/interventions`). Stay on the DEL3 rules and the line "recommendation, not model-proven". | 19 | 10 |
| 1:40-1:51 | IMPACT | "A pilot needs one recording and a laptop. Our run took seventy-two seconds for over an hour of video. So far, midblock sites only." | Alt+Tab to PowerPoint, **slide 9** (Feasibility). Point at 72 s, then at the "Not yet" boxes. | 24 | 11 |
| 1:51-2:00 | IMPACT | "Four people, one next step each. Rank the places, test the ranking, then go and look." | → **slide 10** (Team and roadmap). Hold still. Fade out. Add the end card for the last 2 seconds. | 16 | 9 |

Total: 232 words in 120 seconds. Pause for a breath between beats. If you finish a beat early, wait for the next time mark instead of speeding up.

End card (last 2 seconds, plain text on a dark background): `Live dashboard: https://nearmiss-dashboard.vercel.app  |  Code: github.com/NikhilMamilla/Road-Safety-Hackathon  |  Data: Ali, Rao, Bhaskar, Chatterjee, Zenodo, CC BY 4.0`

## If something goes wrong

Do not stop the recording. Pause for two seconds, then say one of these and repeat the sentence you got wrong from its first word. The mistake is cut out afterwards.

1. "Let me say that again."
2. "One moment, the page is loading." Use it when a page is slow; cut it out afterwards. While it loads, you can say: "The ranking is shown with its uncertainty, not as one exact order."
3. If you are running long: skip "Pick a conflict and replay it." in beat 7 and go straight to the replay. If you are still long, cut the second sentence of beat 4 and say only "The measures are standard."
4. If the live site does not open: say the same words over slides 5 and 8 of the deck, which show the same replay, map and ranking, and tell Nikhil.

## After recording

1. Cut the mistakes and join the beats. Add the end card.
2. Check the length in the file properties: **2:00 or shorter**. Do not judge it by feel.
3. Watch it once with the sound off (is it clear?) and once with only the sound.
4. Check that the dashboard badge says SIX-SITE RESULTS in every browser shot, that the address bar shows the real link, and that no private tab, name or email is visible.

## Upload

- **YouTube (unlisted):** studio.youtube.com > Create > Upload video > Visibility: **Unlisted** > Save. Copy the link.
- **Google Drive:** upload the file > right-click > Share > General access: **Anyone with the link** (Viewer) > Copy link.
- Test the link in a private (incognito) window where you are not signed in. If it plays, it is correct.
- Send the link to Nikhil. It goes into the README ("Demo video") and the Unstop form.
