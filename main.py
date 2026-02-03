from fastapi import FastAPI, Request, Form, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
import os
import uuid
from datetime import datetime, timedelta
from firebase_admin import credentials, db, initialize_app
import firebase_admin
from quiz import code_solution_generator, distractors_generator
from fastapi import WebSocket, WebSocketDisconnect
import random, json, re
from fastapi import Body
from starlette.middleware.sessions import SessionMiddleware
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI()

# Initialize rate limiter (3 requests per minute for OTP endpoints)
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Add session middleware for storing instructor info
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "your-secret-key-change-in-production"))

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Initialize Firebase Admin SDK
cred = credentials.Certificate({
    "type": "service_account",
    "project_id": os.getenv("FIREBASE_PROJECT_ID"),
    "private_key_id": os.getenv("FIREBASE_PRIVATE_KEY_ID"),
    "private_key": os.getenv("FIREBASE_PRIVATE_KEY").replace("\\n", "\n"),
    "client_email": os.getenv("FIREBASE_CLIENT_EMAIL"),
    "client_id": os.getenv("FIREBASE_CLIENT_ID"),
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
    "client_x509_cert_url": os.getenv("FIREBASE_CLIENT_CERT_URL")
})
initialize_app(cred, {
    'databaseURL': os.getenv("FIREBASE_DATABASE_URL")
})

# Template directory
templates = Jinja2Templates(directory="templates")

# Email Configuration
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")

# Allowed educational email domains
ALLOWED_EDU_DOMAINS = os.getenv("ALLOWED_EDU_DOMAINS", "gmail.com,edu.com").split(",")

# In-memory OTP storage (email -> {otp, expiry})
otp_store = {}

def send_otp_email(email: str, otp: str):
    """Send OTP code via email (runs in background task)"""
    try:
        logger.info(f"📧 Sending OTP email to {email}")
        msg = MIMEMultipart()
        msg['From'] = EMAIL_ADDRESS
        msg['To'] = email
        msg['Subject'] = 'Your OTP Code - Instructor Login'
        
        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #f4f4f4;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px;">
                <h2 style="color: #58a6ff;">Instructor Login OTP</h2>
                <p>Your One-Time Password (OTP) for instructor login is:</p>
                <div style="background-color: #0d1117; color: #58a6ff; font-size: 32px; font-weight: bold; padding: 20px; text-align: center; border-radius: 8px; letter-spacing: 8px;">
                    {otp}
                </div>
                <p style="margin-top: 20px; color: #666;">This code is valid for <strong>3 minutes</strong>.</p>
                <p style="color: #999; font-size: 12px; margin-top: 30px;">If you didn't request this code, please ignore this email.</p>
            </div>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(body, 'html'))
        
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        
        logger.info(f"✅ OTP email sent successfully to {email}")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send OTP email to {email}: {e}")
        return False

@app.get("/", response_class=HTMLResponse)
async def read_home(request: Request):
    return templates.TemplateResponse("home.html", {"request": request})

# ===================== INSTRUCTOR AUTHENTICATION (OTP) =====================

@app.get("/instructor/login", response_class=HTMLResponse)
async def instructor_login_page(request: Request):
    """Display instructor login page"""
    error = request.query_params.get("error")
    return templates.TemplateResponse("instructor_login.html", {
        "request": request,
        "error": error
    })

@app.post("/instructor/send-otp", response_class=HTMLResponse)
@limiter.limit("3/minute")  # Rate limit: 3 OTP requests per minute per IP
async def send_otp(request: Request, background_tasks: BackgroundTasks, email: str = Form(...)):
    """Send OTP to instructor email (with rate limiting and background email sending)"""
    try:
        logger.info(f"OTP request from IP: {request.client.host} for email: {email}")
        
        # Validate email format
        if "@" not in email:
            logger.warning(f"Invalid email format: {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "Invalid email format"
            })
        
        email = email.lower().strip()
        email_domain = email.split("@")[1]
        
        # Check if domain is allowed
        allowed_domains = [d.strip() for d in ALLOWED_EDU_DOMAINS]
        if email_domain not in allowed_domains:
            logger.warning(f"Disallowed domain: {email_domain}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": f"Email domain not allowed. Please use one of: {', '.join(allowed_domains)}"
            })
        
        # Generate 6-digit OTP
        import random
        otp = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        logger.info(f"Generated OTP for {email}: {otp}")
        
        # Store OTP with expiration (3 minutes)
        from datetime import datetime, timedelta
        expiry = datetime.now() + timedelta(minutes=3)
        otp_store[email] = {
            "otp": otp,
            "expires": expiry,
            "attempts": 0
        }
        
        # Send OTP via email in background (non-blocking)
        background_tasks.add_task(send_otp_email, email, otp)
        logger.info(f"OTP email queued for background delivery to {email}")
        
        # Return immediately (email sent asynchronously)
        return templates.TemplateResponse("instructor_login.html", {
            "request": request,
            "otp_sent": True,
            "email": email,
            "success": f"OTP sent to {email}. Valid for 3 minutes."
        })
        
    except Exception as e:
        logger.error(f"Send OTP error: {e}")
        return templates.TemplateResponse("instructor_login.html", {
            "request": request,
            "error": "An error occurred. Please try again."
        })

@app.post("/instructor/verify-otp", response_class=HTMLResponse)
@limiter.limit("10/minute")  # Rate limit: 10 verification attempts per minute per IP
async def verify_otp(request: Request, email: str = Form(...), otp: str = Form(...)):
    """Verify OTP and create session (with rate limiting)"""
    try:
        email = email.lower().strip()
        otp = otp.strip()
        
        logger.info(f"OTP verification attempt from IP: {request.client.host} for email: {email}")
        
        # Check if OTP exists for this email
        if email not in otp_store:
            logger.warning(f"OTP not found for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "OTP expired or not found. Please request a new one."
            })
        
        stored_data = otp_store[email]
        
        # Check expiration
        from datetime import datetime
        if datetime.now() > stored_data["expires"]:
            del otp_store[email]
            logger.warning(f"OTP expired for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "OTP expired. Please request a new one."
            })
        
        # Check attempts (max 5)
        if stored_data["attempts"] >= 5:
            del otp_store[email]
            logger.warning(f"Too many failed attempts for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "Too many failed attempts. Please request a new OTP."
            })
        
        # Verify OTP
        if otp == stored_data["otp"]:
            # Clear OTP from store
            del otp_store[email]
            
            # Create session
            request.session["instructor_email"] = email
            request.session["is_instructor"] = True
            
            logger.info(f"Successful login for {email}")
            
            # Redirect to dashboard
            return RedirectResponse(url="/instructor/dashboard", status_code=303)
        else:
            # Increment attempts
            stored_data["attempts"] += 1
            attempts_remaining = 5 - stored_data["attempts"]
            logger.warning(f"Invalid OTP for {email}. Attempts remaining: {attempts_remaining}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "otp_sent": True,
                "email": email,
                "error": f"Invalid OTP. {attempts_remaining} attempts remaining."
            })
        
    except Exception as e:
        logger.error(f"Verify OTP error: {e}")
        return templates.TemplateResponse("instructor_login.html", {
            "request": request,
            "error": "An error occurred. Please try again."
        })

@app.get("/auth/logout")
async def logout(request: Request):
    """Logout instructor"""
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)

@app.delete("/instructor/delete-quiz/{assignment_id}")
async def delete_quiz(request: Request, assignment_id: str):
    """Delete a quiz (instructor only)"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return JSONResponse({"success": False, "error": "Unauthorized"}, status_code=401)
    
    try:
        # Verify the quiz belongs to this instructor
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return JSONResponse({"success": False, "error": "Quiz not found"}, status_code=404)
        
        if quiz_data.get("created_by") != instructor_email:
            return JSONResponse({"success": False, "error": "You don't have permission to delete this quiz"}, status_code=403)
        
        # Delete the quiz from assignments
        quiz_ref.delete()
        
        # Delete the reference from instructor's index
        instructor_ref = db.reference(f'instructors/{sanitize_key(instructor_email)}/assignments/{assignment_id}')
        instructor_ref.delete()
        
        logging.info(f"Quiz {assignment_id} deleted by {instructor_email}")
        return JSONResponse({"success": True})
        
    except Exception as e:
        logging.error(f"Error deleting quiz {assignment_id}: {e}")
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)

@app.get("/instructor/dashboard", response_class=HTMLResponse)
async def instructor_dashboard(request: Request):
    """Display instructor's dashboard with their quizzes"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return RedirectResponse(url="/instructor/login", status_code=303)
    
    try:
        # Get all quiz IDs created by this instructor
        instructor_ref = db.reference(f'instructors/{sanitize_key(instructor_email)}/assignments')
        quiz_ids = instructor_ref.get() or {}
        
        tests = []
        for quiz_id in quiz_ids.keys():
            test_data = db.reference(f'assignments/{quiz_id}').get()
            if test_data:
                tests.append(test_data)
        
        # Sort by created_at descending (newest first)
        tests.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        
        return templates.TemplateResponse("instructor_dashboard.html", {
            "request": request,
            "instructor_email": instructor_email,
            "tests": tests
        })
        
    except Exception as e:
        print(f"Error loading dashboard: {e}")
        return templates.TemplateResponse("instructor_dashboard.html", {
            "request": request,
            "instructor_email": instructor_email,
            "tests": []
        })

@app.get("/student_v1.html", response_class=HTMLResponse)
async def read_student(request: Request):
    return templates.TemplateResponse("student_v1.html", {"request": request})

@app.post("/login_student", response_class=HTMLResponse)
async def login_student(request: Request, email: str = Form(...), assignment_id: str = Form(...)):
    try:
        assignment_ref = db.reference(f'assignments/{assignment_id}')
        assignment_data = assignment_ref.get()

        if not assignment_data:
            return templates.TemplateResponse("student_v1.html", {
                "request": request,
                "error_message": "Assignment not found. Please check the assignment key."
            })

        completion_ref = db.reference(f'completion/{assignment_id}/{sanitize_key(email)}')
        if completion_ref.get():
            return templates.TemplateResponse("student_v3.html", {
                "request": request,
                "message": "You have already completed this quiz. You cannot attempt it again."
            })

        # ✅ Redirect to unique quiz URL
        return RedirectResponse(url=f"/quiz/{assignment_id}/{email}", status_code=303)

    except Exception as e:
        print(f"Error during student login: {e}")
        return templates.TemplateResponse("student_v1.html", {
            "request": request,
            "error_message": "An error occurred during login. Please try again."
        })


@app.get("/quiz/{assignment_id}/{email}", response_class=HTMLResponse)
async def serve_quiz_by_link(request: Request, assignment_id: str, email: str):
    try:
        assignment_ref = db.reference(f'assignments/{assignment_id}')
        assignment_data = assignment_ref.get()

        if not assignment_data:
            return templates.TemplateResponse("student_v1.html", {
                "request": request,
                "error_message": "Assignment not found. Please check the assignment key."
            })

        sanitized_email = sanitize_key(email)
        completion_ref = db.reference(f'completion/{assignment_id}/{sanitized_email}')
        if completion_ref.get():
            return templates.TemplateResponse("student_v3.html", {
                "request": request,
                "message": "You have already completed this quiz. You cannot attempt it again."
            })

        is_registered = email in assignment_data.get("participants_id", [])

        time_limit = assignment_data.get("time", 0)
        quiz_title = assignment_data.get("testName", "solution")
        
        return templates.TemplateResponse("student_v2.html", {
            "request": request,
            "assignment_id": assignment_id,
            "quiz_title": quiz_title.lower().replace(" ", "_"),
            "problemStatement": assignment_data.get("problemStatement", "No problem provided."),
            "constraints": assignment_data.get("constraints", ""),
            "testCases": assignment_data.get("testCases", ""),
            "max_attempt": assignment_data.get("max_attempt", 1),
            "time": time_limit,
            "time_display": "Unlimited" if time_limit == 0 else f"{time_limit} minutes",
            "email": email,
            "is_registered": is_registered,
            "participants_count": len(assignment_data.get("participants_id", []))
        })

    except Exception as e:
        print(f"Error serving quiz via unique URL: {e}")
        return templates.TemplateResponse("student_v1.html", {
            "request": request,
            "error_message": "An error occurred while loading the quiz. Please try again."
        })



@app.get("/teacher_v0.html", response_class=HTMLResponse)
async def read_teacher_code_page(request: Request):
    return templates.TemplateResponse("teacher_v0.html", {"request": request})

@app.post("/verify_teacher_code", response_class=HTMLResponse)
async def verify_teacher_code(request: Request, access_code: str = Form(...)):
    if access_code == ACCESS_CODE:
        return RedirectResponse(url="/teacher_v1.html", status_code=303)
    else:
        return templates.TemplateResponse("teacher_v0.html", {
            "request": request,
            "error": "Invalid access code. Please try again."
        })

@app.get("/teacher_v1.html", response_class=HTMLResponse)
async def read_teacher(request: Request):
    # Check if instructor is logged in
    if not request.session.get("instructor_email"):
        return RedirectResponse(url="/instructor/login", status_code=303)
    return templates.TemplateResponse("teacher_v1.html", {"request": request})

@app.post("/submit_test", response_class=HTMLResponse)
async def submit_test(request: Request,
                      testName: str = Form(...),
                      problemStatement: str = Form(...),
                      constraints: str = Form(""),
                      testCases: str = Form(""),
                      max_attempt: int = Form(1),
                      time: int = Form(0),
                      participants_email: str = Form("")):
    assignment_id = str(uuid.uuid4())
    try:
        # Get instructor email from session
        instructor_email = request.session.get("instructor_email", "unknown")
        
        # Parse participants (empty string = public quiz, anyone can access)
        participants_id = [email.strip() for email in participants_email.split(',') if email.strip()] if participants_email else []
        
        # Generate AI solution (handles empty constraints/testCases gracefully)
        code = code_solution_generator(
            problemStatement,
            testCases if testCases else "No test cases provided",
            constraints if constraints else "No constraints specified"
        )

        test_data = {
            "assignment_id": assignment_id,
            "testName": testName,
            "problemStatement": problemStatement,
            "constraints": constraints,
            "testCases": testCases,
            "solution": code,
            "max_attempt": max_attempt,
            "time": time,
            "timestamp": datetime.utcnow().isoformat() + 'Z',
            "participants_id": participants_id,
            "created_by": instructor_email,
            "created_at": datetime.utcnow().isoformat() + 'Z'
        }

        db.reference(f'assignments/{assignment_id}').set(test_data)
        
        # Also store reference under instructor for quick lookup
        db.reference(f'instructors/{sanitize_key(instructor_email)}/assignments/{assignment_id}').set(True)

    except Exception as e:
        print(f"Error saving test to Firebase: {e}")
        return templates.TemplateResponse("teacher_v1.html", {
            "request": request,
            "message": "There was an error submitting your test. Please try again."
        }, status_code=500)

    return RedirectResponse(url=f"/teacher_v2.html?assignment_id={assignment_id}", status_code=303)

@app.get("/teacher_v2.html", response_class=HTMLResponse)
async def read_teacher_v2(request: Request, assignment_id: str):
    try:
        code_ref = db.reference(f'assignments/{assignment_id}')
        code_data = code_ref.get()

        if not code_data:
            return templates.TemplateResponse("teacher_v2.html", {
                "request": request,
                "message": "Assignment not found. Please try again."
            }, status_code=404)

        return templates.TemplateResponse("teacher_v2.html", {
            "request": request,
            "testName": code_data.get("testName", ""),
            "problemStatement": code_data.get("problemStatement", ""),
            "constraints": code_data.get("constraints", ""),
            "testCases": code_data.get("testCases", ""),
            "solution": code_data.get("solution", ""),
            "max_attempt": code_data.get("max_attempt", ""),
            "time": code_data.get("time", ""),
            "participants_id": ', '.join(code_data.get("participants_id", [])),
            "message": "Test loaded successfully!",
            "assignment_id": assignment_id
        })

    except Exception as e:
        print(f"Error retrieving from Firebase: {e}")
        return templates.TemplateResponse("teacher_v2.html", {
            "request": request,
            "message": "There was an error retrieving the test. Please try again later."
        }, status_code=500)

def extract_python_code(markdown_text: str) -> str:
    """
    Extracts only the Python code from a markdown code block (```python ... ```)
    and preserves indentation.
    """
    match = re.search(r"```python\s*(.*?)\s*```", markdown_text, re.DOTALL)
    if match:
        code = match.group(1)
        return code.lstrip('\n')  # remove leading empty lines if any
    return markdown_text.strip()

@app.websocket("/ws/code/step/{assignment_id}")
async def websocket_code_step(websocket: WebSocket, assignment_id: str):
    await websocket.accept()
    try:
        assignment_ref = db.reference(f'assignments/{assignment_id}')
        data = assignment_ref.get()

        raw_solution = data.get("solution", "")
        cleaned_solution = extract_python_code(raw_solution)
        code_lines = cleaned_solution.splitlines()  # preserve indentation

        # Identify the user from query string
        user_email = websocket.query_params.get("email", "anonymous")
        user_key = sanitize_key(user_email)

        # Retrieve saved progress if it exists
        progress_ref = db.reference(f"progress/{assignment_id}/{user_key}")
        saved_progress = progress_ref.get() or {}

        index = saved_progress.get("current_line", 0)
        editor_lines = saved_progress.get("editor_lines", [])



        await websocket.send_text(json.dumps({
            "status": "ready",
            "total": len(code_lines),
            "resume_index": index,
            "editor_lines": editor_lines
        }))


        while index < len(code_lines):
            message = await websocket.receive_text()
            if message != "next":
                continue

            current_line = code_lines[index]
            indentation = current_line[:len(current_line) - len(current_line.lstrip())]  # capture indentation

            # For the first line (index 0), don't generate distractors
            if index == 0:
                choices = [current_line]
            else:
                # Generate distractors and re-indent them
                distractor1, distractor2 = distractors_generator(current_line)
                distractor1_clean = indentation + extract_python_code(distractor1).strip()
                distractor2_clean = indentation + extract_python_code(distractor2).strip()

                choices = [current_line, distractor1_clean, distractor2_clean]
                random.shuffle(choices)

            await websocket.send_text(json.dumps({
                "line_number": index + 1,
                "question": current_line,
                "choices": choices,
                "answer": current_line
            }))
            index += 1

        await websocket.send_text(json.dumps({"status": "done"}))
        await websocket.close()

    except WebSocketDisconnect:
        print("WebSocket disconnected")
    except Exception as e:
        print("WebSocket error:", e)
        await websocket.close()


def sanitize_key(key: str) -> str:
    return re.sub(r'[.#$\[\]/:]', '_', key)

@app.post("/log_answer")
async def log_answer(payload: dict = Body(...)):
    try:
        quiz_id = payload.get("QuizID")
        raw_user_id = payload.get("UserID", "anonymous")
        raw_timestamp = payload.get("Timestamp") or datetime.utcnow().isoformat() + 'Z'

        # Sanitize
        user_id = sanitize_key(raw_user_id)
        timestamp = sanitize_key(raw_timestamp)

        # Check registration
        assignment_data = db.reference(f"assignments/{quiz_id}").get()
        registered_emails = assignment_data.get("participants_id", []) if assignment_data else []
        is_registered = raw_user_id in registered_emails

        # Log path
        group = "registered" if is_registered else "_unregistered"
        log_path = f"scores/{quiz_id}/{group}/{user_id}/{timestamp}"
        db.reference(log_path).set(payload)

        return {"status": "success"}
    except Exception as e:
        print("Logging error:", e)
        return {"status": "error", "message": str(e)}
    


@app.post("/mark_completed")
async def mark_completed(payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        email = sanitize_key(payload.get("email"))
        if assignment_id and email:
            db.reference(f"completion/{assignment_id}/{email}").set(True)
            return {"status": "marked"}
        return {"status": "invalid"}
    except Exception as e:
        print("Completion marking error:", e)
        return {"status": "error", "message": str(e)}
    


@app.post("/save_progress")
async def save_progress(payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        email = sanitize_key(payload.get("email"))
        current_line = payload.get("current_line")
        editor_lines = payload.get("editor_lines")

        db.reference(f"progress/{assignment_id}/{email}").set({
            "current_line": current_line,
            "editor_lines": editor_lines
        })

        return {"status": "saved"}
    except Exception as e:
        print("Progress save error:", e)
        return {"status": "error", "message": str(e)}


@app.post("/run_code")
async def run_code(payload: dict = Body(...)):
    """Execute Python code safely and return the output"""
    try:
        code = payload.get("code", "")
        assignment_id = payload.get("assignment_id")
        email = payload.get("email")
        
        if not code.strip():
            return {"success": False, "error": "No code provided"}
        
        # Log the execution attempt
        logger.info(f"Code execution requested by {email} for assignment {assignment_id}")
        
        # Use the compiler module to execute the code
        from compiler import run_python_code
        
        result = run_python_code(code)
        
        if result["success"]:
            return {
                "success": True,
                "output": result.get("output", "")
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "Unknown error occurred")
            }
            
    except Exception as e:
        logger.error(f"Code execution error: {str(e)}")
        return {
            "success": False,
            "error": f"Server error: {str(e)}"
        }


@app.post("/student_submit", response_class=HTMLResponse)
async def student_submit(request: Request,
                        assignment_id: str = Form(...),
                        email: str = Form(...),
                        code: str = Form(...)):
    """Handle student quiz submission and show results"""
    try:
        sanitized_email = sanitize_key(email)
        
        # Get assignment data
        assignment_data = db.reference(f'assignments/{assignment_id}').get()
        if not assignment_data:
            return templates.TemplateResponse("student_v3.html", {
                "request": request,
                "message": "❌ Assignment not found"
            })
        
        # Get the correct solution
        correct_solution = assignment_data.get("solution", "")
        
        # Get logged answers for this student
        registered_emails = assignment_data.get("participants_id", [])
        is_registered = email in registered_emails
        group = "registered" if is_registered else "_unregistered"
        
        logged_answers = []
        scores_ref = db.reference(f'scores/{assignment_id}/{group}/{sanitized_email}')
        scores_data = scores_ref.get()
        
        if scores_data:
            for timestamp, answer_data in scores_data.items():
                logged_answers.append({
                    "line_number": answer_data.get("Line", 0),
                    "selected_code": answer_data.get("Answer", ""),
                    "correct_code": answer_data.get("CorrectAnswer", ""),
                    "is_correct": answer_data.get("Correct", False),
                    "attempt": answer_data.get("Attempt", 0)
                })
        
        # Sort by line number
        logged_answers.sort(key=lambda x: x["line_number"])
        
        # Calculate summary
        correct_count = sum(1 for ans in logged_answers if ans["is_correct"])
        wrong_count = len(logged_answers) - correct_count
        
        # Mark as completed
        db.reference(f'completion/{assignment_id}/{sanitized_email}').set({
            "completed_at": datetime.utcnow().isoformat() + 'Z',
            "code_submitted": code
        })
        
        # Compare code (basic comparison - check if solution matches or contains key parts)
        is_correct = code.strip() == correct_solution.strip()
        
        # Count lines
        submitted_lines = len([line for line in code.split('\n') if line.strip()])
        correct_lines = len([line for line in correct_solution.split('\n') if line.strip()])
        
        return templates.TemplateResponse("student_v4.html", {
            "request": request,
            "assignment_id": assignment_id,
            "email": email,
            "is_correct": is_correct,
            "submitted_lines": submitted_lines,
            "correct_lines": correct_lines,
            "problem_statement": assignment_data.get("problemStatement", ""),
            "quiz_name": assignment_data.get("testName", "Quiz"),
            "logged_answers": logged_answers,
            "correct_count": correct_count,
            "wrong_count": wrong_count,
            "total_answers": len(logged_answers)
        })
        
    except Exception as e:
        logger.error(f"Student submission error: {str(e)}")
        return templates.TemplateResponse("student_v3.html", {
            "request": request,
            "message": f"❌ Error processing submission: {str(e)}"
        })

