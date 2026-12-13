CREATE DATABASE IF NOT EXISTS campusfind_db;
USE campusfind_db;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    usn VARCHAR(30) NOT NULL UNIQUE,
    email VARCHAR(150) NOT NULL UNIQUE,
    department VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT,
    category VARCHAR(80) NOT NULL,
    item_type ENUM('lost', 'found') NOT NULL,
    status ENUM('open', 'claim_requested', 'verified', 'returned', 'recovered', 'closed') NOT NULL DEFAULT 'open',
    location_name VARCHAR(150) NOT NULL,
    latitude DECIMAL(10, 8) NULL,
    longitude DECIMAL(11, 8) NULL,
    image_path VARCHAR(255) NULL,
    reported_date DATE NOT NULL,
    reported_time TIME NULL,
    contact_details VARCHAR(150) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_items_type_status_created (item_type, status, created_at),
    INDEX idx_items_user_created (user_id, created_at),
    INDEX idx_items_category (category),
    INDEX idx_items_reported_date (reported_date),
    CONSTRAINT fk_items_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_notifications_user_read_created (user_id, is_read, created_at),
    CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS contact_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    sender_id INT NOT NULL,
    receiver_id INT NOT NULL,
    message TEXT NOT NULL,
    status ENUM('pending', 'responded') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_cr_item (item_id),
    INDEX idx_cr_receiver_status (receiver_id, status),
    CONSTRAINT fk_cr_item FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    CONSTRAINT fk_cr_sender FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_cr_receiver FOREIGN KEY (receiver_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS claims (
    id INT AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    claimant_id INT NOT NULL,
    identifying_details TEXT NOT NULL,
    status ENUM('pending', 'verified', 'rejected', 'returned') NOT NULL DEFAULT 'pending',
    verification_notes TEXT NULL,
    verified_by INT NULL,
    recovery_date DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_claims_item_created (item_id, created_at),
    INDEX idx_claims_claimant (claimant_id),
    INDEX idx_claims_status_created (status, created_at),
    CONSTRAINT fk_claims_item FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    CONSTRAINT fk_claims_claimant FOREIGN KEY (claimant_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_claims_verifier FOREIGN KEY (verified_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS item_matches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    lost_item_id INT NOT NULL,
    found_item_id INT NOT NULL,
    match_score TINYINT UNSIGNED NOT NULL,
    name_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    description_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    category_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    location_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    match_reasons TEXT NULL,
    status ENUM('pending', 'viewed', 'claimed', 'dismissed') NOT NULL DEFAULT 'pending',
    notified_lost_owner BOOLEAN NOT NULL DEFAULT FALSE,
    notified_found_owner BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_lost_found_pair (lost_item_id, found_item_id),
    INDEX idx_item_matches_lost (lost_item_id, match_score),
    INDEX idx_item_matches_found (found_item_id, match_score),
    INDEX idx_item_matches_score (match_score),
    CONSTRAINT fk_matches_lost_item FOREIGN KEY (lost_item_id) REFERENCES items(id) ON DELETE CASCADE,
    CONSTRAINT fk_matches_found_item FOREIGN KEY (found_item_id) REFERENCES items(id) ON DELETE CASCADE
);
