**INTERNSHIP PROJECT REPORT**

**Gradient**

An AI Tutor for Personalised Study Paths

Submitted by

[\[Member 1 Name\]]{.mark}

[\[Member 2 Name\]]{.mark}

[\[Member 3 Name\]]{.mark}

[\[Member 4 Name\]]{.mark}

[\[Member 5 Name\]]{.mark}

[\[Member 6 Name\]]{.mark}

[\[College Name\]]{.mark}

Internship at HCLTech

[\[Start Date\]]{.mark} to [\[End Date\]]{.mark}

# Certificate

This is to certify that [\[Member 1 Name\]]{.mark}, [\[Member 2
Name\]]{.mark}, [\[Member 3 Name\]]{.mark}, [\[Member 4 Name\]]{.mark},
[\[Member 5 Name\]]{.mark} and [\[Member 6 Name\]]{.mark} carried out
the project titled "Gradient: An AI Tutor for Personalised Study Paths"
during their internship at HCLTech from [\[Start Date\]]{.mark} to
[\[End Date\]]{.mark}.

[\[Signature and name of guide\]]{.mark}

# Acknowledgement

We thank HCLTech for the opportunity to work on this project.

# Contents

Abstract

1\. Introduction

2\. Users and Features

3\. Technology Stack

4\. System Design

5\. Security and Reliability

6\. Testing and Deployment

7\. Team Contributions

8\. Challenges and Learning

9\. Conclusion and Future Scope

10\. Screenshots

References

# Abstract

Gradient is a web application for study. It changes a course syllabus
into a personal study path for each student. Faculty members upload a
syllabus. The system then proposes topics and writes draft study
material. Faculty members examine the material before they publish it.

Each student does a pre-test and gets a plan that fits the available
time. A language model writes the content. Tested program code
calculates marks, levels and schedules.

# 1. Introduction

## Problem statement

The students in one course do not all start with the same knowledge. But
they usually get the same material at the same speed. A faculty member
needs much time to prepare different material for each level.

## Objectives

- Make study material from a syllabus that the college already has.

- Let faculty members control which material the students see.

- Give each student material for their level: Beginner, Intermediate,
  Advanced or Expert.

- Put the full syllabus into the time frame that the student selects.

- Show administrators the progress of students and the condition of the
  system.

# 2. Users and Features

Gradient has three types of user. Figure 1 shows the tasks of each type.
All users sign in on the same page.

![](media/image1.png){width="6.268055555555556in"
height="2.761451224846894in"}

*Figure 1. Tasks of each role*

## Faculty

A faculty member uploads a syllabus as a PDF file, Word file, text file,
scan or photo. The system proposes topics and sub-topics. It then writes
summaries for four levels, flashcards, quiz questions and help material.
The faculty member can edit this material and then publish the course.

A faculty member can also export questions to Excel and import them
again. A sub-topic can have a programming problem in C, C++ or Python.

## Students

A student selects a course and does a pre-test. The student then sets
the time frame (7 to 90 days) and the daily study time. Each sub-topic
has a summary, flashcards and a quiz.

If the student passes a quiz, the level goes up. If the student fails,
the level stays the same and the plan gets more help material. The
system saves each attempt.

## Administrators

An administrator sets the pass mark for all courses or for one course.
The administrator can see the progress of each student and control user
accounts. The administrator also selects the AI provider and examines
logs, errors and system health.

# 3. Technology Stack

Table 1 shows the tools that we used.

  ------------------ ----------------------------------------------------
  **Layer**          **Tools**

  Frontend           Next.js 16, React 19, Tailwind 4

  Backend            FastAPI, SQLAlchemy, Alembic

  Sign-in            JWT stored in httpOnly cookies

  AI                 LangGraph. By default, gpt-oss 20b and Gemma on an
                     Ollama server. An administrator can select a
                     different provider.

  Data               PostgreSQL, Redis, ChromaDB

  Deployment         Docker Compose
  ------------------ ----------------------------------------------------

*Table 1. Technology stack*

# 4. System Design

## 4.1 Components

The browser speaks only to the web application and its API path. The
FastAPI backend does the usual requests. Two other processes do the slow
work. The worker does the AI jobs, and the judge runs student programs.
Figure 2 shows the components.

![](media/image2.png){width="6.086758530183727in" height="4.3in"}

*Figure 2. System components*

The main design rule is: the AI proposes, and the rules decide. The
model does not calculate marks, mastery or levels. It does not decide if
the plan includes the full syllabus. If no model is available, faculty
members can write a course manually.

## 4.2 Data model

A course has topics, and each topic has sub-topics. Study material
belongs to a sub-topic. An enrolment keeps the data of one student:
plan, mastery and quiz history.

![](media/image3.png){width="4.032923228346457in" height="4.5in"}

*Figure 3. Main entities*

## 4.3 How the system makes a course

The API records a job and replies immediately. The worker then takes the
job, calls the model and saves the result. The browser asks for the job
progress at intervals.

![](media/image4.png){width="6.268055555555556in"
height="4.261853674540682in"}

*Figure 4. From syllabus to published course*

The job queue is a table in PostgreSQL. The worker locks the row of the
job that it takes. Thus two workers cannot take the same job.

job = db.scalar(

select(Job).where(Job.status ==
\"queued\").order_by(Job.created_at).limit(1).with_for_update(skip_locked=True)

)

if job is None:

return None

job.status, job.started_at, job.heartbeat_at = \"running\", clock.now(),
clock.now()

job.attempts += 1

db.commit()

return job

*Code 1. The worker takes a job (backend/app/services/jobs.py)*

The system examines each reply from the model against a fixed data
structure. If the reply is incorrect, the model gets one chance to
correct it. If the second reply is also incorrect, the job fails and the
system saves no content.

for attempt in range(2): \# the original try plus one repair

started = time.perf_counter()

self.last_usage = {}

try:

raw = self.\_chat(messages, json_schema, think, temperature)

except LLMError:

self.\_trace(schema.\_\_name\_\_, attempt, started, \"unreachable\")

raise

try:

out = schema.model_validate(json.loads(raw))

self.\_trace(schema.\_\_name\_\_, attempt, started, \"ok\")

return out

except (json.JSONDecodeError, ValidationError) as e:

self.\_trace(schema.\_\_name\_\_, attempt, started, \"invalid\")

last_error = str(e)\[:600\]

log.warning(\"invalid model output (attempt %d): %s\", attempt + 1,
last_error)

messages = \[

\*messages,

{\"role\": \"assistant\", \"content\": raw},

{\"role\": \"user\", \"content\": \"That JSON was invalid: \"

f\"{last_error}\\nReturn only corrected JSON that matches the
schema.\"},

\]

raise LLMError(f\"The model returned invalid output twice:
{last_error}\")

*Code 2. Check of the model reply (backend/app/agents/llm.py)*

## 4.4 Quiz marks and plan changes

Program code marks each quiz. The correct answers stay on the server
until the student sends the quiz. Figure 5 shows what occurs next.

![](media/image5.png){width="2.173409886264217in" height="6.0in"}

*Figure 5. Steps after a quiz*

A pass makes the mastery value equal to the score or higher. A fail
moves the value halfway to the score, but never decreases it.

rec.last_score = p\[\"score\"\]

if p\[\"score\"\] \>= thr:

rec.score = max(before, p\[\"score\"\])

rec.needs_review = False

rec.level = next_level(rec.level)

else:

rec.score = max(before, js_round((before + p\[\"score\"\]) / 2))

*Code 3. Update of mastery and level (backend/app/services/learning.py)*

# 5. Security and Reliability

## 5.1 Sign-in and records

- The system stops sign-in after 5 failures for one account and address,
  or 30 failures for one address, in 15 minutes.

- If Redis does not operate, users can still sign in, but this limit
  does not apply.

- Each request has an ID that shows in the logs.

- The system records the response time, token count and result of each
  model call.

- The system limits the size of uploads. It examines the file contents,
  not the file name.

## 5.2 AI providers and data

The default provider is an Ollama server. An administrator can also
select a compatible server, OpenAI, Anthropic or Google Gemini. A hosted
provider receives syllabus text and course material. The settings page
shows this warning before the administrator saves the choice. The system
encrypts the API keys in the database.

## 5.3 Student programs

Each program runs in a new container. The container has no network
connection and has limits for memory, processor and processes. The
system deletes the container after the test. The results do not change
the mastery value.

network_mode=\"none\", mem_limit=memory, memswap_limit=memory,
nano_cpus=1_000_000_000,

pids_limit=128, cap_drop=\[\"ALL\"\], cap_add=\[\"SETUID\", \"SETGID\",
\"CHOWN\", \"KILL\"\],

*Code 4. Limits of the sandbox container
(backend/app/services/judge.py)*

# 6. Testing and Deployment

## 6.1 Tests

The project has backend tests, code checks and browser tests. The
browser tests follow the tasks of students, faculty members and
administrators. The faculty test uses a false model that always gives
the same reply. This makes the test result repeatable.

## 6.2 Deployment

Docker Compose starts all the services. In production, only the web port
is open. Environment variables supply the secret values, and the demo
accounts are off. A backup script saves the database and the uploaded
files.

# 7. Team Contributions

Table 2 shows the work of each team member.

  ------------------ ----------------------------------------------------
  **Member**         **Modules and work done**

  [\[Member 1        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     

  [\[Member 2        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     

  [\[Member 3        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     

  [\[Member 4        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     

  [\[Member 5        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     

  [\[Member 6        [\[Modules built or worked on\]]{.mark}
  Name\]]{.mark}     
  ------------------ ----------------------------------------------------

*Table 2. Team contributions*

# 8. Challenges and Learning

## Too many model calls

At first, the system made 6 to 10 model calls for each sub-topic. We
changed this to 3 calls. One call now writes the questions for all
levels. We learned that the design of the requests has a large effect on
generation time.

## Errors that showed during setup

The frontend image did not build when the public folder was not there.
The upload button did not send the syllabus form. We corrected the two
errors. We learned to do a test of the full procedure in a clean
environment.

## Different changes to the same files

Two sets of changes modified the same files. We examined each conflict
and kept the correct version. For example, the health check now has a
short time limit of 3 seconds. We learned to merge changes at short
intervals.

# 9. Conclusion and Future Scope

Gradient shows that a language model can help to prepare study material.
Faculty members control what the students see. Fixed rules control the
marks.

We recommend these improvements:

- Run more than one worker, so that large courses are ready sooner.

- Let the results of programming problems change the mastery value.

- Add a second check of generated questions that does not make
  generation much slower.

- Send reminders to students who do not complete the tasks of the day.

- Add support for study material in more languages.

# 10. Screenshots

![](media/image6.png){width="5.722352362204725in" height="3.8in"}

*Figure 6. Sign-in page*

![](media/image7.png){width="5.722352362204725in" height="3.8in"}

*Figure 7. Syllabus upload*

![](media/image8.png){width="5.722352362204725in" height="3.8in"}

*Figure 8. Course editor*

![](media/image9.png){width="5.722352362204725in" height="3.8in"}

*Figure 9. Course catalogue*

![](media/image10.png){width="5.722352362204725in" height="3.8in"}

*Figure 10. Student dashboard*

![](media/image11.png){width="5.722352362204725in" height="3.8in"}

*Figure 11. Study plan with the record of changes*

![](media/image12.png){width="5.722352362204725in" height="3.8in"}

*Figure 12. Sub-topic summary*

![](media/image13.png){width="5.722352362204725in" height="3.8in"}

*Figure 13. Quiz*

![](media/image14.png){width="5.722352362204725in" height="3.8in"}

*Figure 14. Progress and mastery*

![](media/image15.png){width="5.722352362204725in" height="3.8in"}

*Figure 15. Administrator view of student progress*

![](media/image16.png){width="6.268055555555556in"
height="1.390449475065617in"}

*Figure 16. AI model settings*

![](media/image17.png){width="5.722352362204725in" height="3.8in"}

*Figure 17. System health and job queue*

# References

- Project repository: https://github.com/harshith-ashok/gradient
