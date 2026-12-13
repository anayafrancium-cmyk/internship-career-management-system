-- ============================================================================
-- ICMS Oracle Database Objects (PL/SQL Package, Triggers, Procedure & Views)
-- Target: Oracle Database 26ai Free.
-- Execute only after reviewing and applying the approved Django migrations.
-- Note: Do NOT execute automatically without reviewing migration state.
-- ============================================================================

-- 1. Coordination Package & Offer Expiry Procedure
CREATE OR REPLACE PACKAGE icms_pkg AS
    -- Set TRUE by Django during application status writes so history is not double-logged.
    g_app_handles_history BOOLEAN := FALSE;

    PROCEDURE set_app_handles_history(p_flag IN NUMBER);
    PROCEDURE expire_pending_offers(p_expired_count OUT NUMBER);
END icms_pkg;
/

CREATE OR REPLACE PACKAGE BODY icms_pkg AS
    PROCEDURE set_app_handles_history(p_flag IN NUMBER) IS
    BEGIN
        g_app_handles_history := (p_flag = 1);
    END set_app_handles_history;

    PROCEDURE expire_pending_offers(p_expired_count OUT NUMBER) IS
    BEGIN
        UPDATE offer
           SET status = 'EXPIRED'
         WHERE status = 'PENDING'
           AND offer_expiry_date < TRUNC(SYSDATE);
        p_expired_count := SQL%ROWCOUNT;
    END expire_pending_offers;
END icms_pkg;
/

-- 2. APPLICATION Insert Eligibility & Initial Status Trigger
CREATE OR REPLACE TRIGGER trg_application_before_ins
BEFORE INSERT ON application
FOR EACH ROW
DECLARE
    v_ip_status    internship.status%TYPE;
    v_deadline     internship.deadline%TYPE;
    v_min_cgpa     internship.minimum_cgpa%TYPE;
    v_avail_pos    internship.available_positions%TYPE;
    v_filled_pos   NUMBER;
    v_student_cgpa student.cgpa%TYPE;
    v_submitted_id application_status.id%TYPE;
BEGIN
    SELECT status, deadline, minimum_cgpa, available_positions
      INTO v_ip_status, v_deadline, v_min_cgpa, v_avail_pos
      FROM internship
     WHERE id = :NEW.internship_id;

    IF v_ip_status <> 'OPEN' THEN
        RAISE_APPLICATION_ERROR(-20001, 'Internship is not OPEN for applications.');
    END IF;

    IF TRUNC(SYSDATE) > v_deadline THEN
        RAISE_APPLICATION_ERROR(-20002, 'Application deadline has passed.');
    END IF;

    SELECT cgpa INTO v_student_cgpa FROM student WHERE id = :NEW.student_id;
    IF v_student_cgpa < v_min_cgpa THEN
        RAISE_APPLICATION_ERROR(-20003, 'Student CGPA does not meet minimum requirement.');
    END IF;

    SELECT COUNT(*)
      INTO v_filled_pos
      FROM placement p
      JOIN offer o ON o.id = p.offer_id
      JOIN application a ON a.id = o.application_id
     WHERE a.internship_id = :NEW.internship_id
       AND p.status <> 'TERMINATED';

    IF v_filled_pos >= v_avail_pos THEN
        RAISE_APPLICATION_ERROR(-20004, 'Internship has no remaining positions.');
    END IF;

    IF :NEW.status_id IS NULL THEN
        SELECT id INTO v_submitted_id
          FROM application_status
         WHERE name = 'SUBMITTED';
        :NEW.status_id := v_submitted_id;
    END IF;

    IF :NEW.applied_at IS NULL THEN
        :NEW.applied_at := SYSTIMESTAMP;
    END IF;
    :NEW.last_updated := SYSTIMESTAMP;
END;
/

-- 3. APPLICATION Status Update Timestamp Trigger
CREATE OR REPLACE TRIGGER trg_application_before_upd
BEFORE UPDATE OF status_id ON application
FOR EACH ROW
BEGIN
    :NEW.last_updated := SYSTIMESTAMP;
END;
/


-- 4. APPLICATION -> APPLICATION_STATUS_HISTORY Audit Trigger
-- Avoid duplicate history when Django manages history itself.
CREATE OR REPLACE TRIGGER trg_application_status_history
AFTER INSERT OR UPDATE OF status_id ON application
FOR EACH ROW
DECLARE
    v_note application_status_history.note%TYPE;
BEGIN
    IF NOT icms_pkg.g_app_handles_history THEN

        IF INSERTING THEN
            v_note := 'Application submitted';

        ELSIF :NEW.status_id <> :OLD.status_id THEN
            v_note := 'Status updated in database';

        ELSE
            RETURN;
        END IF;

        INSERT INTO application_status_history
            (application_id, status_id, changed_at, note)
        VALUES
            (:NEW.id, :NEW.status_id, SYSTIMESTAMP, v_note);

    END IF;
END;
/



-- 5. OFFER Insert Validation Trigger
CREATE OR REPLACE TRIGGER trg_offer_before_ins
BEFORE INSERT ON offer
FOR EACH ROW
DECLARE
    v_status_name application_status.name%TYPE;
BEGIN
    SELECT s.name
      INTO v_status_name
      FROM application a
      JOIN application_status s ON s.id = a.status_id
     WHERE a.id = :NEW.application_id;

    IF v_status_name IN ('REJECTED', 'WITHDRAWN') THEN
        RAISE_APPLICATION_ERROR(-20005, 'Cannot issue an offer for a REJECTED or WITHDRAWN application.');
    END IF;
END;
/

-- 6. PLACEMENT Insert Validation & Capacity Enforcement Trigger
-- Compound trigger avoids querying PLACEMENT from its own row-level trigger.
CREATE OR REPLACE TRIGGER trg_placement_before_ins
FOR INSERT ON placement
COMPOUND TRIGGER

    TYPE t_internship_ids IS TABLE OF internship.id%TYPE
        INDEX BY PLS_INTEGER;

    g_internship_ids t_internship_ids;
    g_count PLS_INTEGER := 0;

    BEFORE EACH ROW IS
        v_offer_status offer.status%TYPE;
        v_internship_id internship.id%TYPE;
        v_available_positions internship.available_positions%TYPE;
        v_exists BOOLEAN := FALSE;
    BEGIN
        -- The offer must already be accepted.
        SELECT o.status, a.internship_id
          INTO v_offer_status, v_internship_id
          FROM offer o
          JOIN application a ON a.id = o.application_id
         WHERE o.id = :NEW.offer_id;

        IF v_offer_status <> 'ACCEPTED' THEN
            RAISE_APPLICATION_ERROR(
                -20006,
                'Placement requires an ACCEPTED offer.'
            );
        END IF;

        -- Lock the parent internship to serialize capacity checks.
        SELECT available_positions
          INTO v_available_positions
          FROM internship
         WHERE id = v_internship_id
         FOR UPDATE;

        -- Store each internship ID only once for the statement.
        IF g_count > 0 THEN
            FOR idx IN 1 .. g_count LOOP
                IF g_internship_ids(idx) = v_internship_id THEN
                    v_exists := TRUE;
                    EXIT;
                END IF;
            END LOOP;
        END IF;

        IF NOT v_exists THEN
            g_count := g_count + 1;
            g_internship_ids(g_count) := v_internship_id;
        END IF;
    END BEFORE EACH ROW;


    AFTER STATEMENT IS
        v_available_positions internship.available_positions%TYPE;
        v_filled_positions NUMBER;
        v_internship_id internship.id%TYPE;
    BEGIN
        -- The INSERT statement has completed, so PLACEMENT can now be queried.
        FOR idx IN 1 .. g_count LOOP
            v_internship_id := g_internship_ids(idx);

            SELECT available_positions
              INTO v_available_positions
              FROM internship
             WHERE id = v_internship_id;

            SELECT COUNT(*)
              INTO v_filled_positions
              FROM placement p
              JOIN offer o ON o.id = p.offer_id
              JOIN application a ON a.id = o.application_id
             WHERE a.internship_id = v_internship_id
               AND p.status <> 'TERMINATED';

            IF v_filled_positions > v_available_positions THEN
                RAISE_APPLICATION_ERROR(
                    -20007,
                    'Internship capacity exceeded.'
                );
            END IF;

            IF v_filled_positions >= v_available_positions THEN
                UPDATE internship
                   SET status = 'FILLED'
                 WHERE id = v_internship_id
                   AND status = 'OPEN';
            END IF;
        END LOOP;
    END AFTER STATEMENT;

END trg_placement_before_ins;
/

-- 7. Reporting Views
CREATE OR REPLACE VIEW v_company_application_summary AS
SELECT c.id AS company_id,
       c.name AS company_name,
       c.industry,
       COUNT(DISTINCT i.id) AS total_internships,
       COUNT(a.id) AS total_applications
  FROM company c
  LEFT JOIN internship i ON i.company_id = c.id
  LEFT JOIN application a ON a.internship_id = i.id
 GROUP BY c.id, c.name, c.industry;

CREATE OR REPLACE VIEW v_skill_demand_summary AS
SELECT s.id AS skill_id,
       s.name AS skill_name,
       s.skill_category,
       COUNT(DISTINCT isk.internship_id) AS internships_demanding,
       COUNT(DISTINCT ss.student_id) AS students_possessing
  FROM skill s
  LEFT JOIN internship_skill isk ON isk.skill_id = s.id
  LEFT JOIN student_skill ss ON ss.skill_id = s.id
 GROUP BY s.id, s.name, s.skill_category;

CREATE OR REPLACE VIEW v_internship_capacity_summary AS
SELECT i.id AS internship_id,
       i.title,
       c.name AS company_name,
       i.status,
       i.available_positions,
       COUNT(DISTINCT CASE WHEN p.status <> 'TERMINATED' THEN p.id END) AS filled_positions,
       (i.available_positions - COUNT(DISTINCT CASE WHEN p.status <> 'TERMINATED' THEN p.id END)) AS remaining_positions
  FROM internship i
  JOIN company c ON c.id = i.company_id
  LEFT JOIN application a ON a.internship_id = i.id
  LEFT JOIN offer o ON o.application_id = a.id
  LEFT JOIN placement p ON p.offer_id = o.id
 GROUP BY i.id, i.title, c.name, i.status, i.available_positions;

CREATE OR REPLACE VIEW v_expiring_offers AS
SELECT o.id AS offer_id,
       s.roll_no,
       s.first_name || ' ' || s.last_name AS student_name,
       i.title AS internship_title,
       c.name AS company_name,
       o.offer_date,
       o.offer_expiry_date,
       o.status
  FROM offer o
  JOIN application a ON a.id = o.application_id
  JOIN student s ON s.id = a.student_id
  JOIN internship i ON i.id = a.internship_id
  JOIN company c ON c.id = i.company_id
 WHERE o.status = 'PENDING'
   AND o.offer_expiry_date <= TRUNC(SYSDATE) + 7;

CREATE OR REPLACE VIEW v_placement_summary AS
SELECT p.id AS placement_id,
       p.status AS placement_status,
       p.start_date,
       p.end_date,
       s.roll_no,
       s.first_name || ' ' || s.last_name AS student_name,
       pr.program_code,
       c.name AS company_name,
       i.title AS internship_title,
       o.stipend
  FROM placement p
  JOIN offer o ON o.id = p.offer_id
  JOIN application a ON a.id = o.application_id
  JOIN student s ON s.id = a.student_id
  JOIN program pr ON pr.id = s.program_id
  JOIN internship i ON i.id = a.internship_id
  JOIN company c ON c.id = i.company_id;


-- 7. Prevent reactivation or modification of terminal placements.
CREATE OR REPLACE TRIGGER trg_placement_terminal_guard
BEFORE UPDATE OF status ON placement
FOR EACH ROW
BEGIN
    IF :OLD.status IN ('COMPLETED', 'TERMINATED')
       AND :NEW.status <> :OLD.status THEN
        RAISE_APPLICATION_ERROR(
            -20008,
            'Completed or terminated placements cannot change status.'
        );
    END IF;
END;
