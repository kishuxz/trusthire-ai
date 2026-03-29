# 🚀 TrustHire AI

> Rethinking hiring — from resume-based filtering to real work-based evaluation.

---

## 💡 Problem

Today, **73% of resumes are rejected by ATS systems** — often unfairly.  
Not because candidates lack skills, but because they don’t match keywords.

At the same time, thousands of developers with **real, high-quality projects on GitHub** are ignored.

👉 Hiring is broken — it evaluates *what you say*, not *what you’ve built*.

---

## 🧠 Solution — TrustHire AI

We built **TrustHire AI**, an explainable, bias-aware hiring platform that evaluates candidates based on their **actual work**.

### 🔹 For Candidates
- Connect GitHub in one click
- Automatically extract:
  - Projects
  - Skills
  - Technologies used
- Generate a **complete profile from real work**

### 🔹 For Recruiters
- Post a job description
- Get a **ranked shortlist of candidates**
- See:
  - Skill match
  - Evidence from projects
  - Missing skills

---

## ✨ What Makes It Different

Instead of saying:
> “Candidate scored 91”

We show:
- ✅ Python → Strong (from real projects)
- ✅ Kafka → Verified usage
- ❌ AWS → Missing

👉 **Explainable, transparent hiring — not a black box**

---

## ⚙️ How It Works (Scoring & Ranking)

We use a **multi-layer AI scoring system**:

### 1. Job Understanding
- Extract structured requirements from job descriptions
- Identify:
  - Required skills
  - Optional skills
  - Role expectations

### 2. Candidate Understanding
- Analyze GitHub repositories
- Extract:
  - Real project usage
  - Technologies implemented
  - Contextual skill signals

### 3. Skill Scoring (Core Innovation)

Each skill is evaluated on:

- **Presence** → Does the skill exist?
- **Strength** → Depth of usage (basic vs real implementation)
- **Evidence** → Linked to actual project/code

### 4. Weighted Scoring

- Required skills → Higher weight
- Strong evidence → Higher score
- Weak mentions → Lower score

👉 Final score: **0–100**

---

## 📊 Ranking System

Candidates are grouped into:

- 🟢 **Top Match**
- 🟡 **Strong Match**
- 🟠 **Moderate Match**
- 🔴 **Low Match**

👉 Recruiters can focus instantly on the best candidates  
👉 While still seeing *why* each candidate is ranked

---

## 📄 Additional Features

### 📌 Recruiter Report
- Decision-ready candidate insights
- Skill breakdown + evidence
- Interview focus suggestions

### 📌 Candidate Prep Guide
- Why you were selected
- Which projects mattered
- What to prepare for interviews

---

## 🏗️ Tech Stack

### Backend
- FastAPI
- LangGraph (AI pipelines)
- Supabase
- Qdrant (vector DB)
- Upstash Redis

### AI/ML
- Sentence Transformers
- Semantic Search
- LLM-based reasoning
- Explainability layer

### Frontend
- Next.js
- TypeScript
- Tailwind CSS

---

## 🧩 System Design

- End-to-end AI pipeline:
  - Ingestion → Parsing → Embedding → Matching → Ranking → Explanation
- Designed for:
  - Explainability
  - Fairness
  - Real-world usability

---

## 🌍 Impact

This project aligns with:

- **Economic Empowerment**
- **Education**
- **Fair hiring practices**

👉 We give opportunities based on **what people can do**, not just what they write.

---

## 🚀 Project Structure

```

trusthire-ai/
├── trusthire-backend/   # FastAPI + AI pipelines
├── trusthire-frontend/  # Next.js frontend

```

---

## ⚡ Setup

### Backend

```bash
cd trusthire-backend
pip install -r requirements.txt
uvicorn main:app --reload
```

### Frontend

```bash
cd trusthire-frontend
npm install
npm run dev
```

---

## 🎯 Demo

Deployment optional for hackathon.

---

## 🏁 Conclusion

TrustHire transforms hiring from a **resume-based filter** into a
👉 **real work-based opportunity system**

Making hiring:

* Fair
* Explainable
* Transparent
* Skill-driven

---

## 🙌 Team

Built during a hackathon to rethink hiring with AI.
