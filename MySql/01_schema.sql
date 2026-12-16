CREATE DATABASE church_db CHARACTER SET utf8mb4;
USE church_db;

CREATE TABLE MEMBER (
  MemberID     INT AUTO_INCREMENT PRIMARY KEY,
  FirstName    VARCHAR(40) NOT NULL,
  MiddleName   VARCHAR(40) NULL,
  LastName     VARCHAR(40) NOT NULL,
  Gender       CHAR(1)     NOT NULL,
  DateOfBirth  DATE        NOT NULL,
  Email        VARCHAR(100) NOT NULL,
  PhoneNumber  VARCHAR(20) NOT NULL,
  JoinDate     DATE        NOT NULL,
  Address      VARCHAR(150) NOT NULL,
  CONSTRAINT uq_member_email UNIQUE (Email),
  CONSTRAINT ck_member_gender CHECK (Gender IN ('M','F')),
  CONSTRAINT ck_member_email  CHECK (Email LIKE '%_@_%.__%'),
  CONSTRAINT ck_member_join   CHECK (JoinDate >= DateOfBirth)
) ENGINE=InnoDB;

CREATE TABLE MEMBER_DEPARTMENT (
  MemberID   INT         NOT NULL,
  Department VARCHAR(50) NOT NULL,
  PRIMARY KEY (MemberID, Department),
  CONSTRAINT fk_md_member FOREIGN KEY (MemberID) REFERENCES MEMBER(MemberID)
    ON DELETE CASCADE ON UPDATE CASCADE
) ;

CREATE TABLE PARISH_COUNCIL (
  MemberID              INT PRIMARY KEY,
  Title                 VARCHAR(50)  NOT NULL,
  LeadResponsible       VARCHAR(100) NOT NULL,
  AdditionalResponsible VARCHAR(100) NULL,
  CONSTRAINT fk_pc_member FOREIGN KEY (MemberID) REFERENCES MEMBER(MemberID)
    ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE CLERGY (
  ClergyID          INT AUTO_INCREMENT PRIMARY KEY,
  MemberID          INT NOT NULL,
  ClergyPosition    VARCHAR(50) NOT NULL,
  OrdinationDate    DATE NOT NULL,
  ServicesStartDate DATE NOT NULL,
  CONSTRAINT uq_clergy_member UNIQUE (MemberID),
  CONSTRAINT ck_clergy_dates CHECK (ServicesStartDate >= OrdinationDate),
  CONSTRAINT fk_clergy_member  FOREIGN KEY (MemberID) REFERENCES MEMBER(MemberID)
    ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE SUNDAY_SCHOOL_MANAGEMENT (
  MemberID        INT PRIMARY KEY,
  DeptChair       TINYINT(1)    NOT NULL DEFAULT 0,   -- 1 = this member chairs the department
  DeptName        VARCHAR(60)   NOT NULL,
  DeptBudget      DECIMAL(10,2) NOT NULL,
  Responsible     VARCHAR(100)  NOT NULL,
  CONSTRAINT ck_ssm_budget CHECK (DeptBudget >= 0),
  CONSTRAINT fk_ssm_member  FOREIGN KEY (MemberID) REFERENCES MEMBER(MemberID)
    ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE DONATION (
  DonationID      INT AUTO_INCREMENT PRIMARY KEY,
  MemberID        INT NULL,                       -- Member Makes Donation
  DonationType    VARCHAR(30)   NOT NULL,
  DonationDate    DATE          NOT NULL,
  Amount          DECIMAL(10,2) NOT NULL,
  CONSTRAINT ck_don_amount CHECK (Amount > 0),
  CONSTRAINT ck_don_type CHECK (DonationType IN ('Tithe', 'Building Fund', 'Other Gift')),
  CONSTRAINT fk_don_member  FOREIGN KEY (MemberID) REFERENCES MEMBER(MemberID)
    ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE TABLE CHURCH_EVENT (
  EventName       VARCHAR(80) PRIMARY KEY,
  DateOfEvent     DATE NOT NULL,
  Location        VARCHAR(100) NOT NULL,
  EventType       VARCHAR(40) NOT NULL,
  RoutineActivity VARCHAR(100) NULL
);


CREATE TABLE GOSPEL_PREACHING (            -- weak entity, owner = CLERGY
  ClergyID          INT NOT NULL,
  PreacherID        INT NOT NULL,          -- partial key
  PreacherName      VARCHAR(80) NOT NULL,
  PreachingDate     DATE NOT NULL,
  PRIMARY KEY (ClergyID, PreacherID),

  CONSTRAINT fk_gp_clergy FOREIGN KEY (ClergyID) REFERENCES CLERGY(ClergyID)
    ON DELETE CASCADE ON UPDATE RESTRICT

);


CREATE TABLE APP_USER (
  UserID       INT AUTO_INCREMENT PRIMARY KEY,
  Username     VARCHAR(40)  NOT NULL,
  Email        VARCHAR(100) NOT NULL,
  PasswordHash VARCHAR(255) NOT NULL,
  CreatedAt    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_user_name  UNIQUE (Username),
  CONSTRAINT uq_user_email UNIQUE (Email),
  CONSTRAINT ck_user_name  CHECK (CHAR_LENGTH(Username) >= 3)
);
RENAME TABLE sakila.app_user TO church_db.app_user;
SHOW TABLES LIKE 'APP_USER';
USE church_db;
SHOW TABLES LIKE 'APP_USER';

CREATE TABLE PARTICIPATES_IN (
  MemberID  INT         NOT NULL,
  EventName VARCHAR(80) NOT NULL,
  PRIMARY KEY (MemberID, EventName),
  CONSTRAINT fk_pi_member FOREIGN KEY (MemberID)  REFERENCES MEMBER(MemberID)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_pi_event  FOREIGN KEY (EventName) REFERENCES CHURCH_EVENT(EventName)
    ON DELETE CASCADE ON UPDATE CASCADE
);

-- Audit table used by the donation audit triggers
CREATE TABLE DONATION_AUDIT (
  AuditID    INT AUTO_INCREMENT PRIMARY KEY,
  DonationID INT NOT NULL,
  Action     VARCHAR(10) NOT NULL,
  OldAmount  DECIMAL(10,2) NULL,
  NewAmount  DECIMAL(10,2) NULL,
  ChangedAt  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE INDEX idx_donation_member ON DONATION(MemberID);
CREATE INDEX idx_donation_date   ON DONATION(DonationDate);


-- =====================================================================
-- TRIGGERS
-- =====================================================================
DELIMITER $$

CREATE TRIGGER trg_donation_date_check BEFORE INSERT ON DONATION
FOR EACH ROW
BEGIN
  DECLARE j DATE;
  SELECT JoinDate INTO j FROM MEMBER WHERE MemberID = NEW.MemberID;
  IF NEW.DonationDate < j THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Donation date is earlier than the donor''s join date';
  END IF;
END$$

CREATE TRIGGER trg_clergy_age_check BEFORE INSERT ON CLERGY
FOR EACH ROW
BEGIN
  DECLARE dob DATE;
  SELECT DateOfBirth INTO dob FROM MEMBER WHERE MemberID = NEW.MemberID;
  IF TIMESTAMPDIFF(YEAR, dob, NEW.OrdinationDate) < 21 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Clergy must be at least 21 years old at ordination';
  END IF;
END$$

CREATE TRIGGER trg_donation_audit_ins AFTER INSERT ON DONATION
FOR EACH ROW
BEGIN
  INSERT INTO DONATION_AUDIT (DonationID, Action, NewAmount)
  VALUES (NEW.DonationID, 'INSERT', NEW.Amount);
END$$

CREATE TRIGGER trg_donation_audit_upd AFTER UPDATE ON DONATION
FOR EACH ROW
BEGIN
  IF OLD.Amount <> NEW.Amount THEN
    INSERT INTO DONATION_AUDIT (DonationID, Action, OldAmount, NewAmount)
    VALUES (NEW.DonationID, 'UPDATE', OLD.Amount, NEW.Amount);
  END IF;
END$$

CREATE TRIGGER trg_participation_check BEFORE INSERT ON PARTICIPATES_IN
FOR EACH ROW
BEGIN
  DECLARE j DATE;
  DECLARE d DATE;
  SELECT JoinDate INTO j FROM MEMBER WHERE MemberID = NEW.MemberID;
  SELECT DateOfEvent INTO d FROM CHURCH_EVENT WHERE EventName = NEW.EventName;
  IF d < j THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Member cannot participate in an event held before they joined';
  END IF;
END$$

DELIMITER ;
SHOW TABLES;

