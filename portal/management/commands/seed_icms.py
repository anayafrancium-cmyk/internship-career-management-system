import datetime
import shutil
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from portal.models import (
    Application, ApplicationStatus, ApplicationStatusHistory,
    Company, CompanyContact, Department, Internship, InternshipSkill,
    Interview, Offer, Placement, Program, Resume, Skill, Student,
    StudentSkill,
)


class Command(BaseCommand):
    help = "Create interconnected, repeatable ICMS evaluation data."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        today = datetime.date.today()
        counts = {}

        def record(label, created):
            counts[label] = counts.get(label, 0) + int(created)

        def get_or_create(model, label, **kwargs):
            obj, created = model.objects.get_or_create(**kwargs)
            record(label, created)
            return obj

        # Reuse only approved departments.
        departments = {}
        for name, code in [
            ("Computer Science", "CS"),
            ("Software Engineering", "SE"),
            ("Data Science", "DS"),
        ]:
            dept = Department.objects.get(department_name=name)
            if dept.verification_status != "APPROVED":
                raise ValueError(f"{name} must be approved before seeding.")
            departments[code] = dept

        # Reuse the actual approved academic programs.
        programs = {}
        for code, dept_code, program_name in [
            ("BSCS", "CS", "BS Computer Science"),
            ("BSSE", "SE", "BS Software Engineering"),
            ("BSDS", "DS", "BS Data Science"),
        ]:
            programs[code] = Program.objects.get(
                department=departments[dept_code],
                program_name=program_name,
            )

        # Skills.
        skill_data = [
            ("Python", "TECHNICAL"), ("Java", "TECHNICAL"),
            ("C++", "TECHNICAL"), ("Django", "TECHNICAL"),
            ("React", "TECHNICAL"), ("JavaScript", "TECHNICAL"),
            ("SQL", "TECHNICAL"), ("HTML", "TECHNICAL"),
            ("CSS", "TECHNICAL"), ("REST APIs", "TECHNICAL"),
            ("Machine Learning", "DOMAIN"), ("Data Analysis", "DOMAIN"),
            ("Cloud Computing", "DOMAIN"), ("Cybersecurity", "DOMAIN"),
            ("Oracle Database", "TOOL"), ("Git", "TOOL"),
            ("Linux", "TOOL"), ("Docker", "TOOL"),
            ("Communication", "SOFT"), ("Problem Solving", "SOFT"),
            ("Teamwork", "SOFT"), ("Critical Thinking", "SOFT"),
        ]
        skills = {}
        for name, category in skill_data:
            skills[name] = get_or_create(
                Skill, "Skills", name=name,
                defaults={"skill_category": category},
            )

        # Synthetic student identities. Reserved .example addresses
        # are intentionally non-deliverable.
        first_names = [
            "Sana", "Ahmed", "Mariam", "Hassan", "Areeba", "Hamza",
            "Fatima", "Usman", "Noor", "Daniyal", "Laiba", "Zain",
            "Iqra", "Bilal", "Mehak", "Saad", "Hafsa", "Talha",
            "Eman", "Rayan", "Amna", "Farhan", "Hania", "Taha",
            "Mahnoor", "Adeel", "Zoya", "Huzaifa", "Ayesha", "Owais",
            "Minal", "Abdullah", "Rida", "Kashif", "Anum", "Shahzaib",
        ]
        last_names = [
            "Iqbal", "Malik", "Sheikh", "Raza", "Ahmed", "Khan",
            "Butt", "Siddiqui", "Qureshi", "Farooq", "Javed", "Shah",
        ]
        students = []

        for i, first in enumerate(first_names):
            last = last_names[i % len(last_names)]
            program_code = ["BSCS", "BSSE", "BSDS"][i % 3]
            roll = f"25-{['CS', 'SE', 'DS'][i % 3]}-{1001 + i:04d}"
            email = f"{first.lower()}.{last.lower()}.{i+1}@students.example"

            # Broad CGPA distribution for filtering and eligibility demos.
            cgpa_values = [
                "3.92", "3.75", "3.48", "3.21", "2.87", "3.61",
                "2.45", "3.05", "3.83", "2.71", "3.36", "3.98",
            ]
            cgpa = Decimal(cgpa_values[i % len(cgpa_values)])

            student, created = Student.objects.get_or_create(
                roll_no=roll,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "name": f"{first} {last}",
                    "email": email,
                    "program": programs[program_code],
                    "current_semester": 4 + (i % 3),
                    "cgpa": cgpa,
                    "enrollment_year": 2024,
                    "graduation_year": 2028,
                },
            )
            if student.email != email:
                raise ValueError(f"Student identity conflict: {roll}")
            students.append(student)
            record("Students", created)

        # Give students varied technical and professional skills.
        skill_names = list(skills)
        for i, student in enumerate(students):
            for offset in range(4):
                skill = skills[skill_names[(i + offset * 3) % len(skill_names)]]
                _, created = StudentSkill.objects.get_or_create(
                    student=student,
                    skill=skill,
                    defaults={
                        "proficiency": [
                            "BEGINNER", "INTERMEDIATE", "ADVANCED"
                        ][(i + offset) % 3],
                        "years_experience": Decimal(
                            ["0.5", "1.0", "2.0"][offset % 3]
                        ),
                    },
                )
                record("Student skills", created)

        # Thirty synthetic companies and recruitment contacts.
        company_names = [
            "Vertex Software", "BluePeak Technologies",
            "Crescent Digital Labs", "NexaByte Solutions",
            "Apex Data Systems", "PixelCraft Studios",
            "CoreLink Technologies", "BrightPath Analytics",
            "CloudBridge Systems", "Northstar Innovations",
            "CodeHarbor Technologies", "PrismTech Labs",
            "UrbanStack Solutions", "QuantumEdge Systems",
            "Pioneer Digital", "Silverline Software",
            "InsightWorks Analytics", "Redwood Technologies",
            "StrataCloud Services", "NextWave Systems",
            "LogicSpring Technologies", "DataVista Labs",
            "Evergreen Digital", "PrimeStack Solutions",
            "Orbit Software House", "FusionGrid Technologies",
            "MapleLeaf Analytics", "Ironclad Systems",
            "Skyline Techworks", "Meridian Digital",
        ]
        industries = [
            "Software Development", "Data & Analytics",
            "Cloud Computing", "Financial Technology",
            "Information Technology", "Cybersecurity",
        ]
        cities = ["Lahore", "Islamabad", "Karachi", "Rawalpindi",
                  "Faisalabad", "Multan"]
        sizes = ["1-50", "51-200", "201-1000", "1000+"]

        contact_first = [
            "Sana", "Omar", "Mariam", "Danish", "Aqsa", "Usman",
            "Hiba", "Kamran", "Nadia", "Fahad",
        ]
        contact_last = [
            "Iqbal", "Farooq", "Shah", "Ahmed", "Raza",
            "Malik", "Khan", "Siddiqui", "Javed", "Qureshi",
        ]
        designations = [
            "Talent Acquisition Partner", "Technical Recruiter",
            "HR Business Partner", "Engineering Manager",
            "Recruitment Lead",
        ]

        companies = []
        contacts = []

        for i, name in enumerate(company_names):
            slug = "".join(ch.lower() for ch in name if ch.isalnum())
            email = f"careers@{slug}.example"
            company, created = Company.objects.get_or_create(
                name=name,
                defaults={
                    "industry": industries[i % len(industries)],
                    "company_email": email,
                    "website": f"https://www.{slug}.example",
                    "location": cities[i % len(cities)],
                    "company_size": sizes[i % len(sizes)],
                    "verification_status": "APPROVED",
                },
            )
            if company.company_email != email:
                raise ValueError(f"Company identity conflict: {name}")
            companies.append(company)
            record("Companies", created)

            person = f"{contact_first[i % 10]} {contact_last[(i * 3) % 10]}"
            contact_email = f"{contact_first[i % 10].lower()}.{contact_last[(i * 3) % 10].lower()}@{slug}.example"
            contact, created = CompanyContact.objects.get_or_create(
                company=company,
                email=contact_email,
                defaults={
                    "person_name": person,
                    "designation": designations[i % len(designations)],
                },
            )
            contacts.append(contact)
            record("Company contacts", created)

        # Forty internships across the company catalogue.
        roles = [
            ("Python Backend Intern", "Develop backend services and REST APIs.",
             "FULL_TIME", "HYBRID", 35000, 3.0,
             ["Python", "Django", "SQL", "Git"]),
            ("Frontend Developer Intern", "Build responsive web interfaces.",
             "FULL_TIME", "ONSITE", 30000, 2.8,
             ["React", "JavaScript", "HTML", "CSS"]),
            ("Data Analyst Intern", "Clean datasets and prepare analytical reports.",
             "PART_TIME", "REMOTE", 25000, 2.7,
             ["Python", "SQL", "Data Analysis", "Communication"]),
            ("Machine Learning Intern", "Assist with model development and evaluation.",
             "FULL_TIME", "HYBRID", 42000, 3.3,
             ["Python", "Machine Learning", "Data Analysis"]),
            ("Cloud Engineering Intern", "Support cloud deployment and monitoring.",
             "FULL_TIME", "ONSITE", 38000, 3.0,
             ["Linux", "Docker", "Cloud Computing", "Git"]),
            ("QA Engineering Intern", "Write test cases and validate software releases.",
             "PART_TIME", "HYBRID", 22000, 2.5,
             ["Python", "Problem Solving", "Communication"]),
            ("Database Intern", "Work on relational databases and query optimization.",
             "FULL_TIME", "ONSITE", 36000, 3.0,
             ["SQL", "Oracle Database", "Python"]),
            ("Java Developer Intern", "Implement and test Java application components.",
             "FULL_TIME", "REMOTE", 28000, 2.8,
             ["Java", "Git", "Problem Solving"]),
            ("Cybersecurity Intern", "Assist with security reviews and vulnerability analysis.",
             "PART_TIME", "REMOTE", 32000, 3.2,
             ["Linux", "Cybersecurity", "Python"]),
            ("Software Engineering Intern", "Contribute to design, implementation and testing.",
             "FULL_TIME", "HYBRID", 40000, 3.0,
             ["Python", "Git", "Problem Solving", "Teamwork"]),
        ]

        internships = []
        for i in range(40):
            company_index = i % len(companies)
            role = roles[i % len(roles)]
            title = role[0] if i < 10 else f"{role[0]} - {i + 1:02d}"
            deadline = today + datetime.timedelta(days=25 + (i % 45))
            internship, created = Internship.objects.get_or_create(
                company=companies[company_index],
                title=title,
                defaults={
                    "contact": contacts[company_index],
                    "description": role[1],
                    "internship_type": role[2],
                    "location": companies[company_index].location,
                    "work_mode": role[3],
                    "stipend": Decimal(str(role[4])),
                    "duration_months": 2 + (i % 5),
                    "available_positions": 2 + (i % 4),
                    "minimum_cgpa": Decimal(str(role[5])),
                    "deadline": deadline,
                    "start_date": deadline + datetime.timedelta(days=14),
                    "status": "OPEN",
                },
            )
            if internship.contact.company_id != internship.company_id:
                raise ValueError(f"Invalid recruiter contact: {title}")
            internships.append(internship)
            record("Internships", created)

            for skill_name in role[6]:
                skill = skills[skill_name]
                _, created = InternshipSkill.objects.get_or_create(
                    internship=internship,
                    skill=skill,
                    defaults={
                        "importance_level": "HIGH",
                        "is_mandatory": "Y",
                    },
                )
                record("Internship skills", created)

        # Attach valid sample PDF files to the new candidate profiles.
        source_dir = Path(settings.BASE_DIR) / "fake_resumes"
        destination_dir = Path(settings.MEDIA_ROOT) / "resumes"
        destination_dir.mkdir(parents=True, exist_ok=True)
        source_files = sorted(source_dir.glob("*.pdf"))

        if len(source_files) < 1:
            raise ValueError("No sample PDFs found in fake_resumes.")

        resume_by_student = {}
        for i, student in enumerate(students):
            filename = f"candidate_profile_{student.pk}.pdf"
            destination = destination_dir / filename
            source = source_files[i % len(source_files)]

            if not destination.exists():
                shutil.copy2(source, destination)

            resume, created = Resume.objects.get_or_create(
                student=student,
                title="Candidate CV",
                defaults={"file": f"resumes/{filename}"},
            )
            resume_by_student[student.pk] = resume
            record("Resumes", created)

        # Existing status lookup records are reused.
        statuses = {
            item.name: item for item in ApplicationStatus.objects.all()
        }
        required_statuses = [
            "SUBMITTED", "UNDER_REVIEW", "SHORTLISTED", "INTERVIEWED",
            "OFFERED", "ACCEPTED", "REJECTED", "WITHDRAWN",
        ]
        if any(name not in statuses for name in required_statuses):
            raise ValueError("Application status lookup data is incomplete.")

        # Sixty eligible applications. Oracle enforces minimum CGPA.
        applications = []
        for i in range(60):
            student = students[i % len(students)]
            resume = resume_by_student[student.pk]

            # Find an internship this student qualifies for and has not
            # already applied to. Rotate the search to distribute applications.
            ordered_internships = (
                internships[i % len(internships):]
                + internships[:i % len(internships)]
            )
            internship = next(
                (
                    item for item in ordered_internships
                    if student.cgpa >= item.minimum_cgpa
                    and not Application.objects.filter(
                        student=student, internship=item
                    ).exists()
                ),
                None,
            )

            if internship is None:
                continue

            position = len(applications)
            if position < 30:
                status_name = "ACCEPTED"
            elif position < 45:
                status_name = "OFFERED"
            else:
                status_name = required_statuses[position % len(required_statuses)]
            application, created = Application.objects.get_or_create(
                student=student,
                internship=internship,
                defaults={
                    "resume": resume,
                    "status": statuses[status_name],
                    "cover_letter": (
                        f"I am interested in the {internship.title} opportunity. "
                        "My academic background and practical skills align "
                        "with the role, and I would welcome the opportunity "
                        "to contribute to your team."
                    ),
                },
            )
            if application.resume.student_id != application.student_id:
                raise ValueError("Application resume/student mismatch.")
            if application.student.cgpa < application.internship.minimum_cgpa:
                raise ValueError("Ineligible application detected.")
            applications.append(application)
            record("Applications", created)

            for stage in ["Application received", "Recruitment review"]:
                _, created = ApplicationStatusHistory.objects.get_or_create(
                    application=application,
                    status=application.status,
                    note=stage,
                )
                record("Status history", created)

        if len(applications) < 30:
            raise ValueError(
                f"Only {len(applications)} eligible applications were generated; "
                "at least 30 are required."
            )

        # Thirty interviews on applications at later recruitment stages.
        interview_apps = [
            app for app in applications
            if app.status.name in ("SHORTLISTED", "INTERVIEWED", "OFFERED", "ACCEPTED")
        ][:30]

        for i, application in enumerate(interview_apps):
            interview_date = timezone.now() + datetime.timedelta(days=3 + i)
            _, created = Interview.objects.get_or_create(
                application=application,
                interview_round=1,
                defaults={
                    "interview_date": interview_date,
                    "mode": ["ONLINE", "ONSITE", "PHONE"][i % 3],
                    "interview_location": (
                        "Online meeting" if i % 3 == 0
                        else application.internship.location
                    ),
                    "interviewer_name": (
                        f"{contact_first[i % 10]} {contact_last[i % 10]}"
                    ),
                    "interviewer_email": f"interviewer{i + 1}@recruitment.example",
                    "result": ["PENDING", "PASSED", "FAILED"][i % 3],
                    "feedback": "Evaluation recorded for the recruitment workflow.",
                },
            )
            record("Interviews", created)

        # Offers only for applications whose current status supports an offer.
        offer_apps = [
            app for app in applications
            if app.status.name in ("OFFERED", "ACCEPTED")
        ][:30]

        accepted_offers = []
        for i, application in enumerate(offer_apps):
            accepted = application.status.name == "ACCEPTED"
            offer, created = Offer.objects.get_or_create(
                application=application,
                defaults={
                    "stipend": application.internship.stipend,
                    "offered_duration": application.internship.duration_months,
                    "joining_date": today + datetime.timedelta(days=20 + i),
                    "offer_expiry_date": today + datetime.timedelta(days=10 + i),
                    "status": "ACCEPTED" if accepted else "PENDING",
                    "responded_at": timezone.now() if accepted else None,
                },
            )
            record("Offers", created)
            if offer.status == "ACCEPTED":
                accepted_offers.append(offer)

        # Placements are created only from accepted offers.
        for i, offer in enumerate(accepted_offers[:30]):
            if i % 3 == 0:
                placement_status = "ONGOING"
                start_date = today - datetime.timedelta(days=10)
            else:
                placement_status = "UPCOMING"
                start_date = None

            _, created = Placement.objects.get_or_create(
                offer=offer,
                defaults={
                    "start_date": start_date,
                    "end_date": None,
                    "status": placement_status,
                },
            )
            record("Placements", created)

        if dry_run:
            transaction.set_rollback(True)
            self.stdout.write(self.style.WARNING(
                "DRY RUN: transaction rolled back; no records were retained."
            ))

        self.stdout.write(self.style.SUCCESS("ICMS seed operation finished."))
        for label, count in counts.items():
            self.stdout.write(
                f"{label:22} {count:>4} "
                f"{'would create' if dry_run else 'created'}"
            )
