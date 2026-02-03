# 🧠 AutoSuggestion Code Quiz Platform

A web-based interactive code quiz platform built with **FastAPI**, **Firebase**, and **WebSockets**. It allows instructors to create AI-powered line-by-line Python coding quizzes, and enables students to answer questions and receive feedback in real-time.

---

## 🚀 Features

- 👨‍🏫 Instructor quiz creation portal  
- 🧠 AI-generated code and distractors  
- 👨‍🎓 Student login with access control  
- ✍️ Syntax-highlighted code quiz interface (Prism.js)  
- 🔁 Real-time per-line code question delivery via WebSocket  
- 🔒 Secure attempt tracking and Firebase data logging  

---

## 🧰 Tech Stack

- **Backend**: FastAPI + WebSocket + Jinja2 Templates  
- **Frontend**: HTML, CSS (Prism.js), Vanilla JS  
- **Database**: Firebase Realtime Database  
- **AI Code Logic**: Custom Python code solution & distractor generator  

---

## 📁 Project Structure

```
.
├── main.py                  # FastAPI backend with routes
├── quiz.py                  # Code/distractor generation logic
├── templates/               # HTML templates (student & teacher)
├── static/                  # Static CSS/JS
├── .env                     # Environment variables (not committed)
├── .gitignore               # Ignore sensitive files
└── README.md                # You're reading it!
```

---

## ⚙️ Setup Instructions

### 1. Clone and Setup

```bash
git clone https://github.com/yourusername/code-quiz-platform.git
cd code-quiz-platform
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Add `.env` File

Create a `.env` file with your Firebase and OpenAI credentials:

```env
FIREBASE_PROJECT_ID=your_project_id
FIREBASE_DATABASE_URL=https://your-db.firebaseio.com
FIREBASE_CLIENT_EMAIL=...
FIREBASE_CLIENT_ID=...
FIREBASE_PRIVATE_KEY_ID=...
FIREBASE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"
FIREBASE_CLIENT_CERT_URL=...

TEACHER_ACCESS_CODE=your_teacher_code
OPENAI_API_KEY=your_openai_key  # if used in quiz.py
```

> ⚠️ Do **not** commit this file — it's in `.gitignore`.

### 4. Run the Server

```bash
uvicorn main:app --reload
```

Visit [http://127.0.0.1:8000](http://127.0.0.1:8000) to access the app.

---

## 🔄 Data Logging Structure

Student answers are logged in Firebase under the path:

```
scores/
  └── <quiz_id>/
       └── <user_id>/
            └── <timestamp>/
                 └── {
                      Line, Answer, Correct, Attempt, Time, etc.
                    }
```

This structure helps track all user interactions in real-time.

---

## ✅ Security & Best Practices

- 🔒 All credentials and secrets are stored in `.env`
- 🔒 Firebase paths are sanitized to prevent illegal characters
- ❌ Never commit `.env` or keys to GitHub

---


## 🤝 Contributing

Pull requests and contributions are welcome! Fork this repo and help enhance the learning experience.

---

## 📄 License

MIT License © 2025 Rahad Arman Nabid
