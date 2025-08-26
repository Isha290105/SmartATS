-- Users Table
CREATE TABLE IF NOT EXISTS Users(
    UserID INTEGER PRIMARY KEY AUTOINCREMENT,
    Name TEXT NOT NULL,
    Email TEXT UNIQUE NOT NULL,
    Password TEXT NOT NULL,
    Role TEXT CHECK(Role IN ('candidate','recruiter','admin')) NOT NULL,
    Status TEXT CHECK(Status IN ('active','suspended')) DEFAULT 'active',
    CreatedDate TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Candidates Table
CREATE TABLE IF NOT EXISTS Candidates(
    CandidateID INTEGER PRIMARY KEY AUTOINCREMENT,
    UserID INTEGER,
    DOB DATE,
    Phone TEXT,
    Address TEXT,
    ExperienceYears INTEGER,
    Education TEXT,
    Skills TEXT,
    FOREIGN KEY(UserID) REFERENCES Users(UserID)
);

-- Recruiters Table
CREATE TABLE IF NOT EXISTS Recruiters(
    RecruiterID INTEGER PRIMARY KEY AUTOINCREMENT,
    UserID INTEGER,
    CompanyName TEXT,
    Designation TEXT,
    Industry TEXT,
    Location TEXT,
    FOREIGN KEY(UserID) REFERENCES Users(UserID)
);

-- Jobs Table
CREATE TABLE IF NOT EXISTS Jobs(
    JobID INTEGER PRIMARY KEY AUTOINCREMENT,
    RecruiterID INTEGER,
    Title TEXT,
    Description TEXT,
    Requirements TEXT,
    Location TEXT,
    SalaryRange TEXT,
    PostedDate TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    Status TEXT CHECK(Status IN ('open','closed')) DEFAULT 'open',
    FOREIGN KEY(RecruiterID) REFERENCES Recruiters(RecruiterID)
);

-- Applications Table
CREATE TABLE IF NOT EXISTS Applications(
    ApplicationID INTEGER PRIMARY KEY AUTOINCREMENT,
    CandidateID INTEGER,
    JobID INTEGER,
    ResumeText TEXT,
    CoverLetter TEXT,
    AppliedDate TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    Status TEXT CHECK(Status IN ('pending','shortlisted','rejected','hired')) DEFAULT 'pending',
    FOREIGN KEY(CandidateID) REFERENCES Candidates(CandidateID),
    FOREIGN KEY(JobID) REFERENCES Jobs(JobID)
);

-- Screening Scores Table
CREATE TABLE IF NOT EXISTS Screening_Scores(
    ScoreID INTEGER PRIMARY KEY AUTOINCREMENT,
    ApplicationID INTEGER,
    SimilarityScore REAL,
    KeywordsMatched TEXT,
    EvaluationDate TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(ApplicationID) REFERENCES Applications(ApplicationID)
);

-- Interviews Table
CREATE TABLE IF NOT EXISTS Interviews(
    InterviewID INTEGER PRIMARY KEY AUTOINCREMENT,
    ApplicationID INTEGER,
    InterviewDate DATETIME,
    Mode TEXT CHECK(Mode IN ('online','onsite')),
    Feedback TEXT,
    Result TEXT CHECK(Result IN ('selected','rejected')) DEFAULT NULL,
    FOREIGN KEY(ApplicationID) REFERENCES Applications(ApplicationID)
);

-- Payments Table
CREATE TABLE IF NOT EXISTS Payments(
    PaymentID INTEGER PRIMARY KEY AUTOINCREMENT,
    UserID INTEGER,
    Amount REAL,
    PaymentDate TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PaymentType TEXT CHECK(PaymentType IN ('job_post','premium_resume')),
    FOREIGN KEY(UserID) REFERENCES Users(UserID)
);

-- Logs Table
CREATE TABLE IF NOT EXISTS Logs(
    LogID INTEGER PRIMARY KEY AUTOINCREMENT,
    UserID INTEGER,
    Action TEXT,
    Timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(UserID) REFERENCES Users(UserID)
);



-- Views
-- Job Applicants Summary
DROP VIEW IF EXISTS job_applicants_summary;

CREATE VIEW job_applicants_summary AS
SELECT j.JobID AS JobID, 
       j.Title, 
       COUNT(app.ApplicationID) AS total_applicants
FROM Jobs j
LEFT JOIN Applications app ON j.JobID = app.JobID
GROUP BY j.JobID, j.Title;


-- View: Interview Summary
CREATE VIEW IF NOT EXISTS interview_summary AS
SELECT i.InterviewID,
       i.InterviewDate,
       i.Mode,
       i.Result,
       u.Name AS CandidateName,
       j.Title AS JobTitle
FROM Interviews i
JOIN Applications app ON i.ApplicationID = app.ApplicationID
JOIN Candidates c ON app.CandidateID = c.CandidateID
JOIN Users u ON c.UserID = u.UserID
JOIN Jobs j ON app.JobID = j.JobID;

-- ==============================
-- Trigger
-- ==============================

-- Trigger: Log New Application
CREATE TRIGGER IF NOT EXISTS log_new_application
AFTER INSERT ON Applications
FOR EACH ROW
BEGIN
    INSERT INTO Logs (UserID, Action, Timestamp)
    VALUES (
        (SELECT UserID FROM Candidates WHERE CandidateID = NEW.CandidateID),
        'Applied for Job ' || NEW.JobID,
        CURRENT_TIMESTAMP
    );
END;



