from api.app.services.parser.cv_parser import CVParser, _split_sections, _extract_experience, _extract_education, _extract_languages_from_education, _extract_certifications_from_education, _extract_contact

raw_text = """CARLOS MENDOZA RUIZ
Senior Backend Engineer | Infrastructure & Scalability
Ciudad de México | +52 55 9876 5432 | c.mendoza.ruiz_dev@email.com
GitHub: github.com/cmendoza-dev | LinkedIn: linkedin.com/in/cmendoza-dev | Portfolio: cmendoza.tech
RESUMEN PROFESIONAL
Ingeniero de Software con 7 años de experiencia especializado en arquitecturas distribuidas y
microservicios. Experto en optimización de bases de datos de alta disponibilidad y diseño de APIs críticas que
soportan +500k usuarios activos diarios. Enfocado en la automatización de procesos mediante infraestructura
como código (IaC) y orquestación de flujos de datos asíncronos.
EXPERIENCIA PROFESIONAL
Senior Backend Developer (Lead) Enero 2022 – Presente
Fintech Global Solutions | CDMX
• Arquitecté un motor de procesamiento de pagos asíncrono utilizando Go y Kafka, logrando una reducción
del 40% en la latencia de transacciones.
• Lideré la migración de una arquitectura monolítica a microservicios en AWS (EKS), incrementando la
escalabilidad del sistema para soportar un aumento del 300% en el tráfico sin degradación de rendimiento.
• Implementé estrategias de caché distribuida con Redis, reduciendo la carga en la base de datos PostgreSQL
en un 60%.
• Diseñé y supervisé el despliegue de pipelines de CI/CD, reduciendo el tiempo de "time-to-market" de nuevas
funcionalidades en un 25%.
Backend Software Engineer Junio 2018 – Diciembre 2021
E-commerce Dynamic | Remoto
• Optimicé consultas complejas en MongoDB, lo que permitió una mejora del 20% en la velocidad de carga
del catálogo de productos (+2M de SKUs).
• Desarrollé servicios RESTful escalables con Node.js y TypeScript que integraron más de 15 pasarelas de
pago internacionales.
• Automaticé el monitoreo de infraestructura con Prometheus y Grafana, detectando cuellos de botella críticos
en tiempo real.
PROYECTOS DESTACADOS
Open Source Core Contributor - Scalable-Queue-Lib: Biblioteca de manejo de colas de alta prioridad en
Python con 500+ estrellas en GitHub.
Cloud-Native Analytics Engine: Motor de análisis de datos en tiempo real procesando 10GB/hora utilizando
Apache Spark y Airflow.
HABILIDADES TÉCNICAS
Lenguajes:Python, Go, Node.js (TypeScript), SQL. Databases:PostgreSQL, Redis, MongoDB,
Cassandra.
Infra & Ops:Docker, Kubernetes (EKS), AWS, Frameworks:FastAPI, Django, Express.js, Spring
Terraform, Kafka. Boot.
EDUCACIÓN E IDIOMAS
Ingeniería en Computación Graduado en 2018
Instituto Politécnico Nacional
• Inglés: C1 (Avanzado) - Certificación TOEFL iBT 105.
• Japonés: N2 (Competencia Profesional) - JLPT Certified."""

sections = _split_sections(raw_text)
print('SECTIONS:', list(sections.keys()))
exp = _extract_experience(sections.get('experience', ''))
print('EXPERIENCE:')
for e in exp:
    print(f'  {e.role} at {e.company} ({e.start_date} to {e.end_date})')

edu = _extract_education(sections.get('education', ''))
print('EDUCATION:')
for e in edu:
    print(f'  {e.degree} at {e.institution} ({e.end_date})')

lang = _extract_languages_from_education(sections.get('education', ''))
print('LANGUAGES:', lang)

cert = _extract_certifications_from_education(sections.get('education', ''))
print('CERTS:', cert)

contact = _extract_contact(sections.get('header', ''), raw_text)
print('CONTACT:')
print(f'  Name: {contact.name}')
print(f'  Location: {contact.location}')
