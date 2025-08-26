# app.py
import os
import time
import PyPDF2
import sqlite3
import docx
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.utils import secure_filename
from db import (
    init_db,
    create_user,
    check_login,
    get_user_by_id,
    get_candidate_by_userid,
    update_candidate_profile,
    save_resume_path_for_user,
    get_db_connection,
    create_default_admin
)
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ---------- Config ----------
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "txt"}
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.secret_key = "supersecretkey"

UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB limit


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ---------- Home ----------
@app.route("/")
def home():
    return render_template("base.html")


# ---------- Registration ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        user_id = create_user(name, email, password, role)
        if user_id:
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        else:
            flash("Email already exists!", "danger")

    return render_template("register.html")



# ---------- Login ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = check_login(email, password)
        if user:
            session["user_id"] = user["UserID"]
            session["role"] = user["Role"]
            add_log(user["UserID"], "Logged in")

            if user["Role"] == "candidate":
                return redirect(url_for("candidate_dashboard"))
            elif user["Role"] == "recruiter":
                return redirect(url_for("recruiter_dashboard"))
            elif user["Role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            else:
                flash("Unknown role detected. Contact admin.", "danger")
                return redirect(url_for("login"))
        else:
            flash("Invalid email or password", "danger")

    return render_template("login.html")



# ---------- Logout ----------
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login"))


# ---------- Candidate Dashboard ----------
@app.route("/candidate/dashboard")
def candidate_dashboard():
    if "user_id" not in session or session.get("role") != "candidate":
        flash("Please login as candidate to access dashboard.", "danger")
        return redirect(url_for("login"))

    user = get_user_by_id(session["user_id"])
    candidate = get_candidate_by_userid(session["user_id"]) or {}
    return render_template("candidate_dashboard.html", user=user, candidate=candidate)



# ---------- Candidate Profile ----------
@app.route("/candidate/profile", methods=["GET", "POST"])
def candidate_profile():
    if "user_id" not in session or session.get("role") != "candidate":
        flash("Please login as candidate.", "danger")
        return redirect(url_for("login"))

    user = get_user_by_id(session["user_id"])
    candidate = get_candidate_by_userid(session["user_id"]) or {}

    if request.method == "POST":
        dob = request.form.get("dob") or None
        phone = request.form.get("phone") or None
        address = request.form.get("address") or None
        experience_years = request.form.get("experience_years") or None
        education = request.form.get("education") or None
        skills = request.form.get("skills") or None

        update_candidate_profile(
            session["user_id"],
            dob,
            phone,
            address,
            experience_years,
            education,
            skills
        )

        if "resume" in request.files:
            file = request.files["resume"]
            if file and file.filename != "" and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                prefix = f"{session['user_id']}_{int(time.time())}_"
                new_filename = prefix + filename
                filepath = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
                file.save(filepath)

                save_resume_path_for_user(session["user_id"], new_filename)
                flash("Profile updated and resume uploaded.", "success")
            elif file and file.filename != "":
                flash("File type not allowed. Use PDF/DOCX/TXT.", "danger")
            else:
                flash("Profile updated.", "success")
        else:
            flash("Profile updated.", "success")

        return redirect(url_for("candidate_dashboard"))

    return render_template("candidate_profile.html", user=user, candidate=candidate)



# ---------- Admin Dashboard ----------
@app.route("/admin/dashboard")
def admin_dashboard():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))
    return render_template("admin_dashboard.html")

# ---------- Recruiter Dashboard ----------
@app.route("/recruiter/dashboard", methods=["GET", "POST"])
def recruiter_dashboard():
    if "user_id" not in session or session["role"] != "recruiter":
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute(
        "SELECT u.Name, r.* FROM Recruiters r JOIN Users u ON r.UserID=u.UserID WHERE u.UserID = ?",
        (session["user_id"],)
    ).fetchone()

    if request.method == "POST":
        company = request.form["company"]
        designation = request.form["designation"]
        industry = request.form["industry"]
        location = request.form["location"]

        conn.execute(
            "UPDATE Recruiters SET CompanyName=?, Designation=?, Industry=?, Location=? WHERE UserID=?",
            (company, designation, industry, location, session["user_id"])
        )
        conn.commit()
        conn.close()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("recruiter_dashboard"))

    conn.close()
    return render_template("recruiter_dashboard.html", recruiter=recruiter)


@app.route("/recruiter/post_job", methods=["GET", "POST"])
def post_job():
    if "user_id" not in session or session["role"] != "recruiter":
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute(
        "SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)
    ).fetchone()

    if request.method == "POST":
        # Only read form data on POST
        title = request.form.get("title")
        desc = request.form.get("description")
        reqs = request.form.get("requirements")
        location = request.form.get("location")
        salary = request.form.get("salary")

        # Optional: validate
        if not title or not desc:
            flash("Title and description are required!", "danger")
            return redirect(url_for("post_job"))

        conn.execute(
            "INSERT INTO Jobs (RecruiterID, Title, Description, Requirements, Location, SalaryRange) VALUES (?, ?, ?, ?, ?, ?)",
            (recruiter["RecruiterID"], title, desc, reqs, location, salary)
        )
        conn.commit()
        flash("Job posted successfully!", "success")
        add_log(session["user_id"], f"Posted job: {title}")
        return redirect(url_for("recruiter_dashboard"))

    # GET request: just show the form
    return render_template("post_job.html")

# --- View My Jobs ---
@app.route("/recruiter/jobs")
def recruiter_jobs():
    if "user_id" not in session or session["role"] != "recruiter":
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute("SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)).fetchone()
    jobs = conn.execute("SELECT * FROM Jobs WHERE RecruiterID=?", (recruiter["RecruiterID"],)).fetchall()
    conn.close()

    return render_template("recruiter_jobs.html", jobs=jobs)


# --- Candidate Jobs ---
@app.route("/candidate/jobs")
def candidate_jobs():
    if "user_id" not in session or session["role"] != "candidate":
        flash("Please login as candidate.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    jobs = conn.execute("SELECT * FROM Jobs WHERE Status='open'").fetchall()
    conn.close()
    return render_template("candidate_jobs.html", jobs=jobs)



# --- Apply Job ---
@app.route("/candidate/jobs/<int:job_id>/apply", methods=["GET", "POST"])
def apply_job(job_id):
    if "user_id" not in session or session.get("role") != "candidate":
        flash("Please login as candidate.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    job = conn.execute("SELECT * FROM Jobs WHERE JobID=?", (job_id,)).fetchone()
    candidate = conn.execute("SELECT * FROM Candidates WHERE UserID=?", (session["user_id"],)).fetchone()

    if request.method == "POST":
        resume_text = request.form.get("resume_text", "").strip()
        cover_letter = request.form.get("cover_letter")

        file = request.files.get("resume_file")
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            file.save(filepath)
            resume_text = extract_text_from_file(filepath)

        if not resume_text:
            resume_text="No resume text provided"
        conn.execute(
            "INSERT INTO Applications (CandidateID, JobID, ResumeText, CoverLetter) VALUES (?, ?, ?, ?)",
            (candidate["CandidateID"], job_id, resume_text, cover_letter)
        )
        conn.commit()
        conn.close()
        flash("Application submitted successfully!", "success")
        add_log(session["user_id"], f"Applied for job {job_id}")
        return redirect(url_for("candidate_jobs"))

    conn.close()
    return render_template("candidate_apply.html", job=job, candidate=candidate)

# --- Candidate: View My Applications ---
@app.route("/candidate/my-applications")
def candidate_my_applications():
    if "user_id" not in session or session.get("role") != "candidate":
        flash("Please login as candidate.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    candidate = conn.execute("SELECT * FROM Candidates WHERE UserID=?", (session["user_id"],)).fetchone()
    applications = conn.execute("""
        SELECT a.ApplicationID, j.Title as JobTitle, a.Status
        FROM Applications a
        JOIN Jobs j ON a.JobID=j.JobID
        WHERE a.CandidateID=?
    """, (candidate["CandidateID"],)).fetchall()
    conn.close()
    return render_template("candidate_applications.html", applications=applications)


@app.route("/recruiter/jobs/<int:job_id>/applicants")
def view_applicants(job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row  # <- Make sure we get dict-like rows

    # Verify the job belongs to this recruiter
    recruiter = conn.execute(
        "SELECT RecruiterID FROM Recruiters WHERE UserID=?", 
        (session["user_id"],)
    ).fetchone()

    job = conn.execute(
        "SELECT * FROM Jobs WHERE JobID=? AND RecruiterID=?", 
        (job_id, recruiter["RecruiterID"])
    ).fetchone()

    if not job:
        flash("Job not found or not authorized.", "danger")
        conn.close()
        return redirect(url_for("recruiter_jobs"))

    applicants = conn.execute("""
        SELECT a.ApplicationID, u.Name, u.Email, c.Skills, a.Status, 
               s.SimilarityScore
        FROM Applications a
        JOIN Candidates c ON a.CandidateID = c.CandidateID
        JOIN Users u ON c.UserID = u.UserID
        LEFT JOIN Screening_Scores s ON a.ApplicationID = s.ApplicationID
        WHERE a.JobID = ?
    """, (job_id,)).fetchall()

    conn.close()
    return render_template("recruiter_applicants.html", job=job, applicants=applicants)

# --- Update Application Status ---
@app.route("/recruiter/applications/<int:application_id>/update/<int:job_id>", methods=["POST"])
def update_application_status(application_id, job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    status = request.form.get("status")
    if status not in ['pending','shortlisted','rejected','hired']:
        flash("Invalid status.", "danger")
        return redirect(url_for("view_applicants", job_id=job_id))

    conn = get_db_connection()
    # Verify this application belongs to this recruiter's job
    recruiter = conn.execute("SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)).fetchone()
    app_data = conn.execute("""
        SELECT a.ApplicationID 
        FROM Applications a
        JOIN Jobs j ON a.JobID=j.JobID
        WHERE a.ApplicationID=? AND j.RecruiterID=?
    """, (application_id, recruiter["RecruiterID"])).fetchone()

    if not app_data:
        flash("Not authorized.", "danger")
        conn.close()
        return redirect(url_for("recruiter_jobs"))

    conn.execute("UPDATE Applications SET Status=? WHERE ApplicationID=?", (status, application_id))
    conn.commit()
    conn.close()
    flash("Application status updated!", "success")
    return redirect(url_for("view_applicants", job_id=job_id))

# --- Admin: View All Users ---
@app.route("/admin/users", methods=["GET"])
def admin_users():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    users = conn.execute("SELECT * FROM Users").fetchall()
    conn.close()
    return render_template("admin_users.html", users=users)


# --- Admin: Update User Status ---
@app.route("/admin/users/<int:user_id>/update", methods=["POST"])
def update_user_status(user_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))

    status = request.form.get("status")
    if status not in ["active", "suspended"]:
        flash("Invalid status.", "danger")
        return redirect(url_for("admin_users"))

    conn = get_db_connection()
    conn.execute("UPDATE Users SET Status=? WHERE UserID=?", (status, user_id))
    conn.commit()
    conn.close()
    flash("User status updated.", "success")
    return redirect(url_for("admin_users"))


# --- Admin: View All Jobs ---
@app.route("/admin/jobs")
def admin_jobs():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    jobs = conn.execute("""
        SELECT j.*, u.Name as RecruiterName
        FROM Jobs j
        JOIN Recruiters r ON j.RecruiterID=r.RecruiterID
        JOIN Users u ON r.UserID=u.UserID
    """).fetchall()
    conn.close()
    return render_template("admin_jobs.html", jobs=jobs)

def extract_text_from_file(file_path):
    ext = file_path.rsplit('.', 1)[1].lower()
    text = ""
    if ext == 'pdf':
        with open(file_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                text += page.extract_text() or ""
    elif ext == 'docx':
        doc = docx.Document(file_path)
        for para in doc.paragraphs:
            text += para.text + "\n"
    elif ext == 'txt':
        with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()

    return text

def calculate_ats_score(job_requirements, resume_text):
    # Convert None to empty string
    job_requirements = (job_requirements or "").strip()
    resume_text = (resume_text or "").strip()
    
    if not job_requirements or not resume_text:
        return 0.0
    
    corpus = [job_requirements, resume_text]
    vectorizer = TfidfVectorizer(stop_words='english')
    tfidf_matrix = vectorizer.fit_transform(corpus)
    score = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
    return round(score * 100, 2)


# --- Calculate ATS Score for a job (Recruiter view)
@app.route("/recruiter/jobs/<int:job_id>/calculate_scores")
def calculate_scores(job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute("SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)).fetchone()
    job = conn.execute("SELECT * FROM Jobs WHERE JobID=? AND RecruiterID=?", (job_id, recruiter["RecruiterID"])).fetchone()

    if not job:
        flash("Job not found or not authorized.", "danger")
        conn.close()
        return redirect(url_for("recruiter_jobs"))

    applications = conn.execute("SELECT * FROM Applications WHERE JobID=?", (job_id,)).fetchall()

    for app_data in applications:
        score = calculate_ats_score(job["Requirements"], app_data["ResumeText"])
        if not app_data["ResumeText"]:
            score = 0.0
        keywords = ""  # Optional: extract matched keywords
        # Insert or update Screening_Scores
        existing = conn.execute("SELECT * FROM Screening_Scores WHERE ApplicationID=?", (app_data["ApplicationID"],)).fetchone()
        if existing:
            conn.execute("UPDATE Screening_Scores SET SimilarityScore=?, KeywordsMatched=?, EvaluationDate=CURRENT_TIMESTAMP WHERE ApplicationID=?",
                         (score, keywords, app_data["ApplicationID"]))
        else:
            conn.execute("INSERT INTO Screening_Scores (ApplicationID, SimilarityScore, KeywordsMatched) VALUES (?, ?, ?)",
                         (app_data["ApplicationID"], score, keywords))
    conn.commit()
    conn.close()
    flash("ATS scores calculated!", "success")
    return redirect(url_for("view_applicants", job_id=job_id))

# --- Schedule Interview ---
@app.route("/recruiter/applications/<int:application_id>/interview/<int:job_id>", methods=["GET","POST"])
def schedule_interview(application_id, job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()

    # Fetch applicant info
    applicant = conn.execute("""
        SELECT a.ApplicationID, u.Name
        FROM Applications a
        JOIN Candidates c ON a.CandidateID=c.CandidateID
        JOIN Users u ON c.UserID=u.UserID
        WHERE a.ApplicationID=?
    """, (application_id,)).fetchone()

    if not applicant:
        flash("Applicant not found.", "danger")
        conn.close()
        return redirect(url_for("recruiter_dashboard"))

    # Fetch job info
    job = conn.execute("SELECT * FROM Jobs WHERE JobID=?", (job_id,)).fetchone()

    if request.method == "POST":
        interview_date = request.form.get("interview_date")
        if not interview_date:
            flash("Please provide a valid interview date.", "warning")
            return render_template("schedule_interview.html", applicant=applicant, job=job)

        mode = request.form.get("mode")
        feedback = request.form.get("feedback", "")
        result = request.form.get("result")  # get result from form
        if result == "":
            result = None  # allow NULL in the table

        # Insert interview record
        conn.execute("""
            INSERT INTO Interviews (ApplicationID, InterviewDate, Mode, Feedback, Result)
            VALUES (?, ?, ?, ?, ?)
        """, (application_id, interview_date, mode, feedback, result))
        conn.commit()
        conn.close()

        flash("Interview scheduled!", "success")
        return redirect(url_for("view_applicants", job_id=job_id))

    conn.close()
    return render_template("schedule_interview.html", applicant=applicant, job=job)


# --- Manual Payment Entry ---
@app.route("/admin/payments", methods=["GET","POST"])
def add_payment():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))

    if request.method == "POST":
        user_id = request.form.get("user_id")
        amount = request.form.get("amount")
        payment_type = request.form.get("payment_type")

        conn = get_db_connection()
        conn.execute("""
            INSERT INTO Payments (UserID, Amount, PaymentType) VALUES (?, ?, ?)
        """, (user_id, amount, payment_type))
        conn.commit()
        conn.close()
        flash("Payment recorded successfully!", "success")
        return redirect(url_for("add_payment"))

    return render_template("payments.html")

def add_log(user_id, action):
    conn = get_db_connection()
    conn.execute("INSERT INTO Logs (UserID, Action) VALUES (?, ?)", (user_id, action))
    conn.commit()
    conn.close()



@app.route("/admin/reports")
def admin_reports():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Please login as admin.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()

    # Jobs summary view
    jobs = conn.execute("SELECT * FROM job_applicants_summary").fetchall()

    # Applicants overview
    applicants = conn.execute("""
        SELECT u.Name, u.Email
        FROM Applications a
        JOIN Candidates c ON a.CandidateID = c.CandidateID
        JOIN Users u ON c.UserID = u.UserID
    """).fetchall()

    conn.close()
    return render_template("admin_reports.html", jobs=jobs, applicants=applicants)

@app.route("/recruiter/jobs/<int:job_id>/edit", methods=["GET","POST"])
def edit_job(job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute("SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)).fetchone()
    job = conn.execute("SELECT * FROM Jobs WHERE JobID=? AND RecruiterID=?", (job_id, recruiter["RecruiterID"])).fetchone()

    if not job:
        flash("Job not found or not authorized.", "danger")
        conn.close()
        return redirect(url_for("recruiter_jobs"))

    if request.method == "POST":
        title = request.form["title"]
        desc = request.form["description"]
        reqs = request.form["requirements"]
        location = request.form["location"]
        salary = request.form["salary"]

        conn.execute("""UPDATE Jobs SET Title=?, Description=?, Requirements=?, Location=?, SalaryRange=? WHERE JobID=?""",
                     (title, desc, reqs, location, salary, job_id))
        conn.commit()
        conn.close()
        flash("Job updated successfully!", "success")
        return redirect(url_for("recruiter_jobs"))

    conn.close()
    return render_template("edit_job.html", job=job)

@app.route("/recruiter/jobs/<int:job_id>/delete", methods=["POST","GET"])
def delete_job(job_id):
    if "user_id" not in session or session.get("role") != "recruiter":
        flash("Please login as recruiter.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    recruiter = conn.execute("SELECT RecruiterID FROM Recruiters WHERE UserID=?", (session["user_id"],)).fetchone()
    job = conn.execute("SELECT * FROM Jobs WHERE JobID=? AND RecruiterID=?", (job_id, recruiter["RecruiterID"])).fetchone()

    if not job:
        flash("Job not found or not authorized.", "danger")
        conn.close()
        return redirect(url_for("recruiter_jobs"))

    conn.execute("DELETE FROM Jobs WHERE JobID=?", (job_id,))
    conn.commit()
    conn.close()
    flash("Job deleted successfully!", "success")
    return redirect(url_for("recruiter_jobs"))

# --- Candidate View Scheduled Interviews ---
@app.route("/candidate/interviews")
def candidate_interviews():
    if "user_id" not in session or session.get("role") != "candidate":
        flash("Please login as candidate.", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    interviews = conn.execute("""
        SELECT i.InterviewID, i.InterviewDate, i.Mode, i.Feedback, i.Result,
               j.Title AS JobTitle, r.Name AS RecruiterName
        FROM Interviews i
        JOIN Applications a ON i.ApplicationID = a.ApplicationID
        JOIN Jobs j ON a.JobID = j.JobID
        JOIN Recruiters rc ON j.RecruiterID = rc.RecruiterID
        JOIN Users r ON rc.UserID = r.UserID
        JOIN Candidates c ON a.CandidateID = c.CandidateID
        WHERE c.UserID = ?
        ORDER BY i.InterviewDate DESC
    """, (session["user_id"],)).fetchall()
    conn.close()

    return render_template("candidate_interview.html", interviews=interviews)


if __name__ == "__main__":
    init_db()
    create_default_admin()
    app.run(debug=True)
