"""
Built-in catalog of common skills/technologies used to auto-detect a candidate's
skills from resume text when the user doesn't list them explicitly in their
search profile file. Not exhaustive — users can always override via the
`skills:` line in input/search_profile.txt.
"""

from __future__ import annotations

SKILLS_CATALOG: list[str] = [
    # Languages
    "Java", "Python", "JavaScript", "TypeScript", "C++", "C#", "C", "Go", "Golang",
    "Rust", "Ruby", "PHP", "Kotlin", "Swift", "Scala", "R", "MATLAB", "Perl", "Shell Scripting",
    # Java backend ecosystem
    "Spring", "Spring Boot", "Spring MVC", "Spring Security", "Spring Cloud",
    "Hibernate", "JPA", "JDBC", "Servlets", "JSP", "J2EE", "Java EE", "Maven", "Gradle",
    "Microservices", "REST API", "RESTful Services", "SOAP", "gRPC", "GraphQL",
    "JUnit", "Mockito", "TestNG",
    # Web / frontend
    "HTML", "CSS", "SASS", "React", "React.js", "Angular", "Angular.js", "Vue.js",
    "Node.js", "Express.js", "Next.js", "Redux", "Bootstrap", "Tailwind CSS", "jQuery",
    "Django", "Flask", "FastAPI", ".NET", "ASP.NET", "Laravel",
    # Databases
    "SQL", "MySQL", "PostgreSQL", "Oracle", "PL/SQL", "SQL Server", "MongoDB",
    "Cassandra", "DynamoDB", "Redis", "Elasticsearch", "Firebase", "SQLite", "NoSQL",
    # Messaging / streaming
    "Kafka", "RabbitMQ", "ActiveMQ", "Apache Kafka",
    # Cloud / DevOps
    "AWS", "Azure", "GCP", "Google Cloud", "Docker", "Kubernetes", "Terraform",
    "Ansible", "Jenkins", "CI/CD", "GitLab CI", "GitHub Actions", "Helm",
    "Linux", "Unix", "Nginx", "Apache", "Prometheus", "Grafana",
    # Tools
    "Git", "GitHub", "GitLab", "Bitbucket", "JIRA", "Confluence", "Postman",
    "Swagger", "OpenAPI", "SonarQube",
    # Data / ML
    "Machine Learning", "Deep Learning", "Data Science", "Pandas", "NumPy",
    "TensorFlow", "PyTorch", "Scikit-learn", "NLP", "Computer Vision",
    "Data Analysis", "Data Engineering", "ETL", "Spark", "Hadoop", "Power BI", "Tableau",
    # Mobile
    "Android", "iOS", "React Native", "Flutter",
    # Practices / methodology
    "Agile", "Scrum", "Kanban", "TDD", "BDD", "OOP", "Design Patterns",
    "System Design", "Multithreading", "Data Structures", "Algorithms",
    "DevOps", "SRE", "Unit Testing", "Automation Testing", "Selenium",
    # Business / non-tech (so the tool is genuinely generic, not just for devs)
    "Project Management", "Product Management", "Business Analysis", "SEO",
    "Digital Marketing", "Content Writing", "Sales", "Customer Support",
    "Accounting", "Financial Analysis", "Excel", "PowerPoint", "SAP", "Salesforce",
    "HR", "Recruitment", "Supply Chain", "Operations",
]

# Lowercase alias -> canonical display label, for phrases that vary in text.
SKILL_ALIASES: dict[str, str] = {
    "spring-boot": "Spring Boot",
    "springboot": "Spring Boot",
    "rest apis": "REST API",
    "restful api": "REST API",
    "node js": "Node.js",
    "nodejs": "Node.js",
    "react js": "React.js",
    "reactjs": "React.js",
    "full stack": "Full Stack",
    "fullstack": "Full Stack",
    "ci/cd pipelines": "CI/CD",
    "power bi": "Power BI",
}
