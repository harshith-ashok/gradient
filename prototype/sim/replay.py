"""A stand-in model that replays content the real model wrote, taking about as long as it did."""

import json
import os
import random
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents import llm as llm_mod
from app.agents.fake_responder import DefaultResponder
from app.services import ai_config

# Seconds per call, taken from the job history of the real run (about 55 s per sub-topic).
SECONDS = {"TopicList": 75, "SubtopicList": 36, "MaterialDraft": 15, "LeveledSummaries": 18,
           "QuestionSet": 22, "PlanProposal": 7, "BlindAnswers": 8, "ocr": 20}
FOCUS = ["Revisit the questions you missed.", "Work through one example before the quiz.",
         "Check that you can explain each key point.", "A short review should be enough here."]


def wait(kind: str) -> None:
    speed = float(os.environ.get("SIM_SPEED", "1"))
    time.sleep(SECONDS.get(kind, 2) * random.uniform(0.85, 1.15) / speed)


def norm(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().lower()


def library() -> list[dict]:
    """The courses in the untouched snapshot."""
    from sim.snapshot import open_seed
    from app.models import Course, Subtopic, Topic

    with open_seed() as db:
        courses = db.scalars(select(Course).options(
            selectinload(Course.topics).selectinload(Topic.subtopics).selectinload(Subtopic.questions),
            selectinload(Course.topics).selectinload(Topic.subtopics).selectinload(Subtopic.flashcards),
            selectinload(Course.topics).selectinload(Topic.subtopics).selectinload(Subtopic.remediation),
        )).all()
        db.expunge_all()
    return courses


class ReplayLLM(llm_mod.LLM):
    def __init__(self, cfg=None) -> None:
        self.s = cfg
        self.courses = library()
        self.topics = {norm(t.title): t for c in self.courses for t in c.topics}
        self.subs = {norm(s.title): s for t in self.topics.values() for s in t.subtopics}
        self.plan = DefaultResponder()

    def _sub(self, user: str):
        title = re.search(r"Sub-topic: (.*)", user).group(1)
        sub = self.subs.get(norm(title))
        if sub is None:
            raise llm_mod.LLMError("The model server did not respond in time.")
        return sub

    def _levels(self, user: str) -> list[str]:
        return re.findall(r"^- (beginner|intermediate|advanced|expert):", user, re.M)

    def _chat(self, messages, schema, think, temperature) -> str:
        kind, user = (schema or {}).get("title", ""), messages[1]["content"]
        out = getattr(self, f"_{kind}")(user)  # unknown material fails before the wait
        wait(kind)
        return json.dumps(out)

    def _TopicList(self, user):
        body = norm(user.split("</syllabus>")[0])
        best = max(self.courses, key=lambda c: (sum(norm(t.title) in body for t in c.topics)
                                                + 3 * (norm(c.title) in body)) / max(len(c.topics), 1))
        if norm(best.title) not in body and not any(norm(t.title) in body for t in best.topics):
            raise llm_mod.LLMError("The model server did not respond in time.")
        return {"topics": [{"title": t.title, "summary": getattr(t, "summary", "") or f"Covers {t.title}."}
                           for t in best.topics]}

    def _SubtopicList(self, user):
        topic = self.topics.get(norm(re.search(r"Course topic: (.*)", user).group(1)))
        if topic is None:
            raise llm_mod.LLMError("The model server did not respond in time.")
        return {"subtopics": [{"title": s.title, "description": s.description or s.title,
                               "key_points": s.key_points}
                              for s in topic.subtopics if s.questions and s.flashcards]}  # only what was written

    def _MaterialDraft(self, user):
        sub = self._sub(user)
        rem = sub.remediation[0] if sub.remediation else None
        if not sub.flashcards or rem is None:
            raise llm_mod.LLMError("The model server did not respond in time.")
        return {"flashcards": [{"level": str(f.level), "front": f.front, "back": f.back}
                               for f in sub.flashcards if str(f.level) in self._levels(user)],
                "remediation": {"explanation": rem.explanation, "steps": rem.steps}}

    def _LeveledSummaries(self, user):
        sub = self._sub(user)
        written = {"beginner": sub.summary} | sub.summaries
        return {"summaries": [{"level": k, "paragraphs": v} for k, v in written.items()
                              if v and k in self._levels(user)]}

    def _QuestionSet(self, user):
        sub = self._sub(user)
        return {"questions": [
            {"level": str(q.level), "text": q.text, "options": q.options, "answer_index": q.answer_index,
             "explanation": q.explanation}
            for level in self._levels(user) for q in [x for x in sub.questions if str(x.level) == level][:5]]}

    def _PlanProposal(self, user):
        out = self.plan._PlanProposal(user)
        out["summary"] = "Weaker sub-topics get more time and come first within each topic."
        for i, item in enumerate(out["items"]):
            item["focus"] = FOCUS[i % len(FOCUS)]
        return out

    def _BlindAnswers(self, user):
        return self.plan._BlindAnswers(user)

    def ocr(self, image_png: bytes) -> str:
        wait("ocr")
        raise llm_mod.LLMError("The page could not be read.")

    def embed(self, texts):
        return [llm_mod._hash_embed(t) for t in texts]

    def list_models(self) -> list[str]:
        time.sleep(0.4)
        cfg = self.s
        return [m for m in (cfg.llm_model, cfg.vision_model, cfg.embed_model) if m] if cfg else []

    def health(self) -> dict:
        names = self.list_models()
        report = {"ok": True, "provider": self.s.provider, "url": self.s.base_url}
        for key, name in zip(("text_model", "vision_model", "embed_model"), names):
            report[key] = {"name": name, "available": True}
        return report


def install() -> None:
    """Every way the app builds a model now gets the replay."""
    shared = None

    def build(cfg):
        nonlocal shared
        if shared is None:
            shared = ReplayLLM(cfg)
        shared.s = cfg
        return shared

    llm_mod.build_llm = ai_config.build_llm = build
