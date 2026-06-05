"""
Add resume parsing columns and ranking/history tables to existing databases (SQLite/MySQL).
Safe to run multiple times — skips columns/tables that already exist.
"""
import logging

from sqlalchemy import inspect, text

from database.db import db

logger = logging.getLogger(__name__)


def upgrade_resume_parsing_columns(app) -> None:
    """Add parsed_text, parsing_status, skill_extraction_status, confidence_score, ranking tables if missing."""
    with app.app_context():
        inspector = inspect(db.engine)
        dialect = db.engine.dialect.name

        # 1. Update resumes table
        if "resumes" in inspector.get_table_names():
            existing_resumes = {col["name"] for col in inspector.get_columns("resumes")}

            if "parsed_text" not in existing_resumes:
                if dialect == "sqlite":
                    sql = "ALTER TABLE resumes ADD COLUMN parsed_text TEXT"
                else:
                    sql = "ALTER TABLE resumes ADD COLUMN parsed_text TEXT NULL"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            if "parsing_status" not in existing_resumes:
                if dialect == "sqlite":
                    sql = "ALTER TABLE resumes ADD COLUMN parsing_status TEXT DEFAULT 'pending'"
                else:
                    sql = (
                        "ALTER TABLE resumes ADD COLUMN parsing_status "
                        "VARCHAR(20) NOT NULL DEFAULT 'pending'"
                    )
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            if "skill_extraction_status" not in existing_resumes:
                if dialect == "sqlite":
                    sql = "ALTER TABLE resumes ADD COLUMN skill_extraction_status TEXT DEFAULT 'pending'"
                else:
                    sql = (
                        "ALTER TABLE resumes ADD COLUMN skill_extraction_status "
                        "VARCHAR(20) NOT NULL DEFAULT 'pending'"
                    )
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            db.session.execute(
                text("UPDATE resumes SET parsing_status = 'pending' WHERE parsing_status IS NULL")
            )
            db.session.execute(
                text("UPDATE resumes SET skill_extraction_status = 'pending' WHERE skill_extraction_status IS NULL")
            )
            db.session.commit()

        # 2. Update skills table
        if "skills" in inspector.get_table_names():
            existing_skills = {col["name"] for col in inspector.get_columns("skills")}

            if "confidence_score" not in existing_skills:
                if dialect == "sqlite":
                    sql = "ALTER TABLE skills ADD COLUMN confidence_score REAL DEFAULT 0.0"
                else:
                    sql = "ALTER TABLE skills ADD COLUMN confidence_score FLOAT DEFAULT 0.0"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))
            
            db.session.execute(
                text("UPDATE skills SET confidence_score = 0.0 WHERE confidence_score IS NULL")
            )
            db.session.commit()

        # 3. Create candidate_profiles table if missing
        if "candidate_profiles" not in inspector.get_table_names():
            logger.info("Table candidate_profiles is missing. Creating...")
            from database.models import CandidateProfile
            CandidateProfile.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table candidate_profiles created successfully.")
            
        # 4. Create ai_analyses table if missing
        if "ai_analyses" not in inspector.get_table_names():
            logger.info("Table ai_analyses is missing. Creating...")
            from database.models import AIAnalysis
            AIAnalysis.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table ai_analyses created successfully.")

        # 5. Update candidate_scores table
        if "candidate_scores" in inspector.get_table_names():
            existing_scores = {col["name"] for col in inspector.get_columns("candidate_scores")}

            if "prediction_confidence" not in existing_scores:
                if dialect == "sqlite":
                    sql = "ALTER TABLE candidate_scores ADD COLUMN prediction_confidence REAL DEFAULT 0.0"
                else:
                    sql = "ALTER TABLE candidate_scores ADD COLUMN prediction_confidence FLOAT DEFAULT 0.0"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            # Add predicted_role column if missing
            if "predicted_role" not in existing_scores:
                if dialect == "sqlite":
                    sql = "ALTER TABLE candidate_scores ADD COLUMN predicted_role TEXT NULL"
                else:
                    sql = "ALTER TABLE candidate_scores ADD COLUMN predicted_role VARCHAR(50) NULL"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            # Add role_confidence column if missing
            if "role_confidence" not in existing_scores:
                if dialect == "sqlite":
                    sql = "ALTER TABLE candidate_scores ADD COLUMN role_confidence REAL DEFAULT 0.0"
                else:
                    sql = "ALTER TABLE candidate_scores ADD COLUMN role_confidence FLOAT DEFAULT 0.0"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            if "verdict" not in existing_scores:
                if dialect == "sqlite":
                    sql = "ALTER TABLE candidate_scores ADD COLUMN verdict TEXT NULL"
                else:
                    sql = "ALTER TABLE candidate_scores ADD COLUMN verdict VARCHAR(50) NULL"
                logger.info("Applying: %s", sql)
                db.session.execute(text(sql))

            # Initialize default values for new columns
            db.session.execute(
                text("UPDATE candidate_scores SET prediction_confidence = 0.0 WHERE prediction_confidence IS NULL")
            )
            db.session.execute(
                text("UPDATE candidate_scores SET role_confidence = 0.0 WHERE role_confidence IS NULL")
            )
            db.session.commit()

        # 6. Create candidate_rankings table if missing
        if "candidate_rankings" not in inspector.get_table_names():
            logger.info("Table candidate_rankings is missing. Creating...")
            from database.models import CandidateRanking
            CandidateRanking.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table candidate_rankings created successfully.")

        # 7. Create rank_histories table if missing
        if "rank_histories" not in inspector.get_table_names():
            logger.info("Table rank_histories is missing. Creating...")
            from database.models import RankHistory
            RankHistory.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table rank_histories created successfully.")

        # 8. Create interview_sessions table if missing
        if "interview_sessions" not in inspector.get_table_names():
            logger.info("Table interview_sessions is missing. Creating...")
            from database.models import InterviewSession
            InterviewSession.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table interview_sessions created successfully.")

        # 9. Create chat_sessions table if missing
        if "chat_sessions" not in inspector.get_table_names():
            logger.info("Table chat_sessions is missing. Creating...")
            from database.models import ChatSession
            ChatSession.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table chat_sessions created successfully.")

        # 10. Create chat_messages table if missing
        if "chat_messages" not in inspector.get_table_names():
            logger.info("Table chat_messages is missing. Creating...")
            from database.models import ChatMessage
            ChatMessage.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table chat_messages created successfully.")

        # 11. Create skill_gap_analyses table if missing
        if "skill_gap_analyses" not in inspector.get_table_names():
            logger.info("Table skill_gap_analyses is missing. Creating...")
            from database.models import SkillGapAnalysis
            SkillGapAnalysis.__table__.create(db.engine)
            db.session.commit()
            logger.info("Table skill_gap_analyses created successfully.")

        logger.info("Database schema upgrade check complete.")
