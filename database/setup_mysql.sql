-- Create MySQL database for IntelliHire AI
-- Run: mysql -u root -p < database/setup_mysql.sql

CREATE DATABASE IF NOT EXISTS intellihire_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

-- Optional: dedicated application user
-- CREATE USER IF NOT EXISTS 'intellihire'@'localhost' IDENTIFIED BY 'your_password';
-- GRANT ALL PRIVILEGES ON intellihire_db.* TO 'intellihire'@'localhost';
-- FLUSH PRIVILEGES;
