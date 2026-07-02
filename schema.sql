-- ============================================================
-- MTwinz Crop Advisor — MySQL Schema
-- ============================================================

CREATE DATABASE IF NOT EXISTS crop_advisor;
USE crop_advisor;

-- Core crop conditions table
CREATE TABLE IF NOT EXISTS crops (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    crop          VARCHAR(100) NOT NULL,
    soil_ph_min   FLOAT NOT NULL,
    soil_ph_max   FLOAT NOT NULL,
    soil_type     VARCHAR(100),
    humidity_min  FLOAT,
    humidity_max  FLOAT,
    temp_min_c    FLOAT,
    temp_max_c    FLOAT,
    rainfall_mm   FLOAT,
    season        VARCHAR(50),
    notes         TEXT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_crop (crop),
    INDEX idx_ph   (soil_ph_min, soil_ph_max)
);

-- External documents table (PDFs, articles, guides)
CREATE TABLE IF NOT EXISTS documents (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    title       VARCHAR(255) NOT NULL,
    source      VARCHAR(255),
    content     LONGTEXT NOT NULL,
    doc_type    ENUM('pdf','article','guide','research') DEFAULT 'article',
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Chat history table
CREATE TABLE IF NOT EXISTS chat_history (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  VARCHAR(64) NOT NULL,
    role        ENUM('user','assistant') NOT NULL,
    message     TEXT NOT NULL,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_session (session_id)
);

-- ============================================================
-- Seed data — expand from your CSV
-- ============================================================
INSERT INTO crops (crop, soil_ph_min, soil_ph_max, soil_type, humidity_min, humidity_max, temp_min_c, temp_max_c, rainfall_mm, season, notes) VALUES
('Rice',        5.5, 6.5, 'Clayey',        70, 90, 20, 35, 1200, 'Kharif',  'Needs flooded or waterlogged conditions'),
('Wheat',       6.0, 7.5, 'Loamy',         40, 60, 10, 25,  500, 'Rabi',    'Cool season crop, frost tolerant'),
('Maize',       5.8, 7.0, 'Sandy Loam',    50, 75, 18, 32,  700, 'Kharif',  'Needs well-drained soil'),
('Sugarcane',   6.0, 7.5, 'Loamy',         65, 85, 20, 38, 1500, 'Annual',  'Heavy feeder, needs irrigation'),
('Cotton',      5.8, 7.0, 'Black Cotton',  50, 70, 22, 40,  600, 'Kharif',  'Drought tolerant once established'),
('Groundnut',   5.5, 7.0, 'Sandy Loam',    45, 65, 20, 35,  500, 'Kharif',  'Fixes nitrogen, good rotation crop'),
('Soybean',     6.0, 7.0, 'Well-drained',  60, 80, 18, 30,  600, 'Kharif',  'High protein, nitrogen fixer'),
('Tomato',      5.5, 7.0, 'Loamy',         60, 80, 15, 30,  400, 'Annual',  'Warm season, needs support'),
('Potato',      5.0, 6.5, 'Sandy Loam',    60, 80, 10, 22,  500, 'Rabi',    'Cool weather crop, avoid waterlogging'),
('Chickpea',    5.5, 7.0, 'Loamy',         30, 60, 10, 30,  400, 'Rabi',    'Drought tolerant legume'),
('Mango',       5.5, 7.5, 'Laterite',      40, 60, 24, 42,  900, 'Annual',  'Deep rooted, drought tolerant when mature'),
('Banana',      6.0, 7.5, 'Rich Loam',     75, 95, 20, 35, 1200, 'Annual',  'High potassium demand'),
('Onion',       6.0, 7.0, 'Sandy Loam',    50, 70, 13, 25,  350, 'Rabi',    'Needs well-drained light soil'),
('Garlic',      6.0, 7.0, 'Loamy',         40, 60, 12, 25,  300, 'Rabi',    'Similar to onion conditions'),
('Turmeric',    5.5, 7.0, 'Clayey Loam',   70, 90, 20, 35,  1500,'Kharif',  'Needs shade and moisture'),
('Pepper',      5.5, 6.5, 'Well-drained',  60, 80, 20, 35,  2000,'Annual',  'Vine crop, needs support and shade'),
('Mustard',     5.8, 7.0, 'Loamy',         40, 60, 10, 25,  400, 'Rabi',    'Cold tolerant oilseed'),
('Sunflower',   6.0, 7.5, 'Sandy Loam',    45, 65, 18, 35,  500, 'Kharif',  'Drought tolerant, deep taproot');