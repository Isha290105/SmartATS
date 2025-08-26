import sqlite3
from sqlite3 import Error
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = Path(__file__).resolve().parent / "database.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()

    cur = conn.cursor()
    cur.execute("PRAGMA table_info(Candidates)")
    cols = [row[1] for row in cur.fetchall()]  
    if "ResumePath" not in cols:
        cur.execute("ALTER TABLE Candidates ADD COLUMN ResumePath TEXT")
        conn.commit()

    conn.close()
    print("DB initialized (schema + ResumePath checked).")

def create_default_admin():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM Users WHERE Email=?", ("admin@ats.com",))
    if not cur.fetchone():
        hashed = generate_password_hash("admin123")
        cur.execute(
            "INSERT INTO Users (Name, Email, Password, Role, Status) VALUES (?, ?, ?, ?, ?)",
            ("System Admin", "admin@ats.com", hashed, "admin", "active")
        )
        conn.commit()
    conn.close()

def create_user(name, email, password, role):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM Users WHERE Email = ?", (email,))
    if cur.fetchone():
        conn.close()
        return None
    hashed = generate_password_hash(password)
    cur.execute("INSERT INTO Users (Name, Email, Password, Role) VALUES (?, ?, ?, ?)",
                (name, email, hashed, role))
    user_id = cur.lastrowid
    if role == "candidate":
        cur.execute("INSERT INTO Candidates (UserID) VALUES (?)", (user_id,))
    elif role == "recruiter":
        cur.execute("INSERT INTO Recruiters (UserID) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()
    return user_id

def check_login(email, password):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM Users WHERE Email = ?", (email,))
    user = cur.fetchone()
    conn.close()
    if user and check_password_hash(user["Password"], password):
        return dict(user)
    return None 

def get_user_by_id(user_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM Users WHERE UserID = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_candidate_by_userid(user_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM Candidates WHERE UserID = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def update_candidate_profile(user_id, dob=None, phone=None, address=None,
                             experience_years=None, education=None, skills=None):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE Candidates
        SET DOB = ?, Phone = ?, Address = ?, ExperienceYears = ?, Education = ?, Skills = ?
        WHERE UserID = ?
    """, (dob, phone, address, experience_years, education, skills, user_id))
    if cur.rowcount == 0:
        cur.execute("""
            INSERT INTO Candidates (UserID, DOB, Phone, Address, ExperienceYears, Education, Skills)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, dob, phone, address, experience_years, education, skills))
    conn.commit()
    conn.close()
    return True



def save_resume_path_for_user(user_id, filename):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE Candidates SET ResumePath = ? WHERE UserID = ?", (filename, user_id))
    conn.commit()
    conn.close()
    return True
