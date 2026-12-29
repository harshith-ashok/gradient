# Gradient demo video: recording workflow

Target length: 7 to 8 minutes after editing. Lines marked **Say** are the voiceover. Read them at a calm pace.

## Before you record

### Start the app

You need [uv](https://docs.astral.sh/uv/) and Node.js. In a terminal:

```bash
cd prototype
uv run --project ../backend python run.py --reset --speed 10
```

The first start builds the web app and takes a few minutes. Then open `http://localhost:3000`.

This is the offline version of Gradient. The screens and rules are the real ones. The AI results are content that was generated earlier, and `--speed 10` shortens the waits. The voiceover says this in scene 2. Keep that line.

`--reset` puts all data back to its starting state. Use it before every new take.

### Set up the screen

- Record at 1920 x 1080, with the browser in full screen (F11, or Ctrl+Cmd+F on a Mac).
- Set browser zoom to 100%, or 125% if text looks small.
- Use a clean browser window: no bookmarks bar, no other tabs, no password manager pop-ups.
- Turn on Do Not Disturb. Keep the terminal off screen.
- Open `prototype/sim/data/syllabus-RS123.txt` in a text editor, select all and copy it. You paste it in scene 2.
- Record the screen first and the voice second. It is much easier to match them.

### Accounts

| Who | Email | Password | Portal tab |
| --- | --- | --- | --- |
| Faculty | ananya.rao@gradient.edu | faculty123 | Faculty / Management |
| New student | fatima.khan@gradient.edu | student123 | Student |
| Current student | meera.iyer@gradient.edu | student123 | Student |
| Admin | richard.hale@gradient.edu | admin123 | Faculty / Management |

## Scene 1: Introduction (0:00 to 0:30)

**Do:** Show the sign-in page. Move the mouse slowly over the two portal tabs.

**Say:** "This is Gradient, a learning platform that turns a course syllabus into a personal study path for each student. Students in one class start at different levels, but they usually get the same material at the same pace. Gradient fixes that. It has three roles: faculty, students and administrators."

## Scene 2: Faculty creates a course (0:30 to 2:30)

1. **Do:** Choose **Faculty / Management** and sign in as Ananya.
   **Say:** "We start as a faculty member. This page lists the courses I teach."
2. **Do:** Click **New course**. Type code `RS 200` and title `Rust Programming`.
3. **Do:** Open the text tab, paste the syllabus, and click **Upload and analyse**.
   **Say:** "Faculty can upload a PDF, a Word file or a scan, or paste the text. In this recording, the AI results were generated earlier and the waiting time is shortened."
4. **Do:** Wait for the topic list. Scroll through it, then keep all topics and continue.
   **Say:** "The system proposes the main topics. The faculty member decides which ones to keep."
5. **Do:** When the course editor opens, click **Generate study material for the whole course**. This takes about 4 minutes at this speed. Keep recording for 10 seconds, pause the recording, and resume when it finishes.
   **Say:** "For each sub-topic, it drafts summaries at four levels, flashcards, quiz questions and extra help. We have cut the wait here."
6. **Do:** Open one sub-topic. Scroll through the summary, flashcards and questions. Change one word, then click **Save changes**.
   **Say:** "Nothing goes to students unchecked. Faculty can edit any summary, card or question, and can also export questions to Excel."
7. **Do:** Click **Publish**.
   **Say:** "Once published, students can enrol."
8. **Do:** Click **Sign out**.

## Scene 3: A new student (2:30 to 4:45)

1. **Do:** Choose **Student** and sign in as Fatima.
   **Say:** "Now we are a new student."
2. **Do:** Click **Courses**. Point out the Rust course you published. Then open **Programming in C**.
   **Say:** "The course we just published is in the catalogue. For this demo we take Programming in C."
3. **Do:** Click **Enrol and take the pre-test**, then **Start quiz**. Answer all questions, mostly wrong. Cut the middle questions when you edit.
   **Say:** "First, a short pre-test. It shows what the student already knows."
4. **Do:** Show the results, then click **View my study plan**. Scroll through the days.
   **Say:** "From the results, Gradient builds a day-by-day plan that fits the student's time frame and daily study time. Weak areas get full study. Known areas get a short check."
5. **Do:** Open the first study task with **Open →**. Show the summary, then flip two flashcards.
   **Say:** "Each sub-topic has a summary and flashcards written for the student's level."
6. **Do:** Take the quiz and answer every question wrong on purpose. Show the message that the plan was adjusted.
   **Say:** "Here the student does badly. The level stays the same, extra help is added, and the plan is rescheduled."
7. **Do:** Go to the **Study plan**. Point at the new remediation task and the plan updates panel.
   **Say:** "The student can see exactly what changed and why. Marks and scheduling are calculated by tested code, not by the AI."
8. **Do:** Click **Sign out**.

If you pass the quiz by chance, run it again and choose different answers.

## Scene 4: A student part-way through (4:45 to 5:45)

1. **Do:** Sign in as Meera. Stay on **Dashboard** for a few seconds.
   **Say:** "Meera has been studying for a while. The dashboard shows today's tasks."
2. **Do:** Click **Progress**. Scroll through mastery by topic.
   **Say:** "Progress is tracked for every topic, and every attempt is saved."
3. **Do:** Click **Practice**, choose a sub-topic and click **Start quiz**. Show the first question only.
   **Say:** "Students can also practise any sub-topic whenever they like."
4. **Do:** Click **Sign out**.

## Scene 5: Administrator (5:45 to 7:15)

1. **Do:** Choose **Faculty / Management** and sign in as Richard. Show **Students**, then open one student.
   **Say:** "Administrators see the progress of every student and who needs attention."
2. **Do:** Click **Pass mark**. Point at the settings but do not save.
   **Say:** "They set the pass mark for all courses, or for a single course."
3. **Do:** Click **Users**, then **Roles & endpoints**.
   **Say:** "They manage accounts, and can see which role is allowed to use each part of the system."
4. **Do:** Click **Logs**, then **Issues**, then **System**.
   **Say:** "Logs, errors and system health are all in one place."
5. **Do:** Click **AI model**. Do not press any test button.
   **Say:** "The AI provider is configurable. It can run on our own server or use a hosted service."

## Scene 6: Close (7:15 to 7:45)

**Do:** Show the system components diagram (Figure 2 in the project report).

**Say:** "Gradient is built with Next.js, FastAPI and PostgreSQL. The AI drafts the content, faculty approve it, and fixed rules decide marks and study plans. Thank you."

## Editing checklist

- Cut all loading waits and most pre-test questions.
- Speed up typing to 2x if it drags.
- Add a short title card for each role: Faculty, Student, Administrator.
- Check that no notification, terminal or personal tab is visible.
- Watch it once with sound, then export as MP4 at 1080p.
- Upload it and set the link so anyone with it can view. Test the link in a private window.
