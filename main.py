from fastapi import FastAPI, Request, Form, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
import os
import uuid
from datetime import datetime, timedelta
import time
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

# Health check endpoint for Docker
@app.get("/health")
async def health_check():
    """Health check endpoint for Docker/container orchestration"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

# Initialize rate limiter (3 requests per minute for OTP endpoints)
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Add session middleware for storing instructor info
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "your-secret-key-change-in-production"))

# Add HTTP caching middleware for static files
@app.middleware("http")
async def add_cache_headers(request: Request, call_next):
    response = await call_next(request)
    # Cache static files for 1 year (immutable)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        response.headers["Vary"] = "Accept-Encoding"
    return response

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Initialize Firebase Admin SDK
cred = credentials.Certificate({
    "type": "service_account",
    "project_id": os.getenv("FIREBASE_PROJECT_ID"),
    "private_key_id": os.getenv("FIREBASE_PRIVATE_KEY_ID"),
    "private_key": (os.getenv("FIREBASE_PRIVATE_KEY") or "").replace("\\n", "\n"),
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

# Utility function for sanitizing Firebase keys
def sanitize_key(key: str) -> str:
    return re.sub(r'[.#$\[\]/:]', '_', key)

# Email Configuration
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")
ACCESS_CODE = os.getenv("ACCESS_CODE", "")

# Allowed email domains (comma-separated) and optional .edu wildcard
ALLOWED_EMAIL_DOMAINS = os.getenv("ALLOWED_EMAIL_DOMAINS", "").split(",")
ALLOW_ANY_EDU = os.getenv("ALLOW_ANY_EDU", "false").strip().lower() in {"1", "true", "yes"}
INSTRUCTOR_CACHE_TTL_SECONDS = int(os.getenv("INSTRUCTOR_CACHE_TTL_SECONDS", "900"))

# In-memory cache for instructor data (email -> {data, fetched_at})
instructor_cache = {}

def fetch_instructor_tests(instructor_email: str) -> list:
    """Fetch all quizzes for the instructor from the database (optimized batch fetch)."""
    instructor_ref = db.reference(f'instructors/{sanitize_key(instructor_email)}/assignments')
    quiz_ids = instructor_ref.get() or {}
    
    if not quiz_ids:
        return []

    # Batch fetch all assignments and scores in 2 queries instead of N queries
    all_assignments = db.reference('assignments').get() or {}
    all_scores = db.reference('scores').get() or {}

    tests = []
    for quiz_id in quiz_ids.keys():
        test_data = all_assignments.get(quiz_id)
        if test_data:
            scores_data = all_scores.get(quiz_id, {})

            registered_scores = scores_data.get("registered", {}) if isinstance(scores_data, dict) else {}
            unregistered_scores = scores_data.get("_unregistered", {}) if isinstance(scores_data, dict) else {}

            if registered_scores or unregistered_scores:
                attempted_ids = set(registered_scores.keys()) | set(unregistered_scores.keys())
                attempted_count = len(attempted_ids)
            else:
                attempted_count = len(scores_data.keys()) if isinstance(scores_data, dict) else 0

            participants = test_data.get("participants_id")
            if isinstance(participants, dict):
                participant_list = list(participants.keys())
            elif isinstance(participants, list):
                participant_list = [p for p in participants if str(p).strip()]
            elif isinstance(participants, str):
                participant_list = [
                    p.strip()
                    for p in participants.replace(";", ",").replace("\n", ",").split(",")
                    if p.strip()
                ]
            else:
                participant_list = []

            total_participants = len(participant_list) if participant_list else attempted_count

            test_data['attempted_count'] = attempted_count
            test_data['total_participants'] = total_participants
            tests.append(test_data)

    tests.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return tests

def get_cached_instructor_tests(instructor_email: str, force_refresh: bool = False):
    """Return cached tests if fresh; otherwise fetch and cache."""
    now = time.time()
    cached = instructor_cache.get(instructor_email)

    if not force_refresh and cached and (now - cached["fetched_at"]) < INSTRUCTOR_CACHE_TTL_SECONDS:
        return cached["data"], True

    tests = fetch_instructor_tests(instructor_email)
    instructor_cache[instructor_email] = {
        "data": tests,
        "fetched_at": now
    }
    return tests, False

# OTP storage functions using Firebase (shared across workers)
def store_otp(email: str, otp: str, expiry: datetime, attempts: int = 0):
    """Store OTP in Firebase"""
    sanitized_email = sanitize_key(email)
    otp_ref = db.reference(f'otps/{sanitized_email}')
    otp_ref.set({
        "otp": otp,
        "expires": expiry.isoformat(),
        "attempts": attempts
    })

def get_otp(email: str):
    """Retrieve OTP from Firebase"""
    sanitized_email = sanitize_key(email)
    otp_ref = db.reference(f'otps/{sanitized_email}')
    data = otp_ref.get()
    if not data:
        return None
    return {
        "otp": data.get("otp"),
        "expires": datetime.fromisoformat(data.get("expires")),
        "attempts": data.get("attempts", 0)
    }

def delete_otp(email: str):
    """Delete OTP from Firebase"""
    sanitized_email = sanitize_key(email)
    otp_ref = db.reference(f'otps/{sanitized_email}')
    otp_ref.delete()

def update_otp_attempts(email: str, attempts: int):
    """Update OTP attempt count in Firebase"""
    sanitized_email = sanitize_key(email)
    otp_ref = db.reference(f'otps/{sanitized_email}/attempts')
    otp_ref.set(attempts)

def send_otp_email(email: str, otp: str):
    """Send OTP code via email (runs in background task)"""
    try:
        if not EMAIL_ADDRESS or not EMAIL_PASSWORD:
            logger.error("❌ Email configuration missing. Set EMAIL_ADDRESS and EMAIL_PASSWORD.")
            return False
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
        
        # Check if domain is allowed (optional .edu wildcard + allowlist)
        allowed_domains = [d.strip() for d in ALLOWED_EMAIL_DOMAINS if d.strip()]
        is_edu_domain = email_domain.endswith(".edu")
        if not (ALLOW_ANY_EDU and is_edu_domain) and email_domain not in allowed_domains:
            logger.warning(f"Disallowed domain: {email_domain}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "Email domain not allowed. Please use an approved domain."
            })
        
        # Generate 6-digit OTP
        import random
        otp = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        logger.info(f"Generated OTP for {email}: {otp}")
        
        # Store OTP with expiration (3 minutes) in Firebase
        from datetime import datetime, timedelta
        expiry = datetime.now() + timedelta(minutes=3)
        store_otp(email, otp, expiry, attempts=0)
        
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
        
        # Retrieve OTP from Firebase
        stored_data = get_otp(email)
        
        # Check if OTP exists for this email
        if not stored_data:
            logger.warning(f"OTP not found for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "OTP expired or not found. Please request a new one."
            })
        
        # Check expiration
        from datetime import datetime
        if datetime.now() > stored_data["expires"]:
            delete_otp(email)
            logger.warning(f"OTP expired for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "OTP expired. Please request a new one."
            })
        
        # Check attempts (max 5)
        if stored_data["attempts"] >= 5:
            delete_otp(email)
            logger.warning(f"Too many failed attempts for {email}")
            return templates.TemplateResponse("instructor_login.html", {
                "request": request,
                "error": "Too many failed attempts. Please request a new OTP."
            })
        
        # Verify OTP
        if otp == stored_data["otp"]:
            # Clear OTP from Firebase
            delete_otp(email)
            
            # Create session
            request.session["instructor_email"] = email
            request.session["is_instructor"] = True
            
            logger.info(f"Successful login for {email}")
            
            # Redirect to loading screen (preload data)
            return RedirectResponse(url="/instructor/loading", status_code=303)
        else:
            # Increment attempts in Firebase
            new_attempts = stored_data["attempts"] + 1
            update_otp_attempts(email, new_attempts)
            attempts_remaining = 5 - new_attempts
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

@app.get("/instructor/loading", response_class=HTMLResponse)
async def instructor_loading(request: Request):
    """Loading screen while preloading instructor data"""
    instructor_email = request.session.get("instructor_email")
    if not instructor_email:
        return RedirectResponse(url="/instructor/login", status_code=303)

    return templates.TemplateResponse("instructor_loading.html", {
        "request": request,
        "instructor_email": instructor_email
    })

@app.get("/instructor/preload")
async def instructor_preload(request: Request):
    """Preload instructor data into cache"""
    instructor_email = request.session.get("instructor_email")
    if not instructor_email:
        return JSONResponse({"success": False, "error": "Unauthorized"}, status_code=401)

    try:
        tests, cached = get_cached_instructor_tests(instructor_email)
        request.session["instructor_preloaded"] = True
        return JSONResponse({
            "success": True,
            "cached": cached,
            "test_count": len(tests)
        })
    except Exception as e:
        logger.error(f"Preload error: {e}")
        return JSONResponse({"success": False, "error": "Preload failed"}, status_code=500)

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
        
        # Invalidate the instructor's cache to reflect the deletion
        if instructor_email in instructor_cache:
            del instructor_cache[instructor_email]
        
        logging.info(f"Quiz {assignment_id} deleted by {instructor_email}")
        return JSONResponse({"success": True})
        
    except Exception as e:
        logging.error(f"Error deleting quiz {assignment_id}: {e}")
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)

@app.get("/instructor/dashboard", response_class=HTMLResponse)
async def instructor_dashboard(request: Request, page: int = 1):
    """Display instructor's dashboard with their quizzes (paginated)"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return RedirectResponse(url="/instructor/dashboard", status_code=303)
    
    try:
        all_tests, _ = get_cached_instructor_tests(instructor_email)
        
        # Pagination settings
        page_size = 20
        total_tests = len(all_tests)
        total_pages = (total_tests + page_size - 1) // page_size
        page = max(1, min(page, total_pages or 1))
        
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        tests = all_tests[start_idx:end_idx]
        
        # Calculate total participants attended across all quizzes
        total_participants_attended = sum(test.get('attempted_count', 0) for test in all_tests)
        
        return templates.TemplateResponse("instructor_dashboard.html", {
            "request": request,
            "instructor_email": instructor_email,
            "tests": tests,
            "page": page,
            "total_pages": total_pages,
            "total_tests": total_tests,
            "total_participants_attended": total_participants_attended,
            "has_prev": page > 1,
            "has_next": page < total_pages
        })
        
    except Exception as e:
        print(f"Error loading dashboard: {e}")
        return templates.TemplateResponse("instructor_dashboard.html", {
            "request": request,
            "instructor_email": instructor_email,
            "tests": [],
            "page": 1,
            "total_pages": 0,
            "total_tests": 0,
            "total_participants_attended": 0,
            "has_prev": False,
            "has_next": False
        })

@app.get("/quiz_edit.html", response_class=HTMLResponse)
async def quiz_edit(request: Request, assignment_id: str):
    """Display quiz edit page with quiz details"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return RedirectResponse(url="/instructor/login", status_code=303)
    
    try:
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return templates.TemplateResponse("quiz_edit.html", {
                "request": request,
                "error": "Quiz not found"
            })
        
        # Verify ownership
        if quiz_data.get("created_by") != instructor_email:
            return templates.TemplateResponse("quiz_edit.html", {
                "request": request,
                "error": "You don't have permission to edit this quiz"
            })
        
        # Get all quiz fields
        quiz_name = quiz_data.get("testName", "")
        time_limit = quiz_data.get("time", 0)
        max_attempts = quiz_data.get("max_attempt", 1)
        problem_statement = quiz_data.get("problemStatement", "")
        test_cases = quiz_data.get("testCases", "")
        constraints = quiz_data.get("constraints", "")
        participants_id = quiz_data.get("participants_id", [])
        created_date = quiz_data.get("created_at", "")
        
        # Get code description - generate if missing
        code_description = quiz_data.get("code_description", "")
        if not code_description and problem_statement:
            # Generate code if it doesn't exist
            code_description = code_solution_generator(
                problem_statement,
                test_cases if test_cases else "No test cases provided",
                constraints if constraints else "No constraints specified"
            )
            # Save it for future use
            quiz_data["code_description"] = code_description
            quiz_ref.set(quiz_data)
        
        code_lines = code_description.split('\n') if code_description else []
        num_questions = len(code_lines)
        
        distractors = normalize_distractors(quiz_data.get("distractors", {}))

        return templates.TemplateResponse("quiz_edit.html", {
            "request": request,
            "quiz_id": assignment_id,
            "quiz_name": quiz_name,
            "code_description": code_description,
            "code_lines": code_lines,
            "num_questions": num_questions,
            "time_limit": time_limit,
            "max_attempts": max_attempts,
            "total_participants": len(participants_id),
            "created_date": created_date,
            "distractors": distractors,
            "quiz_data": {
                "problem_statement": problem_statement,
                "test_cases": test_cases,
                "constraints": constraints,
                "participants_id": participants_id
            }
        })
        
    except Exception as e:
        print(f"Error loading quiz edit: {e}")
        return templates.TemplateResponse("quiz_edit.html", {
            "request": request,
            "error": f"Error: {str(e)}"
        })

@app.post("/regenerate_code")
async def regenerate_code(payload: dict = Body(...)):
    """Regenerate code from problem statement"""
    try:
        problem_statement = payload.get("code_description", "")
        test_cases = payload.get("test_cases", "")
        constraints = payload.get("constraints", "")
        
        if not problem_statement:
            return {"success": False, "error": "Problem statement is required"}
        
        # Generate new code
        code = code_solution_generator(
            problem_statement,
            test_cases if test_cases else "No test cases provided",
            constraints if constraints else "No constraints specified"
        )
        
        return {"success": True, "code": code}
        
    except Exception as e:
        print(f"Error regenerating code: {e}")
        return {"success": False, "error": str(e)}

@app.post("/update_quiz/{assignment_id}")
async def update_quiz(request: Request, assignment_id: str, payload: dict = Body(...)):
    """Update quiz details and regenerate code"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return {"success": False, "error": "Not authenticated"}
    
    try:
        # Get existing quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return {"success": False, "error": "Quiz not found"}
        
        # Verify ownership
        if quiz_data.get("created_by") != instructor_email:
            return {"success": False, "error": "You don't have permission to edit this quiz"}
        
        # Extract and regenerate code
        problem_statement = payload.get("problem_statement", "")
        test_cases = payload.get("test_cases", "")
        constraints = payload.get("constraints", "")
        
        # Generate new code from problem statement
        code = code_solution_generator(
            problem_statement,
            test_cases if test_cases else "No test cases provided",
            constraints if constraints else "No constraints specified"
        )
        
        # Update quiz data
        updated_data = {
            **quiz_data,
            "testName": payload.get("testName", quiz_data.get("testName")),
            "time": int(payload.get("time", 0)),
            "max_attempt": int(payload.get("max_attempt", 1)),
            "problemStatement": problem_statement,
            "testCases": test_cases,
            "constraints": constraints,
            "participants_id": payload.get("participants_id", []),
            "solution": code,
            "code_description": code,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        # Save updated data to Firebase
        quiz_ref.set(updated_data)
        
        return {"success": True, "message": "Quiz updated successfully"}
        
    except Exception as e:
        print(f"Error updating quiz: {e}")
        return {"success": False, "error": str(e)}

@app.get("/quiz_details.html", response_class=HTMLResponse)
async def quiz_details(request: Request, assignment_id: str):
    """Display quiz details with participant analytics"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return RedirectResponse(url="/instructor/login", status_code=303)
    
    try:
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return templates.TemplateResponse("quiz_details.html", {
                "request": request,
                "error": "Quiz not found"
            })
        
        # Verify ownership
        if quiz_data.get("created_by") != instructor_email:
            return templates.TemplateResponse("quiz_details.html", {
                "request": request,
                "error": "You don't have permission to view this quiz"
            })
        
        # Get participants
        participants_list = quiz_data.get("participants_id", [])
        total_participants = len(participants_list)
        
        # Fetch participant scores
        participants = []
        participants_seen = set()
        completed_count = 0
        in_progress_count = 0
        
        # Helper function to calculate time on task
        def calculate_time_on_task(scores_data):
            if not scores_data:
                return "N/A", "N/A", "N/A"
            
            timestamps = sorted(scores_data.keys())
            if not timestamps:
                return "N/A", "N/A", "N/A"
            
            start_timestamp = timestamps[0]
            end_timestamp = timestamps[-1]
            
            try:
                from datetime import datetime
                # Unsanitize timestamps: replace underscores with colons (reverse of sanitize_key)
                start_iso = start_timestamp.replace('_', ':').replace('Z', '+00:00')
                end_iso = end_timestamp.replace('_', ':').replace('Z', '+00:00')
                
                start_dt = datetime.fromisoformat(start_iso)
                end_dt = datetime.fromisoformat(end_iso)
                time_diff = round((end_dt - start_dt).total_seconds() / 60)  # Convert to minutes, rounded
                time_str = f"{time_diff} min"
                
                # Format times for display (more readable)
                start_display = start_dt.strftime("%I:%M:%S %p")  # 02:10:02 PM
                end_display = end_dt.strftime("%I:%M:%S %p")      # 02:10:41 PM
            except Exception as e:
                time_str = "N/A"
                start_display = start_timestamp
                end_display = end_timestamp
            
            return time_str, start_display, end_display
        
        # First, add registered participants from participants_id list
        for email in participants_list:
            sanitized_email = sanitize_key(email)
            participants_seen.add(sanitized_email)
            
            # Try registered group first
            scores_ref = db.reference(f'scores/{assignment_id}/registered/{sanitized_email}')
            scores_data = scores_ref.get()
            
            if not scores_data:
                # Try unregistered group
                scores_ref = db.reference(f'scores/{assignment_id}/_unregistered/{sanitized_email}')
                scores_data = scores_ref.get()
            
            if scores_data:
                correct_count = 0
                wrong_count = 0
                
                for timestamp, answer_data in scores_data.items():
                    if answer_data.get("Correct", False):
                        correct_count += 1
                    else:
                        wrong_count += 1
                
                total_answers = correct_count + wrong_count
                score_percentage = int((correct_count / total_answers * 100)) if total_answers > 0 else 0
                
                time_on_task, start_time, end_time = calculate_time_on_task(scores_data)
                
                participants.append({
                    "email": email,
                    "correct_count": correct_count,
                    "wrong_count": wrong_count,
                    "score_percentage": score_percentage,
                    "status": "Finished",
                    "time_on_task": time_on_task,
                    "start_time": start_time,
                    "end_time": end_time,
                    "tab_switches": 0
                })
                completed_count += 1
            else:
                participants.append({
                    "email": email,
                    "correct_count": 0,
                    "wrong_count": 0,
                    "score_percentage": 0,
                    "status": "Not Started",
                    "time_on_task": "N/A",
                    "start_time": "N/A",
                    "end_time": "N/A",
                    "tab_switches": 0
                })
                in_progress_count += 1
        
        # Also fetch unregistered students who took the quiz
        try:
            unregistered_ref = db.reference(f'scores/{assignment_id}/_unregistered')
            unregistered_data = unregistered_ref.get()
            
            if unregistered_data:
                for sanitized_email, scores_data in unregistered_data.items():
                    # Skip if already added from registered list
                    if sanitized_email in participants_seen:
                        continue
                    
                    # Reconstruct email from sanitized key
                    email = sanitized_email.replace("_", ".")
                    
                    correct_count = 0
                    wrong_count = 0
                    
                    for timestamp, answer_data in scores_data.items():
                        if answer_data.get("Correct", False):
                            correct_count += 1
                        else:
                            wrong_count += 1
                    
                    total_answers = correct_count + wrong_count
                    score_percentage = int((correct_count / total_answers * 100)) if total_answers > 0 else 0
                    
                    time_on_task, start_time, end_time = calculate_time_on_task(scores_data)
                    
                    participants.append({
                        "email": email,
                        "correct_count": correct_count,
                        "wrong_count": wrong_count,
                        "score_percentage": score_percentage,
                        "status": "Finished",
                        "time_on_task": time_on_task,
                        "start_time": start_time,
                        "end_time": end_time,
                        "tab_switches": 0
                    })
                    completed_count += 1
                    total_participants = max(total_participants, len(participants))
        except Exception:
            pass  # Silently handle if no unregistered students
        
        return templates.TemplateResponse("quiz_details.html", {
            "request": request,
            "quiz_name": quiz_data.get("testName", "Untitled Quiz"),
            "assignment_id": assignment_id,
            "participants": participants,
            "total_participants": total_participants,
            "completed_count": completed_count,
            "in_progress_count": in_progress_count,
            "time_limit": quiz_data.get("time", "N/A")
        })
        
    except Exception as e:
        print(f"Error loading quiz details: {e}")
        return templates.TemplateResponse("quiz_details.html", {
            "request": request,
            "error": f"Error: {str(e)}"
        })

@app.get("/participant_details.html", response_class=HTMLResponse)
async def participant_details(request: Request, assignment_id: str, email: str):
    """Display detailed analytics for a specific participant"""
    instructor_email = request.session.get("instructor_email")
    
    if not instructor_email:
        return RedirectResponse(url="/instructor/login", status_code=303)
    
    try:
        # Verify quiz ownership
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data or quiz_data.get("created_by") != instructor_email:
            return templates.TemplateResponse("participant_details.html", {
                "request": request,
                "error": "Unauthorized access"
            })
        
        sanitized_email = sanitize_key(email)
        
        # Try registered group first
        scores_ref = db.reference(f'scores/{assignment_id}/registered/{sanitized_email}')
        scores_data = scores_ref.get()
        
        if not scores_data:
            # Try unregistered group
            scores_ref = db.reference(f'scores/{assignment_id}/_unregistered/{sanitized_email}')
            scores_data = scores_ref.get()
        
        answers = []
        correct_count = 0
        wrong_count = 0
        total_time_on_task = "N/A"
        
        if scores_data:
            # Calculate time on task
            timestamps = sorted(scores_data.keys())
            total_time_on_task = "N/A"
            if timestamps and len(timestamps) > 0:
                try:
                    from datetime import datetime
                    # Unsanitize timestamps: replace underscores with colons
                    start_ts = timestamps[0].replace('_', ':')
                    end_ts = timestamps[-1].replace('_', ':')
                    
                    start_dt = datetime.fromisoformat(start_ts.replace('Z', '+00:00'))
                    end_dt = datetime.fromisoformat(end_ts.replace('Z', '+00:00'))
                    time_diff = round((end_dt - start_dt).total_seconds() / 60)  # Convert to minutes, rounded
                    total_time_on_task = f"{time_diff} min"
                except Exception as e:
                    print(f"Total time calculation error: {e}")
                    total_time_on_task = "N/A"
            
            # Process answers with time calculations
            sorted_items = sorted(scores_data.items())
            for idx, (timestamp, answer_data) in enumerate(sorted_items):
                is_correct = answer_data.get("Correct", False)
                if is_correct:
                    correct_count += 1
                else:
                    wrong_count += 1
                
                # Calculate time spent on this line
                time_spent = "N/A"
                line_number = answer_data.get("Line", 0)
                
                # Find next answer's timestamp
                if idx + 1 < len(sorted_items):
                    next_timestamp, next_answer = sorted_items[idx + 1]
                    try:
                        from datetime import datetime
                        # Unsanitize timestamps
                        current_ts = timestamp.replace('_', ':')
                        next_ts = next_timestamp.replace('_', ':')
                        
                        current_dt = datetime.fromisoformat(current_ts.replace('Z', '+00:00'))
                        next_dt = datetime.fromisoformat(next_ts.replace('Z', '+00:00'))
                        time_diff = int((next_dt - current_dt).total_seconds())  # In seconds
                        
                        if time_diff < 60:
                            time_spent = f"{time_diff}s"
                        else:
                            time_spent = f"{int(time_diff / 60)}m {int(time_diff % 60)}s"
                    except Exception as e:
                        print(f"Time spent calculation error: {e}")
                        time_spent = "N/A"
                
                answers.append({
                    "line_number": line_number,
                    "correct_code": answer_data.get("CorrectAnswer", ""),
                    "selected_code": answer_data.get("Answer", ""),
                    "is_correct": is_correct,
                    "attempt": answer_data.get("Attempt", 0),
                    "time_spent": time_spent,
                    "timestamp": timestamp
                })
        
        total_answers = correct_count + wrong_count
        score_percentage = int((correct_count / total_answers * 100)) if total_answers > 0 else 0
        
        return templates.TemplateResponse("participant_details.html", {
            "request": request,
            "participant_email": email,
            "status": "Finished" if answers else "Not Started",
            "correct_count": correct_count,
            "wrong_count": wrong_count,
            "score_percentage": score_percentage,
            "time_on_task": total_time_on_task,
            "answers": answers
        })
        
    except Exception as e:
        print(f"Error loading participant details: {e}")
        return templates.TemplateResponse("participant_details.html", {
            "request": request,
            "error": f"Error: {str(e)}"
        })

@app.get("/student_v1.html", response_class=HTMLResponse)
async def read_student(request: Request):
    return templates.TemplateResponse("student_v1.html", {"request": request})

@app.get("/student_results/{assignment_id}/{email}", response_class=HTMLResponse)
async def student_results(request: Request, assignment_id: str, email: str):
    """Display detailed performance results for a student"""
    try:
        from urllib.parse import unquote
        # URL decode the email
        email = unquote(email)
        print(f"DEBUG: student_results called with assignment_id={assignment_id}, email={email}")
        
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            print(f"DEBUG: Quiz not found for {assignment_id}")
            return templates.TemplateResponse("student_v1.html", {
                "request": request,
                "error_message": "Quiz not found"
            })
        
        # Get student's score data
        sanitized_email = sanitize_key(email)
        print(f"DEBUG: sanitized_email={sanitized_email}")
        
        # Check if student is registered
        registered_emails = quiz_data.get("participants_id", [])
        print(f"DEBUG: registered_emails={registered_emails}")
        is_registered = email in registered_emails
        print(f"DEBUG: is_registered={is_registered}")
        
        # Try appropriate group first
        group = "registered" if is_registered else "_unregistered"
        print(f"DEBUG: trying group={group}, path=scores/{assignment_id}/{group}/{sanitized_email}")
        scores_ref = db.reference(f'scores/{assignment_id}/{group}/{sanitized_email}')
        scores_data = scores_ref.get()
        print(f"DEBUG: scores_data from {group}={scores_data}")
        
        # If not found, try the other group
        if not scores_data:
            other_group = "_unregistered" if is_registered else "registered"
            print(f"DEBUG: trying other group={other_group}")
            scores_ref = db.reference(f'scores/{assignment_id}/{other_group}/{sanitized_email}')
            scores_data = scores_ref.get()
            print(f"DEBUG: scores_data from {other_group}={scores_data}")
        
        if not scores_data:
            print(f"DEBUG: No scores found, returning empty page")
            return templates.TemplateResponse("student_v4.html", {
                "request": request,
                "quiz_name": quiz_data.get("testName", "Quiz"),
                "student_email": email,
                "correct_count": 0,
                "wrong_count": 0,
                "time_on_task": "N/A",
                "submissions": [],
                "message": "No submission data found"
            })
        
        # Calculate statistics
        correct_count = 0
        wrong_count = 0
        submissions = []
        total_time_on_task = "N/A"
        
        # Calculate time on task
        timestamps = sorted(scores_data.keys())
        print(f"DEBUG: timestamps={timestamps}")
        if timestamps and len(timestamps) > 1:
            try:
                from datetime import datetime
                # Unsanitize timestamps: replace underscores back to colons
                start_ts = timestamps[0].replace('_', ':')
                end_ts = timestamps[-1].replace('_', ':')
                
                print(f"DEBUG: start_ts={start_ts}, end_ts={end_ts}")
                
                start_dt = datetime.fromisoformat(start_ts.replace('Z', '+00:00'))
                end_dt = datetime.fromisoformat(end_ts.replace('Z', '+00:00'))
                time_diff = round((end_dt - start_dt).total_seconds() / 60)  # Convert to minutes, rounded
                
                # Ensure minimum 1 minute if there are multiple submissions
                if time_diff < 1 and len(timestamps) > 1:
                    time_diff = 1
                    
                total_time_on_task = f"{time_diff} min"
                print(f"DEBUG: calculated total_time_on_task={total_time_on_task}")
            except Exception as e:
                print(f"Time calculation error: {e}")
                total_time_on_task = "N/A"
        elif len(timestamps) == 1:
            # Single submission, estimate 1 minute
            total_time_on_task = "1 min"
        else:
            total_time_on_task = "N/A"
        
        # Process answers with time calculations
        sorted_items = sorted(scores_data.items())
        for idx, (timestamp, answer_data) in enumerate(sorted_items):
            if isinstance(answer_data, dict):
                is_correct = answer_data.get("Correct", False)
                if is_correct:
                    correct_count += 1
                else:
                    wrong_count += 1
                
                # Calculate time spent on this line
                time_spent = "N/A"
                
                # Find next answer's timestamp
                if idx + 1 < len(sorted_items):
                    next_timestamp, next_answer = sorted_items[idx + 1]
                    try:
                        from datetime import datetime
                        # Unsanitize timestamps
                        current_ts = timestamp.replace('_', ':')
                        next_ts = next_timestamp.replace('_', ':')
                        
                        current_dt = datetime.fromisoformat(current_ts.replace('Z', '+00:00'))
                        next_dt = datetime.fromisoformat(next_ts.replace('Z', '+00:00'))
                        time_diff = int((next_dt - current_dt).total_seconds())  # In seconds
                        
                        if time_diff < 60:
                            time_spent = f"{time_diff}s"
                        else:
                            time_spent = f"{int(time_diff / 60)}m {int(time_diff % 60)}s"
                    except Exception as e:
                        print(f"Time spent calculation error: {e}")
                        time_spent = "N/A"
                else:
                    # For the last submission, estimate 2s if no time data available
                    time_spent = "2s"
                
                submissions.append({
                    "line": answer_data.get("Line", "N/A"),
                    "answer": answer_data.get("Answer", "N/A"),
                    "correct_answer": answer_data.get("CorrectAnswer", "N/A"),
                    "is_correct": is_correct,
                    "attempt": answer_data.get("Attempt", 1),
                    "time_spent": time_spent
                })
        
        # Sort submissions by line number
        submissions.sort(key=lambda x: int(x["line"]) if str(x["line"]).isdigit() else 0)
        
        print(f"DEBUG: Final data - correct_count={correct_count}, wrong_count={wrong_count}, time_on_task={total_time_on_task}, submissions count={len(submissions)}")
        print(f"DEBUG: submissions={submissions}")
        
        return templates.TemplateResponse("student_v4.html", {
            "request": request,
            "quiz_name": quiz_data.get("testName", "Quiz"),
            "student_email": email,
            "correct_count": correct_count,
            "wrong_count": wrong_count,
            "time_on_task": total_time_on_task,
            "submissions": submissions
        })
        
    except Exception as e:
        print(f"Error loading student results: {e}")
        import traceback
        traceback.print_exc()
        return templates.TemplateResponse("student_v4.html", {
            "request": request,
            "quiz_name": "Quiz",
            "student_email": email,
            "correct_count": 0,
            "wrong_count": 0,
            "time_on_task": "N/A",
            "submissions": [],
            "message": f"Error loading results: {str(e)}"
        })

@app.get("/student_v4.html", response_class=HTMLResponse)
async def read_student_v4(request: Request):
    # This route shouldn't be accessed directly; redirect to home
    return RedirectResponse(url="/student_v1.html", status_code=303)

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
    return templates.TemplateResponse("teacher_wizard.html", {"request": request})

@app.post("/instructor/save_quiz")
async def save_quiz(request: Request, payload: dict = Body(...)):
    """Save quiz from unified wizard (JSON)."""
    instructor_email = request.session.get("instructor_email")

    if not instructor_email:
        return JSONResponse({"success": False, "error": "Not authenticated"}, status_code=401)

    # Required fields
    test_name = (payload.get("testName") or "").strip()
    problem_statement = (payload.get("problemStatement") or "").strip()
    max_attempt = int(payload.get("max_attempt", 1))
    if not test_name:
        return JSONResponse({"success": False, "error": "Quiz name is required."}, status_code=400)
    if not problem_statement:
        return JSONResponse({"success": False, "error": "Problem statement is required."}, status_code=400)
    if max_attempt < 1:
        return JSONResponse({"success": False, "error": "Max attempts must be at least 1."}, status_code=400)

    assignment_id = payload.get("assignment_id") or str(uuid.uuid4())
    participants_email = payload.get("participants_email", "")
    participants_id = [email.strip() for email in participants_email.split(',') if email.strip()] if participants_email else []

    try:
        test_data = {
            "assignment_id": assignment_id,
            "testName": test_name,
            "problemStatement": problem_statement,
            "constraints": payload.get("constraints", ""),
            "testCases": payload.get("testCases", ""),
            "solution": payload.get("solution", ""),
            "max_attempt": max_attempt,
            "time": int(payload.get("time", 0)),
            "timestamp": datetime.utcnow().isoformat() + 'Z',
            "participants_id": participants_id,
            "created_by": instructor_email,
            "created_at": datetime.utcnow().isoformat() + 'Z'
        }

        db.reference(f'assignments/{assignment_id}').set(test_data)
        db.reference(f'instructors/{sanitize_key(instructor_email)}/assignments/{assignment_id}').set(True)

        # Invalidate instructor cache to reflect new quiz
        if instructor_email in instructor_cache:
            del instructor_cache[instructor_email]

        return JSONResponse({"success": True, "assignment_id": assignment_id})
    except Exception as e:
        print(f"Error saving quiz (wizard): {e}")
        return JSONResponse({"success": False, "error": "Failed to save quiz"}, status_code=500)

@app.post("/instructor/generate_distractors")
async def generate_distractors(payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        line_text = payload.get("line_text", "")
        existing_distractors = payload.get("existing_distractors", [])
        if not line_text.strip():
            return {"distractors": []}

        problem_statement = payload.get("problem_statement", "")
        constraints = payload.get("constraints", "")
        test_cases = payload.get("test_cases", "")
        if assignment_id:
            assignment_data = db.reference(f'assignments/{assignment_id}').get() or {}
            problem_statement = assignment_data.get("problemStatement", "")
            constraints = assignment_data.get("constraints", "")
            test_cases = assignment_data.get("testCases", "")

            stored_all = normalize_distractors(assignment_data.get("distractors", {}))
            stored = stored_all.get(str(payload.get("line_index", "")), {})
            stored_list = stored.get("distractors", []) if isinstance(stored, dict) else []
            existing_distractors = list({*existing_distractors, *stored_list})

        distractor1, distractor2 = distractors_generator(
            line_text,
            problem_statement=problem_statement,
            constraints=constraints,
            test_cases=test_cases,
            correct_line=line_text,
            existing_distractors=existing_distractors
        )
        distractors = [
            extract_python_code(distractor1).strip(),
            extract_python_code(distractor2).strip()
        ]
        distractors = [d for d in distractors if d]

        return {"distractors": distractors}
    except Exception as e:
        print(f"Error generating distractors: {e}")
        return JSONResponse({"error": "Failed to generate distractors"}, status_code=500)

@app.post("/instructor/save_distractors")
async def save_distractors(request: Request, payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        distractors = payload.get("distractors", {})

        if not assignment_id:
            return JSONResponse({"success": False, "error": "Missing assignment_id"}, status_code=400)

        db.reference(f'assignments/{assignment_id}/distractors').set(distractors)

        # Invalidate instructor cache when distractors are saved
        instructor_email = request.session.get("instructor_email")
        if instructor_email and instructor_email in instructor_cache:
            del instructor_cache[instructor_email]

        return {"success": True, "redirect_url": f"/instructor/distractors/summary?assignment_id={assignment_id}"}
    except Exception as e:
        print(f"Error saving distractors: {e}")
        return JSONResponse({"success": False, "error": "Failed to save distractors"}, status_code=500)

@app.post("/instructor/generate_single_distractor")
async def generate_single_distractor(payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        line_text = payload.get("line_text", "")
        existing_distractors = payload.get("existing_distractors", [])
        if not line_text.strip():
            return {"distractor": ""}

        problem_statement = ""
        constraints = ""
        test_cases = ""
        if assignment_id:
            assignment_data = db.reference(f'assignments/{assignment_id}').get() or {}
            problem_statement = assignment_data.get("problemStatement", "")
            constraints = assignment_data.get("constraints", "")
            test_cases = assignment_data.get("testCases", "")

            stored_all = normalize_distractors(assignment_data.get("distractors", {}))
            stored = stored_all.get(str(payload.get("line_index", "")), {})
            stored_list = stored.get("distractors", []) if isinstance(stored, dict) else []
            existing_distractors = list({*existing_distractors, *stored_list})

        d1, d2 = distractors_generator(
            line_text,
            problem_statement=problem_statement,
            constraints=constraints,
            test_cases=test_cases,
            correct_line=line_text,
            existing_distractors=existing_distractors
        )

        candidates = [extract_python_code(d1).strip(), extract_python_code(d2).strip()]
        candidates = [c for c in candidates if c and c not in existing_distractors and c != line_text]
        distractor = candidates[0] if candidates else ""

        return {"distractor": distractor}
    except Exception as e:
        print(f"Error generating single distractor: {e}")
        return JSONResponse({"error": "Failed to generate distractor"}, status_code=500)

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

        # Get instructor-created distractors from database
        instructor_distractors = normalize_distractors(data.get("distractors", {}))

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

            # Get instructor-created distractors for this line
            line_distractors_data = instructor_distractors.get(str(index), {})
            
            # For the first line (index 0), don't show distractors
            if index == 0:
                choices = [current_line]
            elif isinstance(line_distractors_data, dict) and line_distractors_data.get("distractors"):
                # Use ONLY instructor-created distractors (no AI fallback)
                instructor_created = line_distractors_data.get("distractors", [])
                
                # Apply proper indentation to each distractor
                indented_distractors = [indentation + d.strip() for d in instructor_created if d.strip()]
                
                # Combine correct answer with distractors and shuffle
                choices = [current_line] + indented_distractors
                random.shuffle(choices)
            else:
                # If no instructor distractors exist, show only the correct line
                choices = [current_line]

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


def normalize_distractors(raw):
    if isinstance(raw, list):
        normalized = {}
        for idx, entry in enumerate(raw):
            if entry is None:
                continue
            normalized[str(idx)] = entry
        return normalized
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}
    return {}

@app.get("/download_quiz_all_participants_csv")
async def download_quiz_all_participants_csv(assignment_id: str):
    """Download all participants' quiz results as CSV"""
    try:
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return {"success": False, "error": "Quiz not found"}
        
        # Collect all participant emails from both groups
        all_participants = set()
        
        # Get registered participants
        registered_emails = quiz_data.get("participants_id", [])
        if isinstance(registered_emails, dict):
            registered_emails = list(registered_emails.keys())
        elif isinstance(registered_emails, str):
            registered_emails = [registered_emails]
        
        for email in registered_emails:
            all_participants.add(email)
        
        # Get emails from actual submissions
        registered_ref = db.reference(f'scores/{assignment_id}/registered')
        registered_data = registered_ref.get()
        if registered_data and isinstance(registered_data, dict):
            for sanitized_email in registered_data.keys():
                # Unsanitize email (underscores to dots)
                email = sanitized_email.replace('_', '.')
                all_participants.add(email)
        
        unregistered_ref = db.reference(f'scores/{assignment_id}/_unregistered')
        unregistered_data = unregistered_ref.get()
        if unregistered_data and isinstance(unregistered_data, dict):
            for sanitized_email in unregistered_data.keys():
                # Unsanitize email
                email = sanitized_email.replace('_', '.')
                all_participants.add(email)
        
        # Build CSV content
        import csv
        import io
        from datetime import datetime
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow(['Email', 'Line', 'Correct Answer', 'Student Answer', 'Result', 'Time Spent', 'Attempt'])
        
        # Process each participant
        for email in sorted(all_participants):
            sanitized_email = sanitize_key(email)
            
            # Check if student is registered
            is_registered = email in registered_emails
            group = "registered" if is_registered else "_unregistered"
            
            # Try appropriate group first
            scores_ref = db.reference(f'scores/{assignment_id}/{group}/{sanitized_email}')
            scores_data = scores_ref.get()
            
            # If not found, try the other group
            if not scores_data:
                other_group = "_unregistered" if is_registered else "registered"
                scores_ref = db.reference(f'scores/{assignment_id}/{other_group}/{sanitized_email}')
                scores_data = scores_ref.get()
            
            if scores_data and isinstance(scores_data, dict):
                sorted_items = sorted(scores_data.items())
                
                for idx, (timestamp, answer_data) in enumerate(sorted_items):
                    if isinstance(answer_data, dict):
                        is_correct = answer_data.get("Correct", False)
                        
                        # Calculate time spent
                        time_spent = "N/A"
                        if idx + 1 < len(sorted_items):
                            next_timestamp, next_answer = sorted_items[idx + 1]
                            try:
                                current_ts = timestamp.replace('_', ':')
                                next_ts = next_timestamp.replace('_', ':')
                                
                                current_dt = datetime.fromisoformat(current_ts.replace('Z', '+00:00'))
                                next_dt = datetime.fromisoformat(next_ts.replace('Z', '+00:00'))
                                time_diff = int((next_dt - current_dt).total_seconds())
                                
                                if time_diff < 60:
                                    time_spent = f"{time_diff}s"
                                else:
                                    time_spent = f"{int(time_diff / 60)}m {int(time_diff % 60)}s"
                            except:
                                time_spent = "N/A"
                        
                        line_num = answer_data.get("Line", "N/A")
                        correct_answer = answer_data.get("CorrectAnswer", "")
                        student_answer = answer_data.get("Answer", "")
                        result = "Correct" if is_correct else "Incorrect"
                        attempt = answer_data.get("Attempt", 1)
                        
                        writer.writerow([email, line_num, correct_answer, student_answer, result, time_spent, attempt])
        
        # Return as file response
        from fastapi.responses import StreamingResponse
        
        content = output.getvalue()
        return StreamingResponse(
            iter([content]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=all_participants_{assignment_id}.csv"}
        )
        
    except Exception as e:
        print(f"Error generating CSV: {e}")
        return {"success": False, "error": str(e)}

@app.get("/download_participant_csv")
async def download_participant_csv(assignment_id: str, email: str):
    """Download participant quiz results as CSV"""
    try:
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return {"success": False, "error": "Quiz not found"}
        
        # Get student's score data
        sanitized_email = sanitize_key(email)
        
        # Check if student is registered
        registered_emails = quiz_data.get("participants_id", [])
        is_registered = email in registered_emails
        
        # Try appropriate group first
        group = "registered" if is_registered else "_unregistered"
        scores_ref = db.reference(f'scores/{assignment_id}/{group}/{sanitized_email}')
        scores_data = scores_ref.get()
        
        # If not found, try the other group
        if not scores_data:
            other_group = "_unregistered" if is_registered else "registered"
            scores_ref = db.reference(f'scores/{assignment_id}/{other_group}/{sanitized_email}')
            scores_data = scores_ref.get()
        
        if not scores_data:
            return {"success": False, "error": "No submission data found"}
        
        # Build CSV content
        import csv
        import io
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow(['Line', 'Correct Answer', 'Student Answer', 'Result', 'Time Spent', 'Attempt'])
        
        # Process answers
        correct_count = 0
        wrong_count = 0
        sorted_items = sorted(scores_data.items())
        
        for idx, (timestamp, answer_data) in enumerate(sorted_items):
            if isinstance(answer_data, dict):
                is_correct = answer_data.get("Correct", False)
                if is_correct:
                    correct_count += 1
                else:
                    wrong_count += 1
                
                # Calculate time spent
                time_spent = "N/A"
                if idx + 1 < len(sorted_items):
                    next_timestamp, next_answer = sorted_items[idx + 1]
                    try:
                        from datetime import datetime
                        current_ts = timestamp.replace('_', ':')
                        next_ts = next_timestamp.replace('_', ':')
                        
                        current_dt = datetime.fromisoformat(current_ts.replace('Z', '+00:00'))
                        next_dt = datetime.fromisoformat(next_ts.replace('Z', '+00:00'))
                        time_diff = int((next_dt - current_dt).total_seconds())
                        
                        if time_diff < 60:
                            time_spent = f"{time_diff}s"
                        else:
                            time_spent = f"{int(time_diff / 60)}m {int(time_diff % 60)}s"
                    except Exception as e:
                        time_spent = "N/A"
                
                line_num = answer_data.get("Line", "N/A")
                correct_answer = answer_data.get("CorrectAnswer", "")
                student_answer = answer_data.get("Answer", "")
                result = "Correct" if is_correct else "Incorrect"
                attempt = answer_data.get("Attempt", 1)
                
                writer.writerow([line_num, correct_answer, student_answer, result, time_spent, attempt])
        
        # Add summary section
        writer.writerow([])  # Empty row
        writer.writerow(['Summary'])
        writer.writerow(['Correct Answers', correct_count])
        writer.writerow(['Wrong Answers', wrong_count])
        writer.writerow(['Total Answers', correct_count + wrong_count])
        
        # Calculate total time
        timestamps = sorted(scores_data.keys())
        total_time = "N/A"
        if timestamps and len(timestamps) > 0:
            try:
                from datetime import datetime
                start_ts = timestamps[0].replace('_', ':')
                end_ts = timestamps[-1].replace('_', ':')
                
                start_dt = datetime.fromisoformat(start_ts.replace('Z', '+00:00'))
                end_dt = datetime.fromisoformat(end_ts.replace('Z', '+00:00'))
                time_diff = round((end_dt - start_dt).total_seconds() / 60)
                total_time = f"{time_diff} min"
            except:
                total_time = "N/A"
        
        writer.writerow(['Total Time on Task', total_time])
        
        # Return as file response
        from fastapi.responses import StreamingResponse
        
        content = output.getvalue()
        return StreamingResponse(
            iter([content]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={email}_quiz_results.csv"}
        )
        
    except Exception as e:
        print(f"Error generating CSV: {e}")
        return {"success": False, "error": str(e)}

@app.get("/get_code_snapshot")
async def get_code_snapshot(assignment_id: str, email: str, timestamp: str):
    """Get the student's code snapshot at a specific submission time"""
    try:
        # Get quiz data
        quiz_ref = db.reference(f'assignments/{assignment_id}')
        quiz_data = quiz_ref.get()
        
        if not quiz_data:
            return {"success": False, "error": "Quiz not found"}
        
        # Get student's score data
        sanitized_email = sanitize_key(email)
        
        # Check if student is registered
        registered_emails = quiz_data.get("participants_id", [])
        is_registered = email in registered_emails
        
        # Try appropriate group first
        group = "registered" if is_registered else "_unregistered"
        scores_ref = db.reference(f'scores/{assignment_id}/{group}/{sanitized_email}')
        scores_data = scores_ref.get()
        
        # If not found, try the other group
        if not scores_data:
            other_group = "_unregistered" if is_registered else "registered"
            scores_ref = db.reference(f'scores/{assignment_id}/{other_group}/{sanitized_email}')
            scores_data = scores_ref.get()
        
        if not scores_data:
            return {"success": False, "error": "No submission data found"}
        
        # Build code up to and including this timestamp
        code_lines = []
        sorted_items = sorted(scores_data.items())
        
        for ts, answer_data in sorted_items:
            if ts == timestamp:
                # This is our target submission
                code_lines.append(answer_data.get("Answer", ""))
                break
            else:
                # Add previous lines
                code_lines.append(answer_data.get("Answer", ""))
        
        # Join all lines with newlines
        code_snapshot = "\n".join(code_lines)
        
        return {"success": True, "code": code_snapshot}
        
    except Exception as e:
        print(f"Error getting code snapshot: {e}")
        return {"success": False, "error": str(e)}

@app.post("/log_answer")
async def log_answer(payload: dict = Body(...)):
    try:
        quiz_id = payload.get("QuizID")
        raw_user_id = payload.get("UserID", "anonymous")
        raw_timestamp = payload.get("Timestamp") or datetime.utcnow().isoformat() + 'Z'

        print(f"DEBUG log_answer: quiz_id={quiz_id}, raw_user_id={raw_user_id}, raw_timestamp={raw_timestamp}")

        # Sanitize
        user_id = sanitize_key(raw_user_id)
        timestamp = sanitize_key(raw_timestamp)

        print(f"DEBUG log_answer: sanitized user_id={user_id}, timestamp={timestamp}")

        # Check registration
        assignment_data = db.reference(f"assignments/{quiz_id}").get()
        registered_emails = assignment_data.get("participants_id", []) if assignment_data else []
        is_registered = raw_user_id in registered_emails

        print(f"DEBUG log_answer: registered_emails={registered_emails}, is_registered={is_registered}")

        # Log path
        group = "registered" if is_registered else "_unregistered"
        log_path = f"scores/{quiz_id}/{group}/{user_id}/{timestamp}"
        print(f"DEBUG log_answer: storing at path={log_path}")
        print(f"DEBUG log_answer: payload={payload}")
        
        db.reference(log_path).set(payload)

        return {"status": "success"}
    except Exception as e:
        print("Logging error:", e)
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}
    


@app.post("/mark_completed")
async def mark_completed(payload: dict = Body(...)):
    try:
        assignment_id = payload.get("assignment_id")
        email = sanitize_key(str(payload.get("email", "")))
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
        email = sanitize_key(str(payload.get("email", "")))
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
        # Extract clean code from markdown if needed
        correct_clean = extract_python_code(correct_solution)
        code_clean = code.strip()
        is_correct = code_clean.strip() == correct_clean.strip()
        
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

