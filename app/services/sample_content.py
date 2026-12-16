"""Fictional demonstration data (no real people). Used by the seed command, sample-resume generator and tests."""

RESUMES = {
"aarav_sharma": """Aarav Sharma
aarav.sharma@example.com | +977 9800000001 | Kathmandu, Nepal

Summary
Backend developer with 5 years of experience building REST APIs and data services in Python.

Experience
Senior Python Developer | TechNova Pvt Ltd | Jan 2021 - Present
- Built REST APIs with Flask and FastAPI serving 2M requests a day
- Designed MySQL and PostgreSQL schemas, wrote unit tests with PyTest
- Containerised services with Docker and set up CI/CD pipelines
Python Developer | CodeCraft Solutions | Jun 2019 - Dec 2020
- Developed Django web applications and Celery workers

Education
Master of Computer Application (MCA) - Purbanchal University, 2019
Bachelor of Science in Computer Science - Tribhuvan University, 2016

Skills
Python, Flask, FastAPI, Django, MySQL, PostgreSQL, REST API, Docker, Git, PyTest, Linux

Certifications
AWS Certified Developer - Associate

Languages
English, Nepali, Hindi
""",
"mina_thapa": """Mina Thapa
mina.thapa@example.com | +977 9800000002 | Lalitpur, Nepal

Summary
Junior Python developer who recently completed a master's degree and one internship.

Experience
Python Developer Intern | DataBridge | Mar 2024 - Feb 2025
- Wrote scripts in Python and Pandas to clean customer data
- Built a small Flask dashboard

Education
Master of Computer Application - Purbanchal University, 2024
Bachelor in Information Technology - Pokhara University, 2021

Skills
Python, Flask, Pandas, SQL, Git, HTML, CSS

Languages
English, Nepali
""",
"rohan_karki": """Rohan Karki
rohan.karki@example.com | +977 9800000003 | Pokhara, Nepal

Summary
Front-end focused web developer with 4 years of experience shipping responsive websites.

Experience
Web Developer | PixelWorks | Feb 2021 - Present
- Built responsive interfaces with React, JavaScript, HTML5 and CSS3
- Integrated REST APIs and used Git for version control
- Styled applications with Bootstrap and Tailwind CSS
Junior Web Developer | BrightWeb | Jan 2020 - Jan 2021
- Developed WordPress and jQuery websites

Education
Bachelor of Science in Computer Science - Tribhuvan University, 2019

Skills
JavaScript, React, HTML, CSS, Bootstrap, Tailwind CSS, jQuery, Node.js, Git, Figma

Languages
English, Nepali
""",
"sneha_gurung": """Sneha Gurung
sneha.gurung@example.com | +977 9800000004 | Kathmandu, Nepal

Summary
Data analyst with 3 years of experience turning data into dashboards and insights.

Experience
Data Analyst | InsightLabs | Mar 2022 - Present
- Built Power BI and Tableau dashboards for sales teams
- Wrote SQL queries, cleaned data with Python and Pandas, and ran A/B Testing analyses
- Reported statistical findings to management
Junior Analyst | MarketPulse | Jul 2021 - Feb 2022
- Maintained Excel reports and performed data cleaning

Education
Bachelor of Science in Statistics - Tribhuvan University, 2021

Skills
SQL, Python, Pandas, Power BI, Tableau, Excel, Statistics, Data Visualization

Certifications
Google Data Analytics Certificate

Languages
English, Nepali
""",
"bikash_adhikari": """Bikash Adhikari
bikash.adhikari@example.com | +977 9800000005 | Biratnagar, Nepal

Summary
Java developer with 6 years of experience in enterprise back-end systems.

Experience
Senior Java Developer | FinServe Nepal | Apr 2019 - Present
- Developed microservices with Java, Spring Boot and Hibernate
- Maintained Oracle and MySQL databases, wrote JUnit tests, used Maven and Jenkins
Java Developer | SoftBridge | Jan 2018 - Mar 2019
- Built REST API services and fixed production defects

Education
Bachelor of Engineering in Computer Engineering - Purbanchal University, 2017

Skills
Java, Spring Boot, Hibernate, MySQL, Oracle, JUnit, Maven, Git, REST API, Microservices

Languages
English, Nepali, Maithili
""",
"priya_singh": """Priya Singh
priya.singh@example.com | +977 9800000006 | Kathmandu, Nepal

Summary
UI/UX designer with 4 years of experience designing mobile and web products.

Experience
UI/UX Designer | DesignHive | May 2021 - Present
- Created wireframes and interactive prototypes in Figma and Adobe XD
- Ran user research and usability testing sessions
- Maintained a design system and collaborated with developers
Graphic Designer | CreativeHub | Jan 2020 - Apr 2021
- Produced branding assets with Adobe Photoshop and Adobe Illustrator

Education
Bachelor in Fine Arts - Kathmandu University, 2019

Skills
Figma, Adobe XD, Wireframing, Prototyping, User Research, UI Design, UX Design, Adobe Photoshop, Adobe Illustrator

Languages
English, Nepali, Hindi
""",
"daniel_foster": """Daniel Foster
daniel.foster@example.com | +1 555 010 0007 | Austin, USA

Summary
Digital marketing specialist with 5 years of experience in SEO and paid campaigns.

Experience
Digital Marketing Specialist | GrowthLoop | Feb 2020 - Present
- Led SEO strategy and Google Ads campaigns, managed Google Analytics reporting
- Ran Social Media Marketing and Email Marketing programmes
Marketing Executive | BrandWave | Jan 2019 - Jan 2020
- Wrote content and managed Facebook Ads budgets

Education
Bachelor of Business Administration in Marketing - University of Texas, 2018

Skills
SEO, Google Ads, Google Analytics, Social Media Marketing, Email Marketing, Content Marketing, Copywriting, Facebook Ads

Languages
English, Spanish
""",
"laura_mitchell": """Laura Mitchell
laura.mitchell@example.com | +44 20 7946 0008 | London, UK

Summary
Full-stack developer working with Python, Django and React.

Experience
Full Stack Developer | Northwind Digital | Sep 2022 - Present
- Built Django back-ends and React front-ends, deployed on AWS with Docker
- Wrote REST API endpoints and PostgreSQL queries

Education
Bachelor of Science in Computer Science - University of Leeds, 2022

Skills
Python, Django, React, JavaScript, PostgreSQL, Docker, AWS, REST API, Git, HTML, CSS

Languages
English, French
""",
}

JOBS = [
  {"title": "Python Developer", "department": "Engineering", "company": "Everest Tech", "location": "Kathmandu", "employment_type": "Full-time",
   "salary_range": "NPR 90k-140k", "vacancies": 2,
   "description": """We are hiring a Python Developer to build backend services.

Requirements:
- Strong Python and Flask experience
- Experience with MySQL or PostgreSQL and REST API design
- Bachelor's degree in Computer Science or related field
- At least 3 years of experience

Preferred:
- Docker and CI/CD experience
- Knowledge of PyTest

Responsibilities:
- Design and maintain APIs and data pipelines"""},
  {"title": "Web Developer", "department": "Engineering", "company": "Pixel Studio", "location": "Pokhara", "employment_type": "Full-time", "vacancies": 1,
   "description": """Join our team as a Web Developer creating responsive client websites.

Requirements:
- Proficiency in JavaScript, HTML and CSS
- Experience with React
- Bachelor's degree
- 2 years of experience

Nice to have:
- Bootstrap, Tailwind CSS and Figma"""},
  {"title": "Data Analyst", "department": "Analytics", "company": "InsightWorks", "location": "Kathmandu", "employment_type": "Full-time", "vacancies": 1,
   "description": """We need a Data Analyst to turn data into decisions.

Requirements:
- SQL and Excel
- Experience with Power BI or Tableau
- Bachelor's degree in Statistics, Mathematics or Computer Science
- At least 2 years of experience

Preferred:
- Python and Pandas
- A/B Testing"""},
  {"title": "Java Developer", "department": "Engineering", "company": "FinServe Nepal", "location": "Biratnagar", "employment_type": "Full-time", "vacancies": 2,
   "description": """Java Developer for our banking platform.

Requirements:
- Java and Spring Boot
- Hibernate and MySQL
- Bachelor's degree in Computer Engineering
- At least 4 years of experience

Preferred:
- Microservices, Docker, JUnit"""},
  {"title": "UI/UX Designer", "department": "Design", "company": "DesignHive", "location": "Kathmandu", "employment_type": "Full-time", "vacancies": 1,
   "description": """UI/UX Designer needed for mobile and web products.

Requirements:
- Figma and Wireframing
- Prototyping and User Research
- 3 years of experience

Preferred:
- Adobe XD, Adobe Photoshop"""},
  {"title": "Digital Marketing Specialist", "department": "Marketing", "company": "GrowthLoop", "location": "Remote", "employment_type": "Remote", "vacancies": 1,
   "description": """Digital Marketing Specialist to drive online growth.

Requirements:
- SEO and Google Analytics
- Google Ads campaign experience
- Bachelor's degree in Marketing or Business
- At least 3 years of experience

Preferred:
- Email Marketing, Social Media Marketing, Content Marketing"""},
]

# Reviewer-defined relevance labels for demonstration only (job title -> candidate keys judged relevant).
RELEVANCE = {
  "Python Developer": ["aarav_sharma", "mina_thapa", "laura_mitchell"],
  "Web Developer": ["rohan_karki", "laura_mitchell"],
  "Data Analyst": ["sneha_gurung"],
  "Java Developer": ["bikash_adhikari"],
  "UI/UX Designer": ["priya_singh"],
  "Digital Marketing Specialist": ["daniel_foster"],
}
