-- ============================================================================
-- AI-Based Skill Gap Analyzer and Job Eligibility Recommendation System
-- Normalized MySQL 8.0 Database Schema
-- ============================================================================

CREATE DATABASE IF NOT EXISTS skill_gap_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE skill_gap_db;

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(180) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('user', 'admin') NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_email (email),
    INDEX idx_users_role (role)
) ENGINE=InnoDB;

-- 2. User Profiles
CREATE TABLE IF NOT EXISTS user_profiles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    phone VARCHAR(30),
    date_of_birth DATE,
    category ENUM('General', 'OBC', 'BC', 'MBC', 'SC', 'ST', 'EWS', 'PwD') DEFAULT 'General',
    gender VARCHAR(20),
    location VARCHAR(150),
    highest_qualification VARCHAR(150),
    specialization VARCHAR(150),
    college_university VARCHAR(200),
    graduation_year INT,
    total_experience_years DECIMAL(4,1) NOT NULL DEFAULT 0.0,
    preferred_job_sector ENUM('Both', 'Private', 'Government') DEFAULT 'Both',
    career_interests TEXT,
    has_community_certificate BOOLEAN NOT NULL DEFAULT FALSE,
    has_ncl_certificate BOOLEAN NOT NULL DEFAULT FALSE,
    has_educational_certificates BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    address VARCHAR(300),
    linkedin_url VARCHAR(255),
    github_url VARCHAR(255),
    languages_known VARCHAR(255),
    summary TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_profile_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 3. Resumes
CREATE TABLE IF NOT EXISTS resumes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL UNIQUE,
    file_type VARCHAR(10) NOT NULL,
    file_size_bytes INT NOT NULL,
    extracted_text LONGTEXT,
    extracted_json LONGTEXT,
    verified_json LONGTEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_resume_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_resumes_user (user_id)
) ENGINE=InnoDB;

-- 4. Qualifications Master
CREATE TABLE IF NOT EXISTS qualifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    level_rank INT NOT NULL DEFAULT 1,
    category VARCHAR(80) NOT NULL DEFAULT 'Degree',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 5. Education
CREATE TABLE IF NOT EXISTS education (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    degree VARCHAR(150) NOT NULL,
    specialization VARCHAR(150),
    institution VARCHAR(200),
    start_year INT,
    graduation_year INT,
    percentage_or_cgpa VARCHAR(30),
    status VARCHAR(30) DEFAULT 'Completed',
    is_verified BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_edu_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_edu_user (user_id)
) ENGINE=InnoDB;

-- 6. Skills Master
CREATE TABLE IF NOT EXISTS skills (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    category ENUM('Programming Language', 'Framework', 'Database', 'Technical Skill', 'Tool', 'Soft Skill', 'Domain-Specific Skill') NOT NULL DEFAULT 'Technical Skill',
    description VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_skills_category (category)
) ENGINE=InnoDB;

-- 7. Skill Synonyms
CREATE TABLE IF NOT EXISTS skill_synonyms (
    id INT AUTO_INCREMENT PRIMARY KEY,
    skill_id INT NOT NULL,
    synonym VARCHAR(120) NOT NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_syn_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE,
    INDEX idx_synonym_text (synonym)
) ENGINE=InnoDB;

-- 8. User Skills
CREATE TABLE IF NOT EXISTS user_skills (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    skill_id INT NOT NULL,
    proficiency ENUM('Beginner', 'Intermediate', 'Advanced') NOT NULL DEFAULT 'Intermediate',
    source VARCHAR(80) NOT NULL DEFAULT 'Directly mentioned in resume',
    is_verified BOOLEAN NOT NULL DEFAULT TRUE,
    verification_status ENUM('Verified', 'Pending Verification', 'Rejected') NOT NULL DEFAULT 'Verified',
    evidence_text VARCHAR(300),
    confidence_level ENUM('High', 'Medium', 'Low') DEFAULT 'High',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_uskill_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_uskill_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE,
    UNIQUE KEY uq_user_skill (user_id, skill_id)
) ENGINE=InnoDB;

-- 9. Companies
CREATE TABLE IF NOT EXISTS companies (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(180) NOT NULL UNIQUE,
    industry VARCHAR(120),
    location VARCHAR(150),
    website VARCHAR(255),
    description TEXT,
    is_demo_data BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 10. Private Jobs
CREATE TABLE IF NOT EXISTS private_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    job_code VARCHAR(40) NOT NULL UNIQUE,
    company_id INT NOT NULL,
    title VARCHAR(180) NOT NULL,
    category VARCHAR(100) DEFAULT 'Software Development',
    description TEXT NOT NULL,
    required_qualification VARCHAR(180) NOT NULL,
    required_languages VARCHAR(255),
    required_experience_years DECIMAL(4,1) NOT NULL DEFAULT 0.0,
    salary_min INT,
    salary_max INT,
    salary_display VARCHAR(100),
    location VARCHAR(150) NOT NULL,
    job_type ENUM('Full-Time', 'Part-Time', 'Internship', 'Contract', 'Remote', 'Hybrid') NOT NULL DEFAULT 'Full-Time',
    application_url VARCHAR(500) NOT NULL,
    source_url VARCHAR(500) NOT NULL,
    posted_date DATE NOT NULL,
    last_date DATE,
    last_verified_date DATE NOT NULL,
    vacancy_status ENUM('Open', 'Closed', 'Inactive') NOT NULL DEFAULT 'Open',
    is_demo_data BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_pjob_company FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    INDEX idx_pjob_status (vacancy_status),
    INDEX idx_pjob_location (location),
    INDEX idx_pjob_posted (posted_date)
) ENGINE=InnoDB;

-- 11a. Government Sources
CREATE TABLE IF NOT EXISTS government_sources (
    id INT AUTO_INCREMENT PRIMARY KEY,
    organization_name VARCHAR(200) NOT NULL UNIQUE,
    short_code VARCHAR(40) NOT NULL,
    authority_type VARCHAR(80) NOT NULL DEFAULT 'Central Government',
    official_portal_url VARCHAR(500) NOT NULL,
    feed_url VARCHAR(500),
    adapter_type VARCHAR(40) NOT NULL DEFAULT 'html_portal',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    fetch_interval_hours INT NOT NULL DEFAULT 6,
    last_synced_at DATETIME,
    last_sync_status VARCHAR(40) DEFAULT 'Pending',
    last_error_message TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_gsource_code (short_code)
) ENGINE=InnoDB;

-- 11. Government Jobs
CREATE TABLE IF NOT EXISTS government_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    source_id INT NULL,
    recruitment_name VARCHAR(220) NOT NULL,
    department VARCHAR(200) NOT NULL,
    recruitment_board VARCHAR(120) DEFAULT 'Central Recruitment Board',
    exam_category VARCHAR(80) DEFAULT 'Central Government',
    job_type VARCHAR(40) DEFAULT 'Technical',
    post_name VARCHAR(180) NOT NULL,
    notification_number VARCHAR(100) NOT NULL,
    total_vacancies INT NULL,
    vacancies_display VARCHAR(100) DEFAULT 'Not Specified in Official Notification',
    educational_qualification VARCHAR(220) NOT NULL,
    min_age INT NOT NULL DEFAULT 18,
    max_age INT NOT NULL DEFAULT 30,
    age_cutoff_date DATE NOT NULL,
    category_relaxations_json TEXT,
    required_certificates VARCHAR(255),
    experience_required_years DECIMAL(4,1) NOT NULL DEFAULT 0.0,
    nationality_condition VARCHAR(150) DEFAULT 'Indian Citizen',
    physical_standards VARCHAR(255),
    other_conditions TEXT,
    selection_process VARCHAR(300),
    application_fee VARCHAR(200),
    location VARCHAR(150) DEFAULT 'All India',
    state_name VARCHAR(100) DEFAULT 'All India',
    salary_pay_level VARCHAR(120),
    salary_min_approx INT NULL,
    original_notification_date DATE NULL,
    application_start_date DATE NOT NULL,
    application_last_date DATE NOT NULL,
    exam_date DATE NULL,
    exam_date_display VARCHAR(120) DEFAULT 'Not Specified in Official Notification',
    admit_card_date DATE NULL,
    answer_key_date DATE NULL,
    result_date DATE NULL,
    official_notification_url VARCHAR(500) NOT NULL,
    application_url VARCHAR(500) NOT NULL,
    source VARCHAR(200) NOT NULL,
    last_verified_date DATE NOT NULL,
    last_verified_at DATETIME NULL,
    last_source_update DATETIME NULL,
    recruitment_status VARCHAR(40) NOT NULL DEFAULT 'Application Open',
    verification_status VARCHAR(40) NOT NULL DEFAULT 'Confirmed',
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    archived_at DATETIME NULL,
    revision_number INT NOT NULL DEFAULT 1,
    revision_note VARCHAR(300),
    is_demo_data BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_gjob_source FOREIGN KEY (source_id) REFERENCES government_sources(id) ON DELETE SET NULL,
    INDEX idx_gjob_status (recruitment_status),
    INDEX idx_gjob_archived (is_archived),
    INDEX idx_gjob_last_date (application_last_date),
    INDEX idx_gjob_exam_date (exam_date)
) ENGINE=InnoDB;

-- 11b. Government Sync Logs & Revisions
CREATE TABLE IF NOT EXISTS government_sync_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    source_id INT NULL,
    trigger_type VARCHAR(40) NOT NULL DEFAULT 'scheduler',
    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME,
    status VARCHAR(30) NOT NULL DEFAULT 'Success',
    records_discovered INT NOT NULL DEFAULT 0,
    records_updated INT NOT NULL DEFAULT 0,
    records_archived INT NOT NULL DEFAULT 0,
    duplicates_skipped INT NOT NULL DEFAULT 0,
    conflicts_detected INT NOT NULL DEFAULT 0,
    details TEXT,
    CONSTRAINT fk_gslog_source FOREIGN KEY (source_id) REFERENCES government_sources(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS government_job_revisions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    government_job_id INT NOT NULL,
    changed_field VARCHAR(80) NOT NULL,
    old_value VARCHAR(300),
    new_value VARCHAR(300),
    change_reason VARCHAR(300),
    changed_by VARCHAR(100) DEFAULT 'System Scheduler',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_grev_job FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 12. Job Required Skills
CREATE TABLE IF NOT EXISTS job_required_skills (
    id INT AUTO_INCREMENT PRIMARY KEY,
    job_sector ENUM('private', 'government') NOT NULL DEFAULT 'private',
    private_job_id INT NULL,
    government_job_id INT NULL,
    skill_id INT NOT NULL,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    weight INT NOT NULL DEFAULT 1,
    CONSTRAINT fk_jrs_pjob FOREIGN KEY (private_job_id) REFERENCES private_jobs(id) ON DELETE CASCADE,
    CONSTRAINT fk_jrs_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE,
    CONSTRAINT fk_jrs_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE,
    INDEX idx_jrs_pjob (private_job_id),
    INDEX idx_jrs_gjob (government_job_id)
) ENGINE=InnoDB;

-- 13. Government Eligibility Rules
CREATE TABLE IF NOT EXISTS government_eligibility_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    government_job_id INT NOT NULL,
    rule_type ENUM('qualification', 'age', 'category_relaxation', 'certificate', 'experience', 'other') NOT NULL,
    rule_key VARCHAR(100) NOT NULL,
    rule_value VARCHAR(255) NOT NULL,
    description TEXT,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ger_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE,
    INDEX idx_ger_gjob (government_job_id)
) ENGINE=InnoDB;

-- 14. Certifications
CREATE TABLE IF NOT EXISTS certifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(200) NOT NULL,
    issuer VARCHAR(180),
    training_type VARCHAR(80),
    duration_or_date VARCHAR(100),
    issue_year INT,
    credential_url VARCHAR(500),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_cert_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 15. Projects
CREATE TABLE IF NOT EXISTS projects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(200) NOT NULL,
    project_type VARCHAR(40) DEFAULT 'Academic',
    technologies VARCHAR(255),
    description TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_proj_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 16. Work Experience
CREATE TABLE IF NOT EXISTS work_experience (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    role_title VARCHAR(180) NOT NULL,
    organization VARCHAR(180),
    duration_text VARCHAR(100),
    years DECIMAL(4,1) NOT NULL DEFAULT 0.0,
    description TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_exp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 17. Job Matches
CREATE TABLE IF NOT EXISTS job_matches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    private_job_id INT NOT NULL,
    match_score DECIMAL(5,2) NOT NULL,
    match_category VARCHAR(40) NOT NULL,
    mandatory_qualified BOOLEAN NOT NULL DEFAULT TRUE,
    matched_skills_json TEXT,
    missing_skills_json TEXT,
    breakdown_json TEXT,
    reason TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_jm_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_jm_pjob FOREIGN KEY (private_job_id) REFERENCES private_jobs(id) ON DELETE CASCADE,
    INDEX idx_jm_user (user_id),
    INDEX idx_jm_score (match_score)
) ENGINE=InnoDB;

-- 18. Eligibility Results
CREATE TABLE IF NOT EXISTS eligibility_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    government_job_id INT NOT NULL,
    status VARCHAR(40) NOT NULL,
    checks_json LONGTEXT NOT NULL,
    summary_explanation TEXT,
    checked_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_er_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_er_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE,
    INDEX idx_er_user (user_id)
) ENGINE=InnoDB;

-- 19. Skill Gap Reports
CREATE TABLE IF NOT EXISTS skill_gap_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    job_sector ENUM('private', 'government') NOT NULL DEFAULT 'private',
    private_job_id INT NULL,
    government_job_id INT NULL,
    job_title_snapshot VARCHAR(200) NOT NULL,
    skill_match_percentage DECIMAL(5,2) NOT NULL,
    matched_skills_json TEXT,
    missing_skills_json TEXT,
    recommendations_json LONGTEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_sgr_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sgr_pjob FOREIGN KEY (private_job_id) REFERENCES private_jobs(id) ON DELETE SET NULL,
    CONSTRAINT fk_sgr_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE SET NULL,
    INDEX idx_sgr_user (user_id)
) ENGINE=InnoDB;

-- 20. Learning Resources
CREATE TABLE IF NOT EXISTS learning_resources (
    id INT AUTO_INCREMENT PRIMARY KEY,
    skill_id INT NOT NULL,
    title VARCHAR(200) NOT NULL,
    provider VARCHAR(120) NOT NULL,
    resource_type ENUM('Course', 'Documentation', 'Video', 'Project', 'Practice') NOT NULL DEFAULT 'Course',
    difficulty ENUM('Beginner', 'Intermediate', 'Advanced') NOT NULL DEFAULT 'Beginner',
    url VARCHAR(500) NOT NULL,
    estimated_hours INT DEFAULT 10,
    is_free BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_lr_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 21. Saved Jobs
CREATE TABLE IF NOT EXISTS saved_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    job_sector ENUM('private', 'government') NOT NULL,
    private_job_id INT NULL,
    government_job_id INT NULL,
    notes VARCHAR(255),
    saved_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_sj_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sj_pjob FOREIGN KEY (private_job_id) REFERENCES private_jobs(id) ON DELETE CASCADE,
    CONSTRAINT fk_sj_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 22. Notifications
CREATE TABLE IF NOT EXISTS notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    notification_type ENUM('Job Alert', 'Government Recruitment', 'Skill Update', 'System') NOT NULL DEFAULT 'System',
    link_url VARCHAR(500),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    is_global BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 23. Admin Logs
CREATE TABLE IF NOT EXISTS admin_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    admin_id INT NOT NULL,
    action VARCHAR(120) NOT NULL,
    target_table VARCHAR(80),
    target_id INT,
    details TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_alog_admin FOREIGN KEY (admin_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 24. User Government Job Applications
CREATE TABLE IF NOT EXISTS user_job_applications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    government_job_id INT NOT NULL,
    application_status VARCHAR(40) NOT NULL DEFAULT 'Applied',
    application_reference VARCHAR(100),
    notes VARCHAR(255),
    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_gov_app UNIQUE (user_id, government_job_id),
    CONSTRAINT fk_uga_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_uga_gjob FOREIGN KEY (government_job_id) REFERENCES government_jobs(id) ON DELETE CASCADE,
    INDEX idx_uga_user (user_id)
) ENGINE=InnoDB;

-- 25. User Reminder Settings
CREATE TABLE IF NOT EXISTS user_reminder_settings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    remind_opening BOOLEAN NOT NULL DEFAULT TRUE,
    remind_closing_days INT NOT NULL DEFAULT 5,
    remind_exam_days INT NOT NULL DEFAULT 7,
    remind_admit_card BOOLEAN NOT NULL DEFAULT TRUE,
    remind_result BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_urs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;
