Gradient

General overview: architecture, workflows and use of AI. December 2026

Gradient is a learning platform that turns a course syllabus into a
personal study path for each student. Faculty upload a syllabus and
review the drafted course. Students take a pre-test and follow a plan
that changes with their quiz results. Admins manage accounts, settings
and system health.

**Contents**

> 1\. Architecture
>
> 2\. Interface workflows
>
> 3\. Code workflows
>
> 4\. Use of AI
>
> 5\. Running and testing

# 1. Architecture

The system runs as a set of Docker containers. The browser talks only to
the web application and its /api path. Slow work, namely AI generation
and running student code, is queued in PostgreSQL and picked up by
separate processes, so web requests are not held up.

![System
components](media/image1.png "System components"){width="5.833333333333333in"
height="4.125in"}

Figure 1. System components

Table 1. Components

  -------------------------------------------------------------------------
  **Component**   **Technology**         **Responsibility**
  --------------- ---------------------- ----------------------------------
  Frontend        Next.js 16, React 19,  Pages for all three roles and
                  Tailwind 4             session checks

  Backend         FastAPI, SQLAlchemy,   REST API, authentication, grading
                  Alembic                and planning rules

  Worker          Python, LangGraph      Runs AI jobs one at a time

  Judge           Python, Docker         Runs coding submissions in a
                                         sandbox

  Database        PostgreSQL 16          Application data, job queue, logs
                                         and issues

  Cache           Redis 7                Sign-in throttling and service
                                         state

  Vector store    ChromaDB               Syllabus passages for retrieval
  -------------------------------------------------------------------------

## 1.1 Repository layout

backend/ FastAPI app, agents, migrations, tests

frontend/ Next.js app and browser tests

infra/ Docker Compose files and backup script

docs/ Development notes and demo scenarios

prototype/ Original Vue prototype, kept for reference

## 1.2 Data model

A course is a tree of topics and sub-topics, and study material hangs
off each sub-topic. An enrolment holds everything specific to one
student: plan, mastery and quiz history. The diagram shows the main
tables only.

![Main
entities](media/image2.png "Main entities"){width="4.479166666666667in"
height="5.0in"}

Figure 2. Main entities

# 2. Interface workflows

![What each role
does](media/image3.png "What each role does"){width="6.25in"
height="2.75in"}

Figure 3. What each role does

All users sign in on one page and choose the student portal or the
faculty and management portal.

![Sign-in
page](media/image4.png "Sign-in page"){width="5.833333333333333in"
height="3.875in"}

Figure 4. Sign-in page

## 2.1 Student

1.  Choose a course from the catalogue and enrol.

2.  Take the pre-test, which covers every sub-topic.

3.  Receive a study plan fitted to a chosen time frame (7 to 90 days)
    and daily study time.

4.  For each sub-topic, read the summary, review the flashcards and take
    the quiz.

5.  Follow the updated plan. Practise any sub-topic on demand and track
    progress.

![Course
catalogue](media/image5.png "Course catalogue"){width="5.833333333333333in"
height="3.875in"}

Figure 5. Course catalogue

![Student dashboard with the agenda for the
day](media/image6.png "Student dashboard with the agenda for the day"){width="5.833333333333333in"
height="3.875in"}

Figure 6. Student dashboard with the agenda for the day

![Study plan, with a log of why it
changed](media/image7.png "Study plan, with a log of why it changed"){width="5.833333333333333in"
height="3.875in"}

Figure 7. Study plan, with a log of why it changed

![Sub-topic summary written for the current
level](media/image8.png "Sub-topic summary written for the current level"){width="5.833333333333333in"
height="3.875in"}

Figure 8. Sub-topic summary written for the current level

![Flashcards](media/image9.png "Flashcards"){width="5.833333333333333in"
height="3.875in"}

Figure 9. Flashcards

![Quiz](media/image10.png "Quiz"){width="5.833333333333333in"
height="3.875in"}

Figure 10. Quiz

![On-demand
practice](media/image11.png "On-demand practice"){width="5.833333333333333in"
height="3.875in"}

Figure 11. On-demand practice

![Progress and mastery by
topic](media/image12.png "Progress and mastery by topic"){width="5.833333333333333in"
height="3.875in"}

Figure 12. Progress and mastery by topic

## 2.2 Faculty

1.  Open New course and upload a PDF, Word file, text file, scan or
    photo, or paste text.

2.  Wait while the syllabus is read, then choose which topics to keep.

3.  Generate study material for the whole course or one sub-topic.

4.  Review and edit summaries, flashcards and questions. Questions can
    be exported to and imported from Excel.

5.  Publish the course. Students see nothing until this step.

![Faculty course
list](media/image13.png "Faculty course list"){width="5.833333333333333in"
height="3.875in"}

Figure 13. Faculty course list

![Syllabus
upload](media/image14.png "Syllabus upload"){width="5.833333333333333in"
height="3.875in"}

Figure 14. Syllabus upload

![Course
editor](media/image15.png "Course editor"){width="5.833333333333333in"
height="3.875in"}

Figure 15. Course editor

![Editing quiz
questions](media/image16.png "Editing quiz questions"){width="5.833333333333333in"
height="3.875in"}

Figure 16. Editing quiz questions

![Progress of enrolled
students](media/image17.png "Progress of enrolled students"){width="5.833333333333333in"
height="3.875in"}

Figure 17. Progress of enrolled students

## 2.3 Admin

Admins see every student, set the pass mark globally or per course,
manage accounts, select the AI model, and inspect logs, errors and
service health.

![Progress across all
students](media/image18.png "Progress across all students"){width="5.833333333333333in"
height="3.875in"}

Figure 18. Progress across all students

![Pass mark
settings](media/image19.png "Pass mark settings"){width="5.833333333333333in"
height="3.875in"}

Figure 19. Pass mark settings

![User
management](media/image20.png "User management"){width="5.833333333333333in"
height="3.875in"}

Figure 20. User management

![Endpoints, permitted roles and recent
traffic](media/image21.png "Endpoints, permitted roles and recent traffic"){width="5.833333333333333in"
height="3.875in"}

Figure 21. Endpoints, permitted roles and recent traffic

![Request and event
logs](media/image22.png "Request and event logs"){width="5.833333333333333in"
height="3.875in"}

Figure 22. Request and event logs

![System health and AI job
queue](media/image23.png "System health and AI job queue"){width="5.833333333333333in"
height="3.875in"}

Figure 23. System health and AI job queue

# 3. Code workflows

## 3.1 A request from browser to database

1.  frontend/proxy.ts checks the session on each page request, refreshes
    an expired access token and redirects users who are in the wrong
    area.

2.  Server components and client code call the API through a typed
    client generated from the OpenAPI schema.

3.  Routers in backend/app/api/ enforce the role and validate input.

4.  Services in backend/app/services/ hold the rules and use the models
    in backend/app/models/.

Sessions are JSON Web Tokens in httpOnly cookies. After changing a
route, make openapi regenerates the contract and the frontend types, and
CI fails if they are out of date.

Table 2. Where to look

  -----------------------------------------------------------------------
  **Path**                       **Contents**
  ------------------------------ ----------------------------------------
  app/api/                       Route handlers: auth, student, faculty,
                                 admin, coding, AI

  app/services/learning.py       Enrolment, quizzes, grading and plan
                                 updates

  app/services/planner.py        Pure scheduling logic

  app/services/pipeline.py       Handlers for the AI jobs

  app/agents/                    Model access, prompts, graphs and output
                                 checks

  app/worker.py, app/judge.py    Background processes
  -----------------------------------------------------------------------

## 3.2 Course creation

The API only records a job and returns. The worker claims it, calls the
model and saves the result, while the browser polls the job for
progress.

![From syllabus to published
course](media/image24.png "From syllabus to published course"){width="5.625in"
height="3.8229166666666665in"}

Figure 24. From syllabus to published course

Jobs are claimed with a row lock, so two workers never take the same
one:

select(Job).where(Job.status == \"queued\")

.order_by(Job.created_at).limit(1)

.with_for_update(skip_locked=True)

## 3.3 Quiz grading and plan adaptation

Grading never involves the model. Correct answers stay on the server
until a quiz is submitted. A sub-topic quiz has up to four questions;
the pre-test and topic quizzes take up to two per sub-topic.

![What happens after a
quiz](media/image25.png "What happens after a quiz"){width="2.4166666666666665in"
height="6.666666666666667in"}

Figure 25. What happens after a quiz

A passed quiz raises mastery to at least the score. A failed one moves
it halfway towards the score only if that raises it. In learning.py:

if p\[\"score\"\] \>= thr:

rec.score = max(before, p\[\"score\"\])

rec.needs_review = False

rec.level = next_level(rec.level)

else:

rec.score = max(before, js_round((before + p\[\"score\"\]) / 2))

## 3.4 Coding challenges

Faculty can attach C, C++ or Python problems to a sub-topic. Each
submission runs in a new container with no network, limited memory,
processor time and process count, and is deleted afterwards. Hidden test
data is never sent to the student. Results do not affect mastery.

![Code submission
path](media/image26.png "Code submission path"){width="6.25in"
height="0.5729166666666666in"}

Figure 26. Code submission path

# 4. Use of AI

The model drafts and proposes. Code decides. Faculty review all course
content before students see it.

Table 3. Where the model is called

  ---------------------------------------------------------------------------
  **Step**         **What the model does**              **Code location**
  ---------------- ------------------------------------ ---------------------
  Reading scans    Transcribes images and PDF pages     agents/ingest.py
                   without a text layer                 

  Retrieval        Embeds syllabus chunks; keyword      agents/retrieval.py
                   matching is the fallback             

  Topics           Proposes topics and sub-topics       agents/syllabus.py

  Study material   Writes summaries, flashcards,        agents/content.py
                   remediation and questions            

  Answer check     Answers each new question without    agents/content.py
                   seeing the key                       

  Study planning   Proposes minutes, order, starting    agents/planning.py
                   level and focus                      
  ---------------------------------------------------------------------------

Table 4. Model proposals and code decisions

  -----------------------------------------------------------------------
  **Model (drafts or proposes)**      **Code (always has the final say)**
  ----------------------------------- -----------------------------------
  Topics, sub-topics and study        Grading, mastery, levels and pass
  material                            mark

  Quiz questions with explanations    Which questions a student receives

  Study minutes and order within a    No task is dropped; the plan is
  topic                               fitted to the time frame
  -----------------------------------------------------------------------

## 4.1 Reading the syllabus

![Text extraction
graph](media/image27.png "Text extraction graph"){width="5.416666666666667in"
height="1.5in"}

Figure 27. Text extraction graph

## 4.2 Generating study material

Each sub-topic passes through a LangGraph pipeline. It retrieves
relevant syllabus passages, writes the material, then checks the
questions. A question is dropped if the model, answering blind,
disagrees with the answer key.

![Study material graph, run once per
sub-topic](media/image28.png "Study material graph, run once per sub-topic"){width="1.5625in"
height="4.479166666666667in"}

Figure 28. Study material graph, run once per sub-topic

Content is produced for four levels: beginner, intermediate, advanced
and expert. Existing content is not overwritten unless faculty ask for
replacement.

## 4.3 Study planning

A rule-based plan is built immediately, so the student never waits. The
model then suggests adjustments in a background job. Starting levels are
limited by the pre-test score:

def allowed_levels(score, pass_mark):

if score \>= pass_mark:

return (\"intermediate\", \"advanced\")

if score \>= pass_mark / 2:

return (\"beginner\", \"intermediate\")

return (\"beginner\",)

The scheduler keeps 15% of the time frame free for retakes and shortens
study sessions, to no less than 10 minutes, when the work does not fit.
If it still does not fit, the student is told the daily time required.
If the model is unavailable, the rule-based plan stays.

## 4.4 Safeguards

- Every structured reply is validated against a schema. An invalid reply
  is returned to the model for correction before the job fails.

- Syllabus text is wrapped in tags and marked as untrusted, so
  instructions inside an uploaded file are treated as data.

- Each call is logged with latency, token counts and outcome.

- Saved API keys are encrypted and never returned to the browser.

## 4.5 Choosing a model

An admin selects the provider on the AI model page: Ollama, any
OpenAI-compatible server, or a hosted API such as OpenAI or Google
Gemini. A change applies from the next model call. Hosted providers
receive syllabus text and generated material. A deterministic fake
provider is used in tests.

![Text, vision and embedding model
settings](media/image29.png "Text, vision and embedding model settings"){width="5.833333333333333in"
height="1.2916666666666667in"}

Figure 29. Text, vision and embedding model settings

# 5. Running and testing

Docker is required. A model server is needed only for the AI features.

make up \# build and start all services

make ai-check \# check the model server and models

make test \# backend tests

make lint \# backend linter

make e2e \# browser tests (stack must be running)

make down \# stop

The application is then available at http://localhost:3000. Demo
accounts, listed on the sign-in page, exist only when DEMO_MODE is on.
The production Compose file turns it off, requires secrets from the
environment and expects an HTTPS reverse proxy in front.
