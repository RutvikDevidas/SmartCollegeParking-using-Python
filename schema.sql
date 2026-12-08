CREATE DATABASE IF NOT EXISTS college
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE college;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  password VARCHAR(255) NOT NULL,
  role ENUM('student', 'admin') NOT NULL DEFAULT 'student'
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS parking_slots (
  id INT AUTO_INCREMENT PRIMARY KEY,
  slot_number VARCHAR(50) NOT NULL UNIQUE,
  vehicle_type ENUM('Two Wheeler', 'Four Wheeler', 'Any') NOT NULL DEFAULT 'Any',
  status ENUM('Available', 'Occupied') NOT NULL DEFAULT 'Available'
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  slot_id INT NOT NULL,
  booking_date DATE NOT NULL,
  vehicle_type ENUM('Two Wheeler', 'Four Wheeler') NOT NULL DEFAULT 'Two Wheeler',
  vehicle_registration VARCHAR(24) NOT NULL DEFAULT '',
  status ENUM('Booked', 'Cancelled') NOT NULL DEFAULT 'Booked',
  INDEX idx_bookings_user_id_id (user_id, id),
  INDEX idx_bookings_slot_id (slot_id),
  CONSTRAINT fk_bookings_user
    FOREIGN KEY (user_id) REFERENCES users(id),
  CONSTRAINT fk_bookings_slot
    FOREIGN KEY (slot_id) REFERENCES parking_slots(id)
) ENGINE=InnoDB;
