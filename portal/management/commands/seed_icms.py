import datetime
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from portal.models import (
    Company, CompanyContact, Department, Internship, InternshipSkill,
    Program, Skill, Student, StudentSkill,
)


class Command(BaseCommand):
    help = "Seed realistic, repeatable ICMS demonstration data."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        today = datetime.date.today()
        counts = {}

        def record(label, created):
            counts[label] = counts.get(label, 0) + int(created)

        # Academic structure: reuse existing university departments.
        # Never create or modify departments during demo-data seeding.
        departments = {}
        for name, code in [
            ("Computer Science", "CS"),
            ("Software Engineering", "SE"),
            ("Data Science", "DS"),
        ]:
            try:
                obj = Department.objects.get(department_name=name)
            except Department.DoesNotExist:
                raise ValueError(
                    f"Required department '{name}' does not exist. "
                    "Create or approve it through the normal admin workflow."
                )

            if obj.verification_status != "APPROVED":
                raise ValueError(
                    f"Department '{name}' is not approved; refusing to seed."
                )

            departments[code] = obj

        programs = {}
        for name, code, dept in [
            ("BS Computer Science", "BSCS_DEMO", "CS"),
            ("BS Software Engineering", "BSSE_DEMO", "SE"),
            ("BS Data Science", "BSDS_DEMO", "DS"),
        ]:
            obj = Program.objects.filter(
                department=departments[dept],
                program_name=name,
            ).first()

            if obj is None:
                if Program.objects.filter(program_code=code).exists():
                    raise ValueError(
                        f"Program code '{code}' is already assigned to another program."
                    )

                obj = Program.objects.create(
                    department=departments[dept],
                    program_name=name,
                    program_code=code,
                    degree_level="BACHELORS",
                    duration_years=Decimal("4.0"),
                )
                created = True
            else:
                created = False

            programs[code.replace("_DEMO", "")] = obj
            record("Programs", created)

        # Reusable skills
        skill_data = [
            ("Python", "TECHNICAL"), ("Java", "TECHNICAL"),
            ("C++", "TECHNICAL"), ("Django", "TECHNICAL"),
            ("React", "TECHNICAL"), ("SQL", "TECHNICAL"),
            ("Oracle Database", "TOOL"), ("Git", "TOOL"),
            ("Linux", "TOOL"), ("Machine Learning", "DOMAIN"),
            ("Communication", "SOFT"), ("Problem Solving", "SOFT"),
        ]
        skills = {}
        for name, category in skill_data:
            obj, created = Skill.objects.get_or_create(
                name=name,
                defaults={"skill_category": category},
            )
            skills[name] = obj
            record("Skills", created)

        # Demo student profiles. No login accounts or credentials are created.
        student_data = [
            ("ICMS-DEMO-001", "Ayesha", "Khan", "ayesha.khan.demo@icms.example", "BSCS", "3.72"),
            ("ICMS-DEMO-002", "Hamza", "Ali", "hamza.ali.demo@icms.example", "BSCS", "3.48"),
            ("ICMS-DEMO-003", "Zara", "Ahmed", "zara.ahmed.demo@icms.example", "BSSE", "3.86"),
            ("ICMS-DEMO-004", "Usman", "Raza", "usman.raza.demo@icms.example", "BSSE", "3.31"),
            ("ICMS-DEMO-005", "Hira", "Malik", "hira.malik.demo@icms.example", "BSDS", "3.91"),
            ("ICMS-DEMO-006", "Bilal", "Sheikh", "bilal.sheikh.demo@icms.example", "BSDS", "3.59"),
        ]
        students = []
        for roll, first, last, email, program, cgpa in student_data:
            obj, created = Student.objects.get_or_create(
                roll_no=roll,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "name": f"{first} {last}",
                    "email": email,
                    "program": programs[program],
                    "current_semester": 4,
                    "cgpa": Decimal(cgpa),
                    "enrollment_year": 2025,
                    "graduation_year": 2029,
                },
            )
            if obj.email != email or obj.program_id != programs[program].pk:
                raise ValueError(f"Student identity conflict: {roll}")
            students.append(obj)
            record("Students", created)

        student_skill_map = {
            0: ["Python", "SQL", "Git", "Communication"],
            1: ["C++", "Java", "Problem Solving"],
            2: ["Python", "Django", "React", "Git"],
            3: ["Java", "SQL", "Linux"],
            4: ["Python", "Machine Learning", "SQL", "Problem Solving"],
            5: ["Python", "Oracle Database", "Linux"],
        }
        for index, names in student_skill_map.items():
            for name in names:
                _, created = StudentSkill.objects.get_or_create(
                    student=students[index],
                    skill=skills[name],
                    defaults={
                        "proficiency": "INTERMEDIATE",
                        "years_experience": Decimal("1.0"),
                    },
                )
                record("Student skills", created)

        # Verified demo companies
        company_data = [
            ("TechNova Solutions", "Software Development", "careers@technova.example", "Lahore", "51-200"),
            ("DataForge Analytics", "Data & Analytics", "talent@dataforge.example", "Lahore", "1-50"),
            ("CloudAxis Systems", "Cloud Computing", "hr@cloudaxis.example", "Islamabad", "201-1000"),
            ("NexGen Digital", "Information Technology", "jobs@nexgen.example", "Karachi", "51-200"),
        ]
        companies = []
        for name, industry, email, location, size in company_data:
            obj, created = Company.objects.get_or_create(
                name=name,
                defaults={
                    "industry": industry,
                    "company_email": email,
                    "location": location,
                    "company_size": size,
                    "verification_status": "APPROVED",
                    "website": f"https://www.{name.lower().replace(' ', '')}.example",
                },
            )
            if obj.company_email != email:
                raise ValueError(f"Company identity conflict: {name}")
            companies.append(obj)
            record("Companies", created)

        contact_data = [
            ("Sana Iqbal", "Talent Acquisition"),
            ("Omar Farooq", "Engineering Manager"),
            ("Mariam Shah", "Recruitment Lead"),
            ("Danish Ahmed", "Technical Recruiter"),
        ]
        contacts = []
        for index, company in enumerate(companies):
            person, designation = contact_data[index]
            contact, created = CompanyContact.objects.get_or_create(
                company=company,
                email=f"recruitment{index + 1}@{company.name.lower().replace(' ', '')}.example",
                defaults={
                    "person_name": person,
                    "designation": designation,
                },
            )
            contacts.append(contact)
            record("Company contacts", created)

        # Internship catalogue
        internship_data = [
            ("Python Backend Intern", "Build REST APIs and contribute to Django services.", "FULL_TIME", "HYBRID", "35000", "3.00", 3, ["Python", "Django", "SQL", "Git"]),
            ("Frontend Engineering Intern", "Develop accessible interfaces and reusable React components.", "FULL_TIME", "ONSITE", "30000", "2.80", 3, ["React", "JavaScript", "Git"]),
            ("Data Analytics Intern", "Prepare datasets, build dashboards and communicate insights.", "PART_TIME", "REMOTE", "25000", "3.00", 4, ["Python", "SQL", "Communication"]),
            ("Machine Learning Intern", "Prototype and evaluate applied machine learning models.", "FULL_TIME", "HYBRID", "40000", "3.30", 3, ["Python", "Machine Learning", "SQL"]),
            ("Cloud Operations Intern", "Assist with Linux systems, deployment and cloud monitoring.", "FULL_TIME", "ONSITE", "32000", "2.75", 3, ["Linux", "Git", "Problem Solving"]),
            ("Software QA Intern", "Create test cases and support reliable software releases.", "PART_TIME", "HYBRID", "22000", "2.70", 3, ["Python", "Communication", "Problem Solving"]),
            ("Database Engineering Intern", "Work with relational schemas, SQL and database optimization.", "FULL_TIME", "ONSITE", "36000", "3.10", 4, ["SQL", "Oracle Database", "Python"]),
            ("Junior Java Developer Intern", "Build and test backend components in Java.", "FULL_TIME", "REMOTE", "28000", "2.80", 3, ["Java", "Git", "Problem Solving"]),
        ]

        for index, data in enumerate(internship_data):
            title, description, kind, mode, stipend, cgpa, duration, required = data
            company_index = index % len(companies)
            deadline = today + datetime.timedelta(days=30 + index)

            internship, created = Internship.objects.get_or_create(
                company=companies[company_index],
                title=title,
                defaults={
                    "contact": contacts[company_index],
                    "description": description,
                    "internship_type": kind,
                    "location": companies[company_index].location,
                    "work_mode": mode,
                    "stipend": Decimal(stipend),
                    "duration_months": duration,
                    "available_positions": 3,
                    "minimum_cgpa": Decimal(cgpa),
                    "deadline": deadline,
                    "start_date": deadline + datetime.timedelta(days=14),
                    "status": "OPEN",
                },
            )
            if internship.contact.company_id != internship.company_id:
                raise ValueError(f"Cross-company contact on internship: {title}")
            record("Internships", created)

            for skill_name in required:
                skill, skill_created = Skill.objects.get_or_create(
                    name=skill_name,
                    defaults={"skill_category": "TECHNICAL"},
                )
                skills[skill_name] = skill
                if skill_created:
                    record("Skills", True)

                _, link_created = InternshipSkill.objects.get_or_create(
                    internship=internship,
                    skill=skill,
                    defaults={
                        "importance_level": "HIGH",
                        "is_mandatory": "Y",
                    },
                )
                record("Internship skills", link_created)

        if dry_run:
            transaction.set_rollback(True)
            self.stdout.write(self.style.WARNING(
                "DRY RUN: transaction rolled back; no records were retained."
            ))

        self.stdout.write(self.style.SUCCESS("ICMS seed operation finished."))
        for label, count in counts.items():
            self.stdout.write(f"{label:22} {count:>4} {'would create' if dry_run else 'created'}")
