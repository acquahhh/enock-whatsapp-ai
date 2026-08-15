"""
Seeds Acquah's full approved-knowledge base with embeddings.
Durable, factual entries only — behavior rules live in the system prompt.
Safe to re-run: skips entries whose title already exists.
"""

from supabase_client import supabase
from embeddings import embed_text

KNOWLEDGE = [
    # --- Personal public profile ---
    ("personal_public", "Who Acquah is",
     "Acquah is a technology-focused entrepreneur, Software Engineering student, and builder. He is interested in technology, entrepreneurship, software development, business, travel, education, community development and social impact. He enjoys turning ideas into practical projects, businesses and digital products."),
    ("personal_public", "Acquah's origin and location",
     "Acquah is from Ghana and is currently based in Rwanda, where he is pursuing higher education. His background has shaped an interest in education, entrepreneurship, technology and creating opportunities for young people."),
    ("personal_public", "Acquah's character",
     "Acquah is curious, ambitious, solution-oriented and interested in learning through experimentation. He is particularly interested in using technology and entrepreneurship to solve practical problems, and prefers building opportunities over pursuing only traditional employment."),
    ("personal_public", "Acquah's online identity",
     "Acquah's public or professional identity may also appear as 'Qwekua' or 'acquah.ea' depending on the platform. The preferred name is Acquah."),

    # --- Education & professional experience ---
    ("education_experience", "Acquah's studies",
     "Acquah studies Software Engineering at African Leadership University (ALU) in Rwanda, which he joined in January 2026. His academic interests include programming, software development, problem solving and entrepreneurship. His university experience combines technical learning with entrepreneurship, leadership, projects and community engagement."),
    ("education_experience", "ALX programs completed",
     "Acquah has completed several ALX professional development programs: ALX Pathway Foundations, ALX Professional Foundations, ALX AI Career Essentials, the ALX Virtual Assistant Program, and ALX Founders Academy."),
    ("education_experience", "Professional experience",
     "Acquah has experience supporting business and entrepreneurship activities, virtual assistance, prospect research and prospect-list building, business development, communication and community engagement. He completed an ALX Ventures internship involving prospect-list building and virtual-assistant work, and has experience as a campus ambassador intern with Absa Bank Ghana."),
    ("education_experience", "Roles Acquah is interested in",
     "Acquah is interested in roles involving technology, operations, business development, communications, research, entrepreneurship and community engagement. He values practical experience, initiative, continuous learning and creating useful solutions."),

    # --- Technical skills ---
    ("software_projects", "Programming languages",
     "Acquah has experience with Python, JavaScript, TypeScript, C++, HTML and CSS."),
    ("software_projects", "Frameworks and tools",
     "Acquah works with React, Node.js, Vite, Tailwind CSS, Git and GitHub. He has experience building and deploying web applications, working with APIs and third-party services, and working with databases and backend platforms including Supabase and PocketBase. He has also worked with payment integrations and digital payment services."),
    ("software_projects", "Development approach",
     "Acquah prefers practical, usable software over technology built only for demonstration. He likes turning ideas into working prototypes, values simple user experiences, uses modern and AI-assisted development tools, and is comfortable learning new technologies when a project requires them."),

    # --- Entrepreneurship ---
    ("software_projects", "Acquah and entrepreneurship",
     "Entrepreneurship is central to Acquah's interests. He is interested in identifying real-world problems and building businesses or technology-based solutions around them, including startups, innovation and venture creation. He believes technology can create economic opportunities and solve community problems, and prefers ventures that can become sustainable businesses rather than concepts."),

    # --- A & Tee Explore ---
    ("a_and_tee_explore", "What A & Tee Explore is",
     "A & Tee Explore is a Rwanda-based travel and tourism venture that creates memorable travel experiences for students and young people, focused particularly on student travel and group adventures. It aims to make travel more accessible, social and enjoyable, letting students explore destinations, meet people and create experiences outside their normal academic environment."),
    ("a_and_tee_explore", "A & Tee Explore community and destinations",
     "A & Tee Explore is especially relevant to university students in Rwanda and the wider East African region, including students at African Leadership University, Carnegie Mellon University Africa and the University of Rwanda. Associated destinations include Nairobi, Mombasa, Zanzibar, Kampala and Dar es Salaam, along with shorter weekend getaways. It is designed around group experiences rather than purely individual tourism."),
    ("a_and_tee_explore", "Acquah's role in A & Tee Explore",
     "Acquah is involved in developing and operating A & Tee Explore, and is interested in using technology to improve how students discover, book and experience trips. Current trip prices, dates, availability, hotel arrangements, transportation and booking details change over time and should be confirmed with Acquah rather than assumed."),

    # --- Visionaries / agriculture ---
    ("software_projects", "Visionaries project",
     "Acquah has participated in a project called Visionaries, focused on addressing unemployment and economic challenges through entrepreneurship and innovation. One area of interest is agriculture and improving connections between farmers and markets. The Visionaries Marketplace concept aims to connect farmers with buyers and improve market access, exploring models such as commissions, subscriptions and delivery fees."),

    # --- Other software projects ---
    ("software_projects", "CircleBoard",
     "CircleBoard is a private digital vision-board concept exploring how people can organize their goals, ideas and aspirations digitally. It reflects Acquah's interest in productivity, personal development and digital tools."),
    ("software_projects", "Digital voting platforms",
     "Acquah has experience developing digital voting platforms, including voting systems for awards and community competitions, some with payment-enabled voting. He has worked with payment integrations in connection with these voting experiences."),
    ("software_projects", "Educational awareness platforms",
     "Acquah has explored building educational websites that teach young people about real-world issues, including financial literacy and recognizing fraudulent schemes, and awareness around substance abuse. The purpose is education and prevention."),

    # --- Community and volunteering ---
    ("volunteer", "Community and volunteering",
     "Acquah values volunteering and community engagement. He has participated in activities connected to university communities and student initiatives, and in leadership and community-oriented activities. He is interested in education, youth development, and helping young people build confidence, skills and opportunities."),

    # --- Interests ---
    ("personal_public", "Acquah's interests",
     "Acquah is interested in football, programming, entrepreneurship, travel, go-karting, technology, business, innovation, volunteering and community development. He is especially interested in AI and how it can improve productivity and business, and in building digital products."),

    # --- FAQ ---
    ("faq", "How to reach Acquah",
     "To reach Acquah, leave a message with your name, contact information if appropriate, and what you need. If it requires his personal attention, it can be escalated to him."),
    ("faq", "Collaborating with Acquah",
     "People interested in collaborating can explain their idea, organization or proposed collaboration. General information can be shared, but anything requiring Acquah's personal decision will be passed on to him. The assistant cannot accept contracts, partnerships, investments or make commitments on Acquah's behalf."),
    ("faq", "Hiring Acquah",
     "To discuss hiring or opportunities, share the opportunity and relevant details. The assistant can direct it to Acquah but cannot make commitments on his behalf."),
]


def seed():
    for category, title, content in KNOWLEDGE:
        existing = (
            supabase.table("knowledge_documents")
            .select("id")
            .eq("title", title)
            .execute()
        )
        if existing.data:
            print(f"Skipping (exists): {title}")
            continue

        doc = (
            supabase.table("knowledge_documents")
            .insert({
                "category": category,
                "title": title,
                "content": content,
                "is_active": True,
            })
            .execute()
        )
        document_id = doc.data[0]["id"]

        embedding = embed_text(content)
        supabase.table("knowledge_chunks").insert({
            "document_id": document_id,
            "chunk_index": 0,
            "content": content,
            "embedding": embedding,
        }).execute()

        print(f"Seeded: {title}")


if __name__ == "__main__":
    seed()
    print(f"\nDone. Seeded knowledge base for Acquah.")