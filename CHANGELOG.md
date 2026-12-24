# Changelog

## 1.0.0 (21 Dec 2026): LearningVersity becomes PadhaiDost

Rebuilt from LearningVersity by Ibtidaa Tech. Same repo, same Render service and address; every old page still opens
(`/`, `/home`, `/courses`, `/quizzes`, `/scholarships`, `/portal`, `/resources`, `/languages`, `/literacy-tracker`,
`/contact`, `/about`) and the old JSON endpoints keep their shapes (`POST /ask-question`, `GET /get-questions`,
`POST /submit-reply`, which now needs a verified teacher).

### Added
- 305 checked practice questions in English, Hindi and Urdu with explanations, from Class 1 to entrance exams plus GK,
  digital skills and money basics; shuffled options and instant checking.
- Daily challenge with streaks and badges; 20-minute mock tests with a self-submitting timer and verifiable PDF
  certificates; AI practice on any topic; Open Trivia DB GK; printable worksheets with answer keys.
- AI tutor (explain, hint, check my working) that points to Tele-MANAS and CHILDLINE when a message shows distress.
- Study planner with tasks, focus timer, scores and streak; flashcards with spaced review; first lessons in letters,
  numbers, counting, sums and reading with sound; everyday words in three languages.
- Doubt board answered only by verified teachers (UDISE code or staff ID); free tutor sessions with booking, chat,
  reminders and tutor certificates; class quizzes with join codes and CSV results; moderated study circles; book and
  device donations to verified NGOs and schools with handover codes; teacher hub with admin-reviewed questions.
- Child safety: under-18 accounts never share a phone number, sessions need a guardian to know, phone numbers are
  blocked in their chats and in public posts, reports hide items, and the admin can read reported booking chats.
- Scholarship finder (15 schemes, filters, state portals, deadline reminders), free courses and e-libraries, careers
  and an entrance exam calendar, World Bank education data and Census state literacy.
- Accounts with password or Google sign-in; admin by verified Google email; optional private sync of the planner and
  flashcards; English, Hindi and Urdu; PWA with offline pages; email alerts; impact page; JSON API; MCP server; shared
  IbtidaaSDG Firestore (`apps/padhaidost/...`) with SQLite for local runs.
- New logo, icons and Ibtidaa Tech theme; pytest suite.

### Removed
- `portal.db` (data now lives in Firestore or a local SQLite file that git ignores), the old `static/css/style.css`,
  and the `home.html` and `literacy_tracker.html` templates (replaced by new pages).

### Licence update, December 2026

- Gemini removed: its terms do not allow apps that people under 18 are likely to use.
- Open Trivia DB credited with its licence (CC BY-SA 4.0).
