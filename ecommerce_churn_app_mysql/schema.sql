-- 1. Create the database
CREATE DATABASE IF NOT EXISTS churn_db;

-- 2. Use the database
USE churn_db;

-- 3. Create the users table
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    age INT NOT NULL,
    visits INT DEFAULT 0,
    spend FLOAT DEFAULT 0.0,
    churn_prediction TINYINT DEFAULT 0,
    offer VARCHAR(255),
    email VARCHAR(100),
    password VARCHAR(100),
    customer_id VARCHAR(20) UNIQUE,
    offer_id INT
);

-- 4. Create the offers table
CREATE TABLE IF NOT EXISTS offers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    description TEXT,
    discount_percent INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Insert test data into users table
INSERT INTO users (name, age, visits, spend, churn_prediction, offer, email, password, customer_id) VALUES
('Alice', 30, 3, 250.0, 1, NULL, 'alice@example.com', 'alice@123', 'EC1001'),
('Bob', 45, 1, 180.0, 1, NULL, 'bob@example.com', 'bob@123', 'EC1002'),
('Charlie', 29, 5, 320.0, 0, NULL, 'charlie@example.com', 'charlie@123', 'EC1003');

-- 6. Insert test data into offers table
INSERT INTO offers (title, description, discount_percent) VALUES
('10% Discount', 'Get 10% off on your next purchase', 10),
('20% Discount', 'Get 20% off on your next purchase', 20),
('30% Discount', 'Get 30% off on your next purchase', 30);