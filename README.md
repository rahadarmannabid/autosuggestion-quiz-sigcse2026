# AutoSuggestion Quiz Platform

A real-time, web-based interactive coding quiz platform designed for programming education research. Built for studying the impact of AI-powered code suggestions on learning outcomes, this system provides instructors with tools to create line-by-line Python coding exercises and offers students a VS Code-inspired coding environment with GitHub Copilot-style inline suggestions.

> **Research Context**: This platform is designed for academic research in computer science education, specifically examining how different code suggestion interfaces affect student learning and code comprehension.

## Features

### For Instructors
- **Quiz Management Dashboard**: Create, configure, and manage coding assignments
- **AI-Powered Content Generation**: Automatically generate solution code and distractor options using OpenAI integration
- **Real-Time Monitoring**: Track student progress and submission statistics through Firebase Realtime Database
- **Configurable Parameters**: Set maximum attempts per line, time limits, and participant access control

### For Students
- **VS Code-Style Interface**: Professional code editor with Prism.js syntax highlighting
- **GitHub Copilot-Inspired Suggestions**: Inline code suggestions with keyboard and mouse selection
- **Real-Time Execution**: Run Python code directly in the browser with live terminal output
- **Detailed Performance Analytics**: View comprehensive results including line-by-line accuracy tracking
- **WebSocket Communication**: Low-latency real-time question delivery and progress synchronization

## Technology Stack

**Backend**
- FastAPI (Python web framework)
- Firebase Admin SDK (Real-time database & authentication)
- WebSocket (Real-time bidirectional communication)
- Jinja2 (Server-side templating)

**Frontend**
- Vanilla JavaScript (No framework dependencies)
- Prism.js 1.29.0 (Syntax highlighting)
- CSS3 with VS Code Dark Theme styling
- WebSocket Client API

**Infrastructure**
- Firebase Realtime Database (Data persistence)
- OpenAI API (Code generation - optional)
- Python 3.8+ (Runtime environment)

## Architecture

```
autosuggestion-quiz-sigcse2026/
├── main.py                     # FastAPI application & API endpoints
├── quiz.py                     # Code generation & distractor logic
├── compiler.py                 # Safe Python code execution sandbox
├── requirements.txt            # Python dependencies
├── .env                        # Environment configuration (not tracked)
├── .gitignore                 # Git ignore rules
├── templates/
│   ├── home.html              # Landing page
│   ├── instructor_login.html  # Instructor authentication
│   ├── instructor_dashboard.html  # Quiz management interface
│   ├── student_v1.html        # Student login & quiz selection
│   ├── student_v2.html        # Main quiz interface (coding environment)
│   └── student_v4.html        # Results & analytics page
└── static/                    # CSS, JS, and static assets
```

## Installation

### Prerequisites
- Python 3.8 or higher
- pip (Python package manager)
- Firebase project with Realtime Database enabled
- OpenAI API key (optional, for AI-powered code generation)

### Quick Start

1. **Clone the repository**
```bash
git clone https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026.git
cd autosuggestion-quiz-sigcse2026
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure environment variables**

Create a `.env` file in the root directory:

```env
# Firebase Configuration (from Firebase Console > Project Settings > Service Accounts)
FIREBASE_PROJECT_ID=your-project-id
FIREBASE_DATABASE_URL=https://your-project-id.firebaseio.com
FIREBASE_CLIENT_EMAIL=firebase-adminsdk@your-project-id.iam.gserviceaccount.com
FIREBASE_CLIENT_ID=your-client-id
FIREBASE_PRIVATE_KEY_ID=your-private-key-id
FIREBASE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\nYour-Private-Key-Here\n-----END PRIVATE KEY-----\n"
FIREBASE_CLIENT_CERT_URL=https://www.googleapis.com/robot/v1/metadata/x509/...

# Access Control
TEACHER_ACCESS_CODE=your-secure-teacher-password

# Optional: OpenAI Integration
OPENAI_API_KEY=sk-your-openai-api-key
```

> **Security Note**: Never commit the `.env` file. It's already included in `.gitignore`.

5. **Launch the application**
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The application will be available at `http://localhost:8000`

## Usage

### Creating a Quiz (Instructor)

1. Navigate to `/instructor_login.html`
2. Enter the instructor access code
3. In the dashboard:
   - **Test Name**: Unique identifier for the quiz
   - **Problem Statement**: Coding challenge description
   - **Max Attempts**: Attempts allowed per line (default: 3)
   - **Participant Emails**: Comma-separated list of authorized student emails
4. Click **Generate Quiz** to create the assignment

### Taking a Quiz (Student)

1. Navigate to `/student_v1.html`
2. Enter your email address
3. Select an available quiz from your assignments
4. Complete the quiz line-by-line:
   - Review code suggestions
   - Select the correct line using mouse click or keyboard (1/2/3)
   - Use **Run Code** button to test your solution
   - Click **Submit Quiz** when complete
5. Review detailed performance analytics

## Database Schema

### Firebase Realtime Database Structure

```
firebase-root/
├── assignments/
│   └── {assignment_id}/
│       ├── testName: string
│       ├── problemStatement: string
│       ├── solution: string (correct code)
│       ├── maxAttempts: number
│       ├── participants_id: array<string>
│       └── createdAt: timestamp
│
├── scores/
│   └── {assignment_id}/
│       └── {registered|_unregistered}/
│           └── {sanitized_email}/
│               └── {timestamp}/
│                   ├── Line: number
│                   ├── Answer: string
│                   ├── CorrectAnswer: string
│                   ├── Correct: boolean
│                   ├── Attempt: number
│                   └── Time: string
│
├── completion/
│   └── {assignment_id}/
│       └── {sanitized_email}/
│           ├── completed_at: timestamp
│           └── code_submitted: string
│
└── progress/
    └── {assignment_id}/
        └── {sanitized_email}/
            ├── current_line: number
            └── editor_lines: array<string>
```

## API Endpoints

### Public Routes
- `GET /` - Landing page
- `GET /student_v1.html` - Student login
- `GET /instructor_login.html` - Instructor login

### Student Routes
- `POST /authenticate_student` - Validate student email
- `GET /student_v2.html` - Quiz interface
- `POST /run_code` - Execute Python code
- `POST /student_submit` - Submit quiz and view results
- `POST /log_answer` - Log individual answer attempts
- `POST /save_progress` - Save quiz progress

### Instructor Routes
- `POST /authenticate_teacher` - Validate instructor credentials
- `GET /instructor_dashboard.html` - Quiz management dashboard
- `POST /generate_quiz` - Create new quiz assignment
- `GET /get_assignments` - Retrieve all assignments
- `DELETE /delete_assignment/{assignment_id}` - Remove assignment

### WebSocket Routes
- `WS /ws/code/step/{assignment_id}` - Real-time question delivery

## Security Considerations

- **Environment Variables**: All sensitive credentials stored in `.env` file (excluded from version control)
- **Access Control**: Student authorization validated against registered participant lists
- **Input Sanitization**: Firebase keys sanitized to prevent injection attacks
- **Code Execution**: Python code runs in isolated StringIO sandbox with error handling
- **Authentication**: Instructor access protected by secure access code

## Development

### Running in Development Mode

```bash
uvicorn main:app --reload --log-level debug
```

### Code Style
- Follow PEP 8 conventions for Python code
- Use meaningful variable names and comments
- Maintain consistent indentation (4 spaces)

## Troubleshooting

**Issue**: WebSocket connection fails  
**Solution**: Ensure firewall allows WebSocket connections on port 8000

**Issue**: Firebase authentication error  
**Solution**: Verify all Firebase credentials in `.env` file are correct and private key is properly formatted

**Issue**: Code execution timeout  
**Solution**: Check `compiler.py` for execution limits and adjust as needed

## Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/improvement`)
3. Commit your changes (`git commit -am 'Add new feature'`)
4. Push to the branch (`git push origin feature/improvement`)
5. Open a Pull Request

## Research Citation

If you use this platform in your research, please cite:

```bibtex
@software{autosuggestion_quiz_2026,
  author = {Nabid, Rahad Arman},
  title = {AutoSuggestion Quiz Platform: A Tool for Studying Code Suggestions in Education},
  year = {2026},
  url = {https://github.com/rahadarmannabid/autosuggestion-quiz-sigcse2026}
}
```

## License

MIT License © 2026 Rahad Arman Nabid

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.

## Contact

**Rahad Arman Nabid**  
GitHub: [@rahadarmannabid](https://github.com/rahadarmannabid)

For questions, issues, or collaboration opportunities, please open an issue on GitHub.
