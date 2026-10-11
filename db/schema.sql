-- Схема базы данных сервиса «Запись на приём к специалисту»
-- Вариант 3 (Симонов К. В., группа БИСТ-24-ПО-1)
-- Личный маркер: konstantin_simonov

CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

CREATE SCHEMA IF NOT EXISTS konstantin_simonov;

SET search_path TO konstantin_simonov, public;

-- 1. Специалисты
CREATE TABLE IF NOT EXISTS specialists (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    specialization VARCHAR(150) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Услуги
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    duration_minutes INT NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    description TEXT
);

-- 3. Слоты расписания
CREATE TABLE IF NOT EXISTS slots (
    id SERIAL PRIMARY KEY,
    specialist_id INT NOT NULL REFERENCES specialists(id) ON DELETE CASCADE,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NOT NULL,
    is_available BOOLEAN DEFAULT TRUE
);

-- 4. Записи на приём (основная операционная сущность)
CREATE TABLE IF NOT EXISTS appointments (
    id SERIAL PRIMARY KEY,
    specialist_id INT NOT NULL REFERENCES specialists(id) ON DELETE RESTRICT,
    service_id INT NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
    slot_id INT NOT NULL REFERENCES slots(id) ON DELETE RESTRICT,
    client_name VARCHAR(150) NOT NULL,
    client_phone VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active', -- 'active', 'cancelled', 'completed'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    cancelled_at TIMESTAMP
);

-- 5. Учётные записи (для авторизации)
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'manager'
);

-- ОГРАНИЧЕНИЕ ДЗ 1: Индексы сверх первичных и внешних ключей строго отсутствуют!
CREATE INDEX IF NOT EXISTS idx_slots_specialist_id ON slots(specialist_id);
CREATE INDEX IF NOT EXISTS idx_appointments_specialist_id ON appointments(specialist_id);
CREATE INDEX IF NOT EXISTS idx_appointments_service_id ON appointments(service_id);
CREATE INDEX IF NOT EXISTS idx_appointments_slot_id ON appointments(slot_id);
