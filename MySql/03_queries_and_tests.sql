USE church_db;

-- =====================================================================
-- A. DATA RETRIEVAL (each query joins 2 or more relations)
-- =====================================================================

-- Q1. Top 10 members by total giving (MEMBER + DONATION)
SELECT m.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS Member,
       COUNT(*) AS Gifts, SUM(d.Amount) AS Total
FROM MEMBER m JOIN DONATION d ON d.MemberID = m.MemberID
GROUP BY m.MemberID, Member
ORDER BY Total DESC LIMIT 10;

-- Q2. Donation totals by year and type
SELECT YEAR(DonationDate) AS Yr, DonationType,
       COUNT(*) AS Gifts, SUM(Amount) AS Total
FROM DONATION
GROUP BY Yr, DonationType
ORDER BY Yr, Total DESC;

-- Q3. Clergy with their member details and number of preachings hosted
--     (CLERGY + MEMBER + GOSPEL_PREACHING)
SELECT c.ClergyID, CONCAT(m.FirstName,' ',m.LastName) AS Clergy,
       c.ClergyPosition, c.OrdinationDate, c.ServicesStartDate,
       COUNT(gp.PreacherID) AS PreachingsHosted
FROM CLERGY c
JOIN MEMBER m ON m.MemberID = c.MemberID
LEFT JOIN GOSPEL_PREACHING gp ON gp.ClergyID = c.ClergyID
GROUP BY c.ClergyID, Clergy, c.ClergyPosition, c.OrdinationDate, c.ServicesStartDate
ORDER BY c.OrdinationDate;

-- Q4. Events with number of participants (CHURCH_EVENT + PARTICIPATES_IN)
SELECT e.EventName, e.DateOfEvent, e.EventType,
       COUNT(p.MemberID) AS Participants
FROM CHURCH_EVENT e
LEFT JOIN PARTICIPATES_IN p ON p.EventName = e.EventName
GROUP BY e.EventName, e.DateOfEvent, e.EventType
ORDER BY e.DateOfEvent;

-- Q5. Members who gave to the Building Fund AND attended the Food Drive
--     (MEMBER + DONATION + PARTICIPATES_IN)
SELECT DISTINCT m.MemberID, m.FirstName, m.LastName
FROM MEMBER m
JOIN DONATION d ON d.MemberID = m.MemberID AND d.DonationType = 'Building Fund'
JOIN PARTICIPATES_IN p ON p.MemberID = m.MemberID AND p.EventName = 'Food Drive';

-- Q6. Members who have never donated (anti-join with NOT EXISTS)
SELECT m.MemberID, m.FirstName, m.LastName, m.JoinDate
FROM MEMBER m
WHERE NOT EXISTS (SELECT 1 FROM DONATION d WHERE d.MemberID = m.MemberID)
ORDER BY m.LastName;

-- Q7. Members whose total giving is above the average member total (nested subquery)
SELECT t.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS Member, t.Total
FROM (SELECT MemberID, SUM(Amount) AS Total
      FROM DONATION WHERE MemberID IS NOT NULL GROUP BY MemberID) t
JOIN MEMBER m ON m.MemberID = t.MemberID
WHERE t.Total > (SELECT AVG(x.Total)
                 FROM (SELECT SUM(Amount) AS Total
                       FROM DONATION WHERE MemberID IS NOT NULL
                       GROUP BY MemberID) x)
ORDER BY t.Total DESC;

-- Q8. Visiting preachers with the host clergy name
--     (GOSPEL_PREACHING + CLERGY + MEMBER)
SELECT gp.PreacherName, gp.PreachingDate,
       CONCAT(m.FirstName,' ',m.LastName) AS HostClergy, c.ClergyPosition
FROM GOSPEL_PREACHING gp
JOIN CLERGY c ON c.ClergyID = gp.ClergyID
JOIN MEMBER m ON m.MemberID = c.MemberID
ORDER BY gp.PreachingDate;

-- Q9. Sunday school departments and their managers (SUNDAY_SCHOOL_MANAGEMENT + MEMBER)
SELECT s.DeptName, s.DeptBudget,
       CONCAT(m.FirstName,' ',m.LastName) AS Manager,
       IF(s.DeptChair = 1, 'Chair', 'Staff') AS Role
FROM SUNDAY_SCHOOL_MANAGEMENT s
JOIN MEMBER m ON m.MemberID = s.MemberID
ORDER BY s.DeptBudget DESC;

-- Q10. Members in more than one department, with the department list
SELECT m.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS Member,
       GROUP_CONCAT(md.Department ORDER BY md.Department SEPARATOR ', ') AS Departments
FROM MEMBER m
JOIN MEMBER_DEPARTMENT md ON md.MemberID = m.MemberID
GROUP BY m.MemberID, Member
HAVING COUNT(*) > 1;

-- Q11. Giving by department (MEMBER_DEPARTMENT + DONATION)
SELECT md.Department,
       COUNT(DISTINCT md.MemberID) AS Members,
       COUNT(d.DonationID) AS Gifts,
       COALESCE(SUM(d.Amount), 0) AS Total
FROM MEMBER_DEPARTMENT md
LEFT JOIN DONATION d ON d.MemberID = md.MemberID
GROUP BY md.Department
ORDER BY Total DESC;

-- Q12. Anonymous vs. member donations by type
SELECT DonationType,
       SUM(CASE WHEN MemberID IS NULL THEN Amount ELSE 0 END)     AS Anonymous,
       SUM(CASE WHEN MemberID IS NOT NULL THEN Amount ELSE 0 END) AS FromMembers,
       SUM(Amount) AS Total
FROM DONATION
GROUP BY DonationType;

-- Q13. Parish council members with their titles (PARISH_COUNCIL + MEMBER)
SELECT pc.Title,
       CONCAT(m.FirstName,' ',m.LastName) AS ParishCouncilMember,
       pc.LeadResponsible,
       pc.AdditionalResponsible
FROM PARISH_COUNCIL pc
JOIN MEMBER m ON m.MemberID = pc.MemberID
ORDER BY pc.Title;

-- =====================================================================
-- B. DATA MANIPULATION (inside a transaction so the demo data is unchanged)
-- =====================================================================
START TRANSACTION;

-- M1. INSERT a new member, then a donation for them
INSERT INTO MEMBER (FirstName, MiddleName, LastName, Gender, DateOfBirth, Email, PhoneNumber, JoinDate, Address)
VALUES ('Test', NULL, 'Person', 'F', '1995-04-02', 'test.person@example.com',
        '704-555-9999', '2026-01-10', '1 Demo Ln, Charlotte, NC 28202');
SET @newid = LAST_INSERT_ID();

INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (@newid, 'Tithe', '2026-02-01', 100.00);

-- M2. INSERT an anonymous donation (MemberID is NULL)
INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (NULL, 'Other Gift', '2026-02-08', 60.00);

-- M3. UPDATE a donation amount (fires the audit trigger)
UPDATE DONATION SET Amount = 150.00 WHERE MemberID = @newid;
SELECT * FROM DONATION_AUDIT ORDER BY AuditID DESC LIMIT 3;   -- expect an INSERT row and an UPDATE row

-- M4. UPDATE: raise the Youth department budget by 10%
SET SQL_SAFE_UPDATES = 0;

UPDATE SUNDAY_SCHOOL_MANAGEMENT SET DeptBudget = DeptBudget * 1.10 WHERE DeptName LIKE 'Children%';

SET SQL_SAFE_UPDATES = 1;

-- M5. Register the new member for an event, then check it
INSERT INTO PARTICIPATES_IN (MemberID, EventName) VALUES (@newid, 'Good Friday');
SELECT * FROM PARTICIPATES_IN WHERE MemberID = @newid;
 
-- M6. DELETE: remove the test member (their donation must be deleted first,
--     because DONATION uses ON DELETE RESTRICT; participation rows cascade)
DELETE FROM DONATION WHERE MemberID = @newid;
DELETE FROM MEMBER   WHERE MemberID = @newid;

ROLLBACK;     -- undo everything above; change to COMMIT to keep the changes

-- =====================================================================
-- C. CONSTRAINT AND TRIGGER TESTS  (each statement SHOULD FAIL)
--    Run them one at a time with Ctrl+Enter.
-- =====================================================================

-- C1. CHECK: negative donation amount           -> Error 3819 (ck_don_amount)
INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (3, 'Tithe', '2026-01-01', -5);

-- C2. CHECK: invalid donation type              -> Error 3819 (ck_don_type)
INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (3, 'Special', '2026-01-01', 10);

-- C3. FOREIGN KEY: donation by a missing member -> Error 1452
INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (9999, 'Tithe', '2026-01-01', 10);

-- C4. UNIQUE: duplicate email                   -> Error 1062 (uq_member_email)
INSERT INTO MEMBER (FirstName, LastName, Gender, DateOfBirth, Email, PhoneNumber, JoinDate, Address)
VALUES ('Dup', 'Email', 'M', '1990-01-01', 'paul.campbell1@example.com', '704-555-0000', '2020-01-01', 'x');

-- C5. CHECK: invalid gender                     -> Error 3819 (ck_member_gender)
INSERT INTO MEMBER (FirstName, LastName, Gender, DateOfBirth, Email, PhoneNumber, JoinDate, Address)
VALUES ('Bad', 'Gender', 'X', '1990-01-01', 'bad.gender@example.com', '704-555-0001', '2020-01-01', 'x');

-- C6. CHECK: services start before ordination   -> Error 3819 (ck_clergy_dates)
INSERT INTO CLERGY (MemberID, ClergyPosition, OrdinationDate, ServicesStartDate)
VALUES (3, 'Deacon', '2015-06-01', '2015-01-01');

-- C7. CHECK: negative Sunday school budget      -> Error 3819 (ck_ssm_budget)
UPDATE SUNDAY_SCHOOL_MANAGEMENT SET DeptBudget = -100 WHERE DeptName LIKE 'Children%';

-- C8. UNIQUE: member already is clergy          -> Error 1062 (uq_clergy_member)
--     (member 41 is clergy in the sample data)
INSERT INTO CLERGY (MemberID, ClergyPosition, OrdinationDate, ServicesStartDate)
VALUES (41, 'Deacon', '2010-01-01', '2010-02-01');

-- C9. FOREIGN KEY: preaching for a missing clergy -> Error 1452
INSERT INTO GOSPEL_PREACHING (ClergyID, PreacherID, PreacherName, PreachingDate)
VALUES (999, 500, 'Nobody', '2026-05-01');

-- C10. RESTRICT: delete a member who has donations -> Error 1451
DELETE FROM MEMBER WHERE MemberID = 46;

-- C11. TRIGGER trg_donation_date_check: donation before the donor joined
--      -> Error 1644 'Donation date is earlier than the donor's join date'
INSERT INTO DONATION (MemberID, DonationType, DonationDate, Amount)
VALUES (3, 'Tithe', '1999-01-01', 10);

-- C12. TRIGGER trg_clergy_age_check: clergy under 21 at ordination
--      (member 1 was born in 2008)
--      -> Error 1644 'Clergy must be at least 21 years old at ordination'
INSERT INTO CLERGY (MemberID, ClergyPosition, OrdinationDate, ServicesStartDate)
VALUES (1, 'Deacon', '2020-01-01', '2020-02-01');

-- C13. TRIGGER trg_participation_check: event held before the member joined
--      Run these four statements together, as one block.
START TRANSACTION;
UPDATE CHURCH_EVENT SET DateOfEvent = '2000-01-01' WHERE EventName = 'Good Friday';
INSERT INTO PARTICIPATES_IN (MemberID, EventName) VALUES (2, 'Good Friday');   
ROLLBACK;     

