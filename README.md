# AutoSuggestion Quiz Platform

[![Python 3.8+](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.95+-green.svg)](https://fastapi.tiangolo.com/)
[![Firebase](https://img.shields.io/badge/Firebase-Realtime%20DB-orange.svg)](https://firebase.google.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A professional, real-time interactive coding quiz platform designed for programming education research. This system allows instructors to create line-by-line Python coding exercises while students practice in a VS Code-inspired environment with GitHub Copilot-style inline code suggestions.

### 🎯 Use Cases
- **Academic Research**: Study how AI code suggestions affect student learning and code comprehension
- **Programming Education**: Create structured coding exercises with real-time feedback
- **Assessment**: Evaluate student understanding through guided coding challenges
- **Interactive Learning**: Provide immediate feedback with integrated code execution

## ✨ Key Features

### For Instructors
- 📊 **Quiz Management Dashboard**: Create, configure, and manage coding assignments with an intuitive interface
- 🤖 **AI-Powered Content Generation**: Automatically generate correct solutions and distractor options using OpenAI API
- 📈 **Real-Time Analytics**: Track student progress with detailed submission statistics and performance metrics
- ⚙️ **Flexible Configuration**: Control attempt limits, constraints, test cases, and participant access
- 🔐 **Secure Access**: Instructor-only protected dashboard with access code authentication

### For Students
- 💻 **VS Code-Inspired Editor**: Professional code editor with syntax highlighting powered by Prism.js
- 💡 **Smart Suggestions**: GitHub Copilot-style inline suggestions with click or keyboard selection (1/2/3)
- ▶️ **Live Code Execution**: Run Python code directly in the browser with real-time output and error messages
- 📊 **Detailed Results**: Comprehensive performance analytics showing correct/incorrect selections and accuracy metrics
- ⚡ **Real-Time Sync**: WebSocket-powered low-latency communication for seamless question delivery and progress tracking

## 🛠️ Technology Stack

| Layer | Technologies |
|-------|--------------|
| **Backend** | FastAPI, WebSocket, Jinja2, Python 3.8+ |
| **Frontend** | Vanilla JavaScript, Prism.js 1.29.0, CSS3 (VS Code Dark Theme) |
| **Database** | Firebase Realtime Database |
| **AI/ML** | OpenAI API (GPT-3.5/GPT-4) |
| **Deployment** | Any Python ASGI server (uvicorn, gunicorn) |

## 📁 Project Structure

```
autosuggestion-quiz-sigcse2026/
├── main.py                      # FastAPI application & REST API endpoints
├── quiz.py                      # AI-powered code and distractor generation
├── compiler.py                  # Safe Python code execution sandbox
├── requirements.txt             # Python package dependencies
├── .env                         # Environment configuration (not committed)
├── .gitignore                   # Git ignore rules
├── README.md                    # This file
├── templates/                   # Jinja2 HTML templates
│   ├── home.html               # Landing page
│   ├── instructor_login.html   # Instructor authentication
│   ├── instructor_dashboard.html # Quiz creation and management
│   ├── student_v1.html         # Student login and quiz selection
│   ├── student_v2.html         # Main quiz coding environment
│   └── student_v4.html         # Results and performance analytics
└── static/                      # CSS and JavaScript assets
    ├── styles/                  # Stylesheets
    └── js/                      # Client-side scripts
```

## 🚀 Quick Start

### Prerequisites
- **Python 3.8 or higher** ([Download](https://www.python.org/downloads/))
- **pip** (included with Python)
- **Git** for cloning the repository
- **Firebase Project** with Realtime Database enabled ([Setup Guide](https://firebase.google.com/docs/database/quickstart))
- **OpenAI API Key** for code generation ([Get API Key](https://platform.openai.com/api-keys))

### 1️⃣ Clone the Repository

```bash
git clone https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026.git
cd autosuggestion-quiz-sigcse2026
```

### 2️⃣ Create Virtual Environment

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

### 3️⃣ Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4️⃣ Configure Environment Variables

Create a `.env` file in the root directory:

```bash
cp .env.example .env  # If .env.example exists, or create manually
```

Edit `.env` with your credentials:

```env
# ============ OpenAI Configuration ============
OPENAI_API_KEY=sk-your-openai-api-key-here

# ============ Firebase Admin SDK Configuration ============
# Get these from Firebase Console > Project Settings > Service Accounts
FIREBASE_PROJECT_ID=your-project-id
FIREBASE_DATABASE_URL=https://your-project-id.firebaseio.com
FIREBASE_PRIVATE_KEY_ID=your-private-key-id
FIREBASE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\nYour-Key\n-----END PRIVATE KEY-----\n"
FIREBASE_CLIENT_EMAIL=firebase-adminsdk@your-project-id.iam.gserviceaccount.com
FIREBASE_CLIENT_ID=your-client-id
FIREBASE_CLIENT_CERT_URL=https://www.googleapis.com/robot/v1/metadata/x509/...

# ============ Email Configuration ============
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
EMAIL_ADDRESS=your-email@gmail.com
EMAIL_PASSWORD=your-app-password  # Use Google App Password, not account password

# ============ Security Configuration ============
SECRET_KEY=your-very-secure-random-key-change-in-production
ALLOWED_EDU_DOMAINS=gmail.com,edu.com,university.edu
```

> ⚠️ **IMPORTANT**: Never commit the `.env` file. It's already in `.gitignore`.

**Need help with Firebase setup?** [Firebase Admin SDK Setup Guide](https://firebase.google.com/docs/admin/setup)

### 5️⃣ Launch the Application

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Output:
```
INFO:     Started server process [12345]
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

### 6️⃣ Access the Application

Open your browser and navigate to:
- **Home**: http://localhost:8000
- **Student Portal**: http://localhost:8000/student_v1.html
- **Instructor Portal**: http://localhost:8000/instructor_login.html

---

## 📚 Usage Guide

### For Instructors

1. **Navigate to Instructor Portal**
   - Visit http://localhost:8000/instructor_login.html
   - Enter the instructor access code from `.env` (SECRET_KEY)

2. **Create a Quiz**
   - **Test Name**: Unique identifier (e.g., "Python Loops Assignment 1")
   - **Problem Statement**: Describe the coding challenge
   - **Solution Code**: Provide the correct Python code
   - **Max Attempts**: Set attempts per line (default: 3)
   - **Participant Emails**: Add authorized student emails (comma-separated)

3. **Generate Quiz**
   - Click "Generate Quiz" button
   - System auto-generates distractor options using OpenAI
   - Quiz is now available for students

### For Students

1. **Login**
   - Visit http://localhost:8000/student_v1.html
   - Enter your email address
   - Select an available quiz

2. **Complete the Quiz**
   - Read the problem statement in the left sidebar
   - Select code suggestions for each line (click or press 1/2/3)
   - Use "Run Code" button to test your solution
   - Review output in the terminal section

3. **Submit and Review Results**
   - Click "Submit Quiz" when done
   - View detailed analytics:
     - Line-by-line accuracy tracking
     - Correct vs. incorrect selections
     - Performance summary

---

## 🏗️ Architecture & Data Flow

### WebSocket Communication
```
Student Browser <--WebSocket--> FastAPI Server <--Firebase--> Database
                    (Real-time Q&A delivery)
```

### Firebase Data Structure
```
firebase-root/
├── assignments/                          # Quiz metadata
│   └── {assignment_id}/
│       ├── testName, problemStatement, solution, etc.
│
├── scores/                               # Student answers
│   └── {assignment_id}/{group}/{email}/{timestamp}/
│       ├── Line, Answer, CorrectAnswer, Correct, Attempt, etc.
│
├── completion/                           # Submission tracking
│   └── {assignment_id}/{email}/
│       └── completed_at, code_submitted
│
└── progress/                             # Session progress
    └── {assignment_id}/{email}/
        └── current_line, editor_lines
```

---

## 🔌 API Reference

### REST Endpoints

#### Authentication
- `POST /authenticate_student` - Validate student email
- `POST /authenticate_teacher` - Validate instructor credentials

#### Student Routes
- `POST /run_code` - Execute Python code safely
- `POST /student_submit` - Submit quiz and get results
- `POST /log_answer` - Log individual answer attempt
- `POST /save_progress` - Save quiz progress

#### Instructor Routes
- `POST /generate_quiz` - Create new assignment
- `GET /get_assignments` - Fetch all quizzes
- `DELETE /delete_assignment/{id}` - Remove assignment

#### WebSocket
- `WS /ws/code/step/{assignment_id}` - Real-time question delivery

---

## 🔒 Security Best Practices

### Implemented Security Measures
✅ Environment variables stored in `.env` (excluded from version control)  
✅ Firebase rules validate user access  
✅ Input sanitization for database keys  
✅ Python code execution in isolated sandbox  
✅ HTTPS-ready (configure reverse proxy for production)  
✅ Instructor access protected by secret key  

### Before Deploying to Production
1. **Change `SECRET_KEY`** in `.env` to a strong random value
2. **Configure Firebase Security Rules** to restrict unauthorized access
3. **Use HTTPS** - Deploy behind NGINX/Apache with SSL
4. **Store credentials securely** - Use AWS Secrets Manager, Azure Key Vault, etc.
5. **Enable CORS properly** - Restrict to your domain only
6. **Set up monitoring** - Log all submissions and errors
7. **Rate limiting** - Prevent abuse of API endpoints

---

## 🐛 Troubleshooting

### Issue: ModuleNotFoundError when starting server
```
ModuleNotFoundError: No module named 'fastapi'
```
**Solution:** Ensure virtual environment is activated and dependencies installed
```bash
source venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

### Issue: Firebase authentication fails
```
"FIREBASE_PROJECT_ID not found" or "Invalid credentials"
```
**Solution:** Verify `.env` contains correct Firebase credentials
```bash
# Check .env file exists
ls -la .env

# Verify key format (should start with -----BEGIN PRIVATE KEY-----)
grep FIREBASE_PRIVATE_KEY .env
```

### Issue: OpenAI API errors during quiz generation
```
"openai.error.AuthenticationError: Incorrect API key provided"
```
**Solution:** Verify OpenAI API key is correct and active
```bash
# Test API key
curl https://api.openai.com/v1/models \
  -H "Authorization: Bearer $OPENAI_API_KEY"
```

### Issue: WebSocket connection fails
```
WebSocket connection failed
```
**Solution:** Ensure firewall allows WebSocket on port 8000
- Check if server is running: `curl http://localhost:8000`
- Verify no port conflicts: `lsof -i :8000`

### Issue: Code execution timeout
```
Code execution exceeded time limit
```
**Solution:** Check `compiler.py` for execution limits or optimize code

For more troubleshooting, check application logs:
```bash
# With verbose logging
uvicorn main:app --reload --log-level debug
```

---

## 📦 Deployment

### Using Gunicorn (Production)
```bash
pip install gunicorn
gunicorn main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

### Using Docker
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Reverse Proxy (NGINX)
```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;
    
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

---

## 🤝 Contributing

We welcome contributions! Follow these steps:

1. **Fork the repository**
   ```bash
   git clone https://github.com/YOUR-USERNAME/autosuggestion-quiz-sigcse2026.git
   cd autosuggestion-quiz-sigcse2026
   ```

2. **Create feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

3. **Make changes and commit**
   ```bash
   git add .
   git commit -m "Add: Description of changes"
   ```

4. **Push and create Pull Request**
   ```bash
   git push origin feature/your-feature-name
   ```

### Coding Standards
- Follow PEP 8 for Python code
- Use meaningful variable names and comments
- Write docstrings for all functions
- Maintain consistent indentation (4 spaces)
- Test changes before submitting PR

---

## 📄 License

This project is licensed under the **MIT License**. See [LICENSE](LICENSE) file for details.

```
MIT License

Copyright (c) 2026 Rahad Arman Nabid

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software...
```

---

## 🙋 Support & Contact

**Have questions?** Here are your options:
- 📤 Open an [Issue on GitHub](https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026/issues)
- 💬 Check [Discussions](https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026/discussions)
- 📧 Email: nabid.cis.temple@gmail.com
- 🐦 GitHub: [@rahadarmannabid](https://github.com/rahadarmannabid)

---

## 📖 Citation

If you use this platform in your research or education, please cite:

**APA Format:**
```
Nabid, R. A. (2026). AutoSuggestion Quiz Platform: A tool for studying code 
suggestions in education. GitHub repository. 
https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026
```

**BibTeX:**
```bibtex
@software{nabid2026autosuggestion,
  author = {Nabid, Rahad Arman},
  title = {AutoSuggestion Quiz Platform: A Tool for Studying Code Suggestions in Education},
  year = {2026},
  url = {https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026}
}
```

---

## 🎓 Research & Educational Use

This platform is designed for:
- **CS Education Research**: Studying the impact of AI suggestions on learning
- **Teaching & Learning**: Providing structured coding exercises with feedback
- **Assessment**: Evaluating coding comprehension and problem-solving skills
- **Curriculum Development**: Creating interactive programming curricula

> **Note**: This is a research/educational tool. For production use in high-stakes assessment, additional security measures and validation are recommended.

---

## ✅ Roadmap

- [ ] Database migration support (PostgreSQL, MySQL)
- [ ] Multi-language support (Java, C++, JavaScript)
- [ ] Advanced analytics and reporting dashboard
- [ ] Integrated plagiarism detection
- [ ] Mobile-responsive improvements
- [ ] Dark/Light theme toggle
- [ ] Batch student import from CSV
- [ ] LMS integration (Blackboard, Canvas, Moodle)

---

**Made with ❤️ for computer science education research**