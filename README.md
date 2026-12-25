<p align="center"><img src="static/img/logo.svg" width="96" alt="PadhaiDost logo"></p>

# PadhaiDost: free learning for every student

**Live app:** https://four-learningversity.onrender.com (free Render plan, so the first visit after a quiet spell can
take about a minute)

PadhaiDost ("study friend") is a free learning hub for students in India, in **English, हिन्दी and اردو**. It brings
together checked practice questions from Class 1 to entrance exams, timed mock tests with certificates anyone can verify,
a study planner, flashcards, first lessons in reading and numbers, an AI tutor that gives hints instead of answers,
doubts answered by verified teachers, free tutor sessions, scholarships and free courses. It started as
*LearningVersity*, and every old page and JSON endpoint still works.

A product of **[Ibtidaa Tech](https://ibtidaatech.com)**, *From Beginning to Impact*. Part of the Ibtidaa Tech SDG series
with [SubsidySaathi](https://one-subsidy-awareness-app.onrender.com), [RotiBank](https://rotibank.onrender.com) and
[SehatDost](https://three-goodhealthhub.onrender.com).

| Home | Instant answer checking | Study planner |
|---|---|---|
| ![Home](docs/screenshots/home.jpg) | ![Practice](docs/screenshots/practice.jpg) | ![Planner](docs/screenshots/planner.jpg) |

| Education data | Scholarships in Urdu | First lessons | Hindi on a phone |
|---|---|---|---|
| ![Data](docs/screenshots/data.jpg) | ![Scholarships](docs/screenshots/scholarships-ur.jpg) | ![Learn](docs/screenshots/learn.jpg) | ![Mobile](docs/screenshots/mobile-home.jpg) |

## Features

### Practise and test
- **305 checked questions** in English, Hindi and Urdu, each with an explanation: Class 1-5 (maths, EVS, English),
  Class 6-8 and 9-10 (maths, science, social science, English), Class 11-12 and entrance (physics, chemistry, biology,
  maths), and general knowledge, digital skills and money basics. Options are shuffled every time, so the right answer
  is never always in the same place.
- **Instant checking**: tap an option and see right or wrong with the explanation straight away.
- **Daily challenge**: five questions a day, the same for everyone at a level, with a day streak and badges.
- **Mock tests**: 20 questions in 20 minutes with a timer that submits by itself. Score 60% or more while signed in and
  you get a **PDF certificate with a code anyone can check** at `/verify`.
- **AI practice** on any topic, with the checked bank as a fallback, and extra GK from **[Open Trivia DB](https://opentdb.com)** (CC BY-SA 4.0).
- **Printable worksheets** (PDF) with an optional answer key, in all three languages.

### Learn on your own
- **AI tutor** with three modes: explain, just a hint, or check my working. It is built to help you think, not to hand
  over homework. If a message shows distress, it shows Tele-MANAS 14416 and CHILDLINE 1098 instead of an answer.
- **Study planner**: tasks with due dates, a focus (Pomodoro) timer, recent scores, a 7-day strip and badges.
- **Flashcards** with spaced review (Leitner boxes): ready decks (state capitals, elements, tables, everyday words) and
  your own decks.
- **First lessons** (foundational literacy and numeracy): English, Hindi and Urdu letters with example words, numbers
  1-20 in three languages and scripts, a counting game, a sums game and read-aloud sentences, all with sound.
- **Languages**: common words and the phrase of the day in three languages with sound, plus free ways to learn others.
- The planner, flashcards, scores and first lessons **work offline** and **stay on the phone**. Signed-in learners can
  keep a private synced copy and delete it any time.

### Help from people
- **Doubt board**: anyone can ask (guests too), but only **verified teachers** can answer. Learners mark the answer that
  helped.
- **Free tutor sessions** by video, phone or at a public learning centre, offered by verified teachers, with booking,
  reminders, chat and a tutor certificate of hours given.
- **Class quizzes**: teachers build a quiz from the bank or their own questions, share a 6-letter join code, see results
  and download them as CSV. Try the sample code **DEMO42**.
- **Study circles**: moderated groups to revise together. Circles started by learners are checked first.
- **Books and devices**: give textbooks, stationery, phones, tablets or laptops to verified NGOs and schools. Devices must
  be wiped first, and a 4-digit handover code confirms delivery.
- **Teacher hub**: answer doubts, offer sessions, add questions to the bank (admin-reviewed) and print worksheets.

### Find the way forward
- **Scholarships**: 15 government, private and study-abroad scholarships (NSP, AICTE Pragati and Saksham, INSPIRE-SHE,
  PM YASASVI, Chevening, Fulbright-Nehru and more), filtered by level, group and family income, with deadline reminders
  and state portals. Links go only to official pages, with the date the details were checked.
- **Free courses and e-libraries**: SWAYAM, NPTEL, DIKSHA, NCERT, e-Pathshala, NIOS, NDLI and more.
- **Careers and exams**: streams after Class 10 and 12 and an entrance-exam calendar (JEE, NEET, CUET, CLAT, NDA...).
- **Education data**: literacy and schooling rates for India and its neighbours, live from the World Bank, plus literacy
  of every state from Census 2001 and 2011.

### Child safety
Learners under 18 tick one box at sign-up. After that their phone number is never asked or shown, a tutor session needs
a parent or guardian to know about it, and contact happens only through booking chat. Phone numbers are blocked in
chats with under-18 learners, in doubts and in circles. Only checked teachers (UDISE code or staff ID) can answer or
tutor, under-18 accounts cannot apply to be teachers, and anything can be reported. Items with three reports are hidden
until the admin looks, and the admin can read a reported booking chat and block accounts.

### Platform
English, Hindi and Urdu (right-to-left) on every page, light and dark themes, an installable PWA, email alerts, a JSON
API, an MCP server, an impact page and shared IbtidaaSDG Firestore storage (SQLite for local runs).

## UN Sustainable Development Goals

PadhaiDost is built for the four goals it fits best:

- **SDG 4: Quality Education.** This is the core of the app. Target 4.1 (free primary and secondary education of good
  quality) is served by the free practice bank, mock tests, tutor sessions and class quizzes. Target 4.6 (literacy and
  numeracy for all) is served by the first lessons, read-aloud and three scripts. Target 4.3 (equal access to higher
  education) and target 4.b (scholarships) are served by the scholarship finder and the exam calendar. Target 4.4
  (skills for work) is served by the digital skills and money questions and the free course finder. Target 4.c
  (qualified teachers) is served by teacher tools, worksheets and the verified teacher network.
- **SDG 5: Gender Equality.** Target 5.1 (end discrimination against women and girls) is served by scholarships for
  girls and women (AICTE Pragati, INSPIRE-SHE, CSSS). Target 5.b (technology that empowers women) is served by safe,
  moderated tutoring and learning that works on a shared phone. The data page shows literacy for women and men side by
  side.
- **SDG 10: Reduced Inequalities.** Target 10.2 (inclusion of all) is served by three languages, offline use,
  low-data pages and printable worksheets. Donated books and devices go through verified NGOs to students who lack them,
  and there are scholarships for SC, ST, OBC and students with disability.
- **SDG 17: Partnerships for the Goals.** Target 17.17 (partnerships between public, private and civil society) is
  served by teachers, NGOs, schools and volunteers working through one platform. The open JSON API and MCP server let
  other apps and AI assistants reuse the questions and the scholarship, course and data tools.

## Run it on your computer

Python 3.11, 3.12 or 3.13.

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python app.py
```

Open http://127.0.0.1:5000. On a first run with an empty database the app adds a few clearly marked samples: a teacher,
two doubts, two tutor sessions, a study circle, a donation and the class quiz **DEMO42**
(`PADHAIDOST_NO_SAMPLES=1` turns that off).

Tests and lint:

```bat
python -m pytest -q
ruff check --select E,F,W,B,I --ignore E501 --line-length 120 .
```

## Permanent data with Firebase (shared IbtidaaSDG project)

Render's free disk is wiped whenever the app sleeps or redeploys, so SQLite data does not last there. PadhaiDost
switches to **Firestore** by itself when `FIREBASE_SERVICE_ACCOUNT` is set. The Ibtidaa Tech SDG apps share **one
Firebase project, `ibtidaasdg`**, and each app keeps its own folder (`apps/padhaidost/...`), so nothing mixes. A
learner's synced planner and flashcards are stored only when they turn on sync, under `apps/padhaidost/records/<user id>`.

```bat
npm install -g firebase-tools
:: Google Cloud CLI: https://cloud.google.com/sdk/docs/install
python scripts\firebase_setup.py --project-id ibtidaasdg --apps padhaidost
```

The script signs you in, uses the existing project, makes sure Firestore and its locked rules are in place, creates the
PadhaiDost web app and a server key, adds `four-learningversity.onrender.com` for Google sign-in, and writes the Render
variables to `firebase-setup\render_env_padhaidost.txt` (private, in `.gitignore`). Paste that file into Render
(**Environment → Add from .env**). If gcloud says `invalid_grant`, run `gcloud auth login` and run the script again.

The admin is the Google account in `PADHAIDOST_ADMIN_EMAILS` (default `khurramrashid0786@gmail.com`). Admin rights need a
Google sign-in verified by Firebase, so nobody can claim them with a password account.

## Settings (all optional)

| Variable | What it does |
|---|---|
| `FIREBASE_SERVICE_ACCOUNT` | Service-account JSON (plain or base64): turns on Firestore and Google sign-in checks |
| `FIREBASE_WEB_CONFIG` | Web app config JSON: shows the *Continue with Google* button |
| `PADHAIDOST_ADMIN_EMAILS` | Admin Google accounts, comma separated |
| `PADHAIDOST_SMTP_USER`, `PADHAIDOST_SMTP_PASSWORD` | Turns on email alerts (for Gmail, use an app password) |
| `PADHAIDOST_SMTP_HOST`, `PADHAIDOST_SMTP_PORT`, `PADHAIDOST_SMTP_FROM` | SMTP server (default Gmail, port 465) |
| `SECRET_KEY` | Session key (otherwise one is generated and stored with the data) |
| `PADHAIDOST_APP_URL` | Public address, if not on Render (Render's own address is picked up by itself) |
| `PADHAIDOST_NO_SAMPLES=1` | Do not add sample data to an empty database |
| `PADHAIDOST_DB` | Path of the local SQLite file |
| `POLLINATIONS_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN`, `GROQ_API_KEY` | Faster or more reliable AI tutor (free tiers; works without any) |
| `PADHAIDOST_AI_OFFLINE=1` | Turn the AI tutor off (the question bank still answers) |
| `PADHAIDOST_*_PER_HOUR` | Per-visitor limits (AI, checks, data, PDF, posts, sign-in, sync) |

## Deploy on Render

Nothing changes in the existing service: build `pip install -r requirements.txt`, start `gunicorn app:app`.
`gunicorn.conf.py` runs one process with eight threads (the data cache lives in that process), and `.python-version`
pins Python 3.12. Push to `main` and Render redeploys.

## JSON API

All GET endpoints allow cross-origin use. Add `lang=hi` or `lang=ur` for Hindi or Urdu text.

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | App name, version, number of questions |
| GET | `/api/questions?level=m&subject=maths&n=10` | Practice questions (shuffled options, each with its original index `i`; no answers) |
| POST | `/api/check` | `{"answers": {"m-ma-04": 1}}` or `{"id": "m-ma-04", "i": 1}`: score and explanations |
| GET | `/api/daily?level=s` | Today's daily challenge |
| GET | `/api/scholarships?level=ug&group=girls&income=4`, `/api/scholarships/<slug>` | Scholarships with official links |
| GET | `/api/courses?level=s&in=hi`, `/api/exams`, `/api/careers` | Free courses, exam calendar, career paths |
| GET | `/api/data/adult?countries=IND,WLD`, `/api/states` | World Bank indicators, state literacy (Census) |
| GET | `/api/verify/<code>` | Check a certificate |
| POST | `/api/tutor`, `/api/practice/ai` | AI tutor and AI practice (rate-limited) |
| GET | `/api/decks` | Ready flashcard decks |
| GET, POST | `/get-questions`, `/ask-question`, `/submit-reply` | The old LearningVersity doubt endpoints (still work) |

## MCP server

```bat
python mcp_server.py           :: stdio, for Claude Desktop and other MCP clients
python mcp_server.py --http    :: Streamable HTTP on http://127.0.0.1:8000/mcp
```

Tools (read only): `practice_questions`, `check_answers`, `daily_challenge`, `find_scholarships`, `free_courses`,
`exam_calendar`, `career_paths`, `literacy_data`, `state_literacy`, `verify_certificate`, `impact_stats`. Claude Desktop
config:

```json
{"mcpServers": {"padhaidost": {"command": "python", "args": ["C:\\path\\to\\4_LearningVersity\\mcp_server.py"]}}}
```

## Project structure

```
app.py, mcp_server.py      entry points (gunicorn app:app)
padhaidost/
  quiz.py                  question engine: shuffle, grading, daily set, streaks, signed mock-test tokens, join codes
  content.py               loads the question bank, scholarships, courses, exams, careers, literacy and lessons
  services.py              accounts, verification, doubts, tutoring, donations, class quizzes, circles, moderation
  web.py                   pages, old LearningVersity routes, API, PWA
  store.py                 SQLite or Firestore with an in-memory cache
  ai.py, llm.py            AI tutor and AI practice with safety checks (Pollinations, Cloudflare, Groq)
  edudata.py, pdf.py, alerts.py, guard.py, i18n.py, i18n_text.py (+ _t1-_t4.py), samples.py, config.py, mcp_server.py
data/                      questions (EN/HI/UR), scholarships, courses, exams, careers, literacy, lessons, decks
templates/, static/        pages, CSS, JS (app.js, tools.js, sw.js), icons
scripts/firebase_setup.py  shared IbtidaaSDG Firebase setup for this app
tests/                     pytest suite
```

## Sources (checked 21 December 2026)

National Scholarship Portal, AICTE, DST INSPIRE, NTA (JEE Main 2027 dates), MoE SWAYAM, NCERT, NIOS, National Digital
Library of India, World Bank Open Data (UNESCO Institute for Statistics), Census of India 2001 and 2011 (Economic Survey
2017-18). Scholarship rules and exam dates change, so always confirm on the official page before applying.

## Disclaimer

PadhaiDost is not a government website and does not award scholarships. AI answers can be wrong, so check important
facts with a textbook or teacher. Volunteer tutors are checked by an admin, but parents and guardians should stay
involved in every session with a learner under 18.

## Credits

Built by **Khurram Rashid**, Founder & CEO of **Ibtidaa Tech**.
[ibtidaatech.com](https://ibtidaatech.com) · [GitHub](https://github.com/khurramrashidd) ·
[LinkedIn](https://linkedin.com/in/khurramrashidd)

## Licence

© 2026 Ibtidaa Tech. All rights reserved. The code is here to read. To use, copy or change it, ask ibtidaatech@gmail.com
first. Parts made by others keep their own licences. See [LICENSE](LICENSE).
