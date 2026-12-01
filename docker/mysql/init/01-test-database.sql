-- Separate database for integration tests (tests may drop/recreate tables here, never in risk_radar).
CREATE DATABASE IF NOT EXISTS risk_radar_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON risk_radar_test.* TO 'risk_radar'@'%';
FLUSH PRIVILEGES;
