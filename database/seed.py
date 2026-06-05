"""
Database seeding — creates default admin user and sample jobs if none exist.
"""
import os
import logging

from database.db import db
from database.models import ROLE_ADMIN, Job, User

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sample jobs for the recommendation engine
# ---------------------------------------------------------------------------
SAMPLE_JOBS = [
    {
        "title": "Python Backend Developer",
        "description": (
            "We are looking for a skilled Python Backend Developer to design and implement "
            "scalable RESTful APIs using Flask or FastAPI. You will work with PostgreSQL and "
            "Redis, manage deployments on AWS, and collaborate with frontend teams. Strong "
            "understanding of OOP, microservices architecture, and CI/CD pipelines required."
        ),
        "required_skills": "Python, Flask, FastAPI, PostgreSQL, Redis, AWS, Docker, REST API, Git",
    },
    {
        "title": "Frontend React Developer",
        "description": (
            "Join our product team as a Frontend React Developer. You will build responsive, "
            "accessible UIs using React, TypeScript, and Tailwind CSS. Experience with Redux "
            "Toolkit, React Query, and unit testing with Jest is expected. Bonus: Next.js and "
            "GraphQL knowledge."
        ),
        "required_skills": "React, TypeScript, JavaScript, Redux, Tailwind CSS, Jest, Next.js, HTML, CSS, Git",
    },
    {
        "title": "Machine Learning Engineer",
        "description": (
            "We need an ML Engineer to build and deploy production-grade ML models. You will "
            "work on NLP, computer vision, and recommendation systems using scikit-learn, "
            "TensorFlow, and PyTorch. Experience with MLflow, feature engineering, and model "
            "monitoring is essential. Python expertise required."
        ),
        "required_skills": "Python, Machine Learning, scikit-learn, TensorFlow, PyTorch, NLP, MLflow, Docker, SQL",
    },
    {
        "title": "Data Scientist",
        "description": (
            "As a Data Scientist you will extract insights from large datasets, build predictive "
            "models, and present findings to stakeholders. Proficiency in Python (pandas, NumPy, "
            "matplotlib), statistical analysis, A/B testing, and SQL is required. Experience "
            "with Spark and cloud data warehouses (BigQuery / Redshift) is a plus."
        ),
        "required_skills": "Python, pandas, NumPy, SQL, Machine Learning, Statistics, A/B Testing, Tableau, BigQuery",
    },
    {
        "title": "Full Stack Developer (Django + Vue)",
        "description": (
            "Build end-to-end features across our Django REST backend and Vue.js frontend. "
            "You will design database schemas, write migrations, implement REST and WebSocket "
            "endpoints, and create polished UI components. Docker, Nginx, and Linux server "
            "skills expected."
        ),
        "required_skills": "Python, Django, Vue.js, JavaScript, PostgreSQL, Docker, Nginx, REST API, HTML, CSS",
    },
    {
        "title": "DevOps / Cloud Engineer",
        "description": (
            "Looking for a DevOps Engineer to manage our AWS infrastructure using Terraform. "
            "You will design CI/CD pipelines with GitHub Actions, manage Kubernetes clusters, "
            "monitor services with Prometheus and Grafana, and enforce security best practices. "
            "Linux shell scripting and Ansible knowledge required."
        ),
        "required_skills": "AWS, Terraform, Kubernetes, Docker, CI/CD, GitHub Actions, Linux, Ansible, Prometheus, Grafana",
    },
    {
        "title": "Android Developer (Kotlin)",
        "description": (
            "Develop and maintain our Android application using Kotlin and Jetpack Compose. "
            "You will integrate REST APIs, implement MVVM architecture, write unit and UI tests, "
            "and publish releases to the Play Store. Experience with Room, Hilt, and Coroutines "
            "is required."
        ),
        "required_skills": "Kotlin, Android, Jetpack Compose, MVVM, Coroutines, Room, Hilt, REST API, Git",
    },
    {
        "title": "iOS Developer (Swift)",
        "description": (
            "Build high-quality iOS apps using Swift and SwiftUI. You will work on Core Data, "
            "networking with URLSession, push notifications, and App Store submissions. "
            "Strong knowledge of UIKit, MVVM design pattern, and Xcode Instruments for "
            "performance profiling required."
        ),
        "required_skills": "Swift, SwiftUI, UIKit, Core Data, Xcode, MVVM, REST API, Git, iOS",
    },
    {
        "title": "Cybersecurity Analyst",
        "description": (
            "Protect our infrastructure by monitoring threats, performing vulnerability "
            "assessments, and responding to incidents. You will use SIEM tools, conduct "
            "penetration testing, and develop security policies. Certifications such as "
            "CEH, CISSP, or CompTIA Security+ preferred. Networking and Linux skills essential."
        ),
        "required_skills": "Network Security, Penetration Testing, SIEM, Linux, Python, Firewall, CompTIA Security+, Incident Response",
    },
    {
        "title": "UI/UX Designer",
        "description": (
            "Design intuitive user experiences for web and mobile products. You will conduct "
            "user research, create wireframes and prototypes in Figma, and collaborate with "
            "engineers on implementation. A strong portfolio demonstrating design thinking, "
            "accessibility standards, and responsive design is required."
        ),
        "required_skills": "Figma, UI Design, UX Research, Prototyping, Wireframing, Adobe XD, CSS, Responsive Design, Accessibility",
    },
    {
        "title": "Business Analyst",
        "description": (
            "Bridge the gap between business stakeholders and technical teams. You will gather "
            "requirements, create functional specs, analyze data using Excel and SQL, and "
            "document workflows using BPMN. Experience with Agile/Scrum, JIRA, and Confluence "
            "is required."
        ),
        "required_skills": "Business Analysis, SQL, Excel, JIRA, Agile, Scrum, Requirements Gathering, BPMN, Confluence",
    },
    {
        "title": "Java Spring Boot Developer",
        "description": (
            "Design and build enterprise-grade backend services using Java and Spring Boot. "
            "You will implement RESTful and gRPC APIs, work with Hibernate/JPA and MySQL, "
            "write JUnit tests, and manage builds with Maven or Gradle. Knowledge of "
            "microservices patterns and message queues (Kafka/RabbitMQ) is valued."
        ),
        "required_skills": "Java, Spring Boot, Hibernate, MySQL, REST API, Kafka, Docker, Maven, JUnit, Microservices",
    },
    {
        "title": "Data Engineer",
        "description": (
            "Build robust data pipelines using Apache Spark, Airflow, and dbt. You will "
            "ingest data from multiple sources, transform it into analytics-ready tables in "
            "a cloud data warehouse, and ensure data quality. Strong SQL, Python, and "
            "knowledge of data modelling concepts required."
        ),
        "required_skills": "Python, SQL, Apache Spark, Airflow, dbt, BigQuery, AWS Glue, Data Modeling, ETL, Docker",
    },
    {
        "title": "Product Manager",
        "description": (
            "Lead the product roadmap for our SaaS platform. You will define feature "
            "requirements, prioritise the backlog, conduct market research, and work closely "
            "with design and engineering teams. Experience with OKRs, user story mapping, "
            "and analytics tools (Mixpanel, Amplitude) required."
        ),
        "required_skills": "Product Management, Agile, JIRA, User Stories, Roadmap, Market Research, Analytics, Stakeholder Management",
    },
    {
        "title": "QA / Test Automation Engineer",
        "description": (
            "Ensure product quality by designing and maintaining automated test suites using "
            "Selenium, Playwright, or Cypress. You will write API tests with Postman/pytest, "
            "integrate tests in CI pipelines, and mentor the team on QA best practices. "
            "Python or JavaScript scripting skills required."
        ),
        "required_skills": "Selenium, Playwright, Cypress, Pytest, Postman, CI/CD, Python, JavaScript, JIRA, Test Automation",
    },
]


def seed_default_admin() -> None:
    """
    Create default admin account when no admin exists.
    Credentials configurable via environment variables.
    """
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@intellihire.ai").lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "Admin@12345")
    admin_name = os.environ.get("ADMIN_NAME", "System Administrator")

    if User.query.filter_by(role=ROLE_ADMIN).first():
        logger.debug("Admin user already exists — skipping seed.")
        return

    if User.query.filter_by(email=admin_email).first():
        logger.debug("Admin email already registered — skipping seed.")
        return

    admin = User(full_name=admin_name, email=admin_email, role=ROLE_ADMIN)
    admin.set_password(admin_password)
    db.session.add(admin)
    db.session.commit()
    logger.info("Default admin user seeded: %s", admin_email)


def seed_sample_jobs() -> None:
    """
    Insert sample job postings when the jobs table is empty.
    Safe to call on every startup — skips if jobs already exist.
    """
    if Job.query.first():
        logger.debug("Jobs already exist — skipping job seed.")
        return

    for job_data in SAMPLE_JOBS:
        db.session.add(Job(**job_data))

    db.session.commit()
    logger.info("Seeded %d sample jobs into the database.", len(SAMPLE_JOBS))
