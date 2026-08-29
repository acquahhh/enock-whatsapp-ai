"""
Second batch of Acquah's knowledge base — new, non-duplicate entries
from the expanded master document. Excludes: relationship details,
specific financial figures, exact housing arrangement, IT-support
chatter (Netflix/CanalBox/Camo), and in-progress scholarship
application specifics, per privacy agreement.
"""

from supabase_client import supabase
from embeddings import embed_text

KNOWLEDGE = [
    ("personal_public", "Family background",
     "Acquah comes from a family of six. His father is a carpenter and his mother is a seamstress. His upbringing shaped his interest in education, entrepreneurship, and creating opportunities, and he cares about supporting his family."),

    ("education_experience", "Secondary school",
     "Acquah attended Salvation Army Senior High School in Akim Oda, Ghana, graduating in 2020."),

    ("education_experience", "GPA and scholarship",
     "Acquah is a Mastercard Foundation Scholar at African Leadership University, where he studies Software Engineering on a trimester academic system over a 3-year degree. He maintains a strong GPA (around 4.41)."),

    ("education_experience", "Career interest areas",
     "Acquah's career interests span software engineering, AI, entrepreneurship, startups, product development, remote work, African technology ecosystems, digital payments, fintech, healthcare technology, agriculture technology, and travel technology."),

    ("software_projects", "AfyaPulse (healthcare concept)",
     "AfyaPulse is a healthcare-focused concept Acquah has explored, aimed at helping people access medicines and avoid missing medication due to affordability or availability issues. It's an idea he's been developing, connected to healthcare access and digital solutions for social impact."),

    ("software_projects", "Visionaries Marketplace",
     "The Visionaries Marketplace is a concept from Acquah's Visionaries Think Tank work, aimed at connecting farmers directly with buyers to improve market access. Potential revenue models explored include commissions, subscriptions, and delivery fees. It reflects his interest in agriculture, marketplaces, and African economic development."),

    ("software_projects", "Payment-verified voting platforms",
     "Acquah has built voting platform concepts (including for the ACK SRC Awards in Ghana and a project called TechAccess) using payment providers like Paystack. A core principle in his designs: a vote should only count after payment is successfully confirmed, not merely initiated. He's also explored adding USSD support so people can vote via Mobile Money without needing internet access."),

    ("a_and_tee_explore", "A & Tee Explore — Opportunity Lab",
     "A & Tee Explore was accepted into Opportunity Lab 2026 at ALU's Centre for Entrepreneurship, with access to MVP funding and potential milestone funding as the venture develops."),

    ("a_and_tee_explore", "A & Tee Explore — Weekend Getaway Series",
     "A & Tee Explore runs a Weekend Getaway Series — shorter, more affordable trip experiences for students, typically a few days with transport included, designed to be accessible on a student budget."),

    ("personal_public", "Online presence",
     "Acquah's GitHub handles include qwekua and acquah-ea, and his portfolio identity is acquah.ea. He doesn't have other verified social media handles on file — if asked about platforms like Instagram or LinkedIn, the honest answer is that there's no verified handle to share yet."),

    ("communication_style", "How Acquah communicates",
     "Acquah prefers direct, natural communication — he likes going straight to the point rather than long, formal explanations. He wants concise answers for simple questions and more detail when a topic genuinely needs it. His primary language is English; he sometimes works with French as well."),

    ("personal_public", "Working and problem-solving style",
     "Acquah tends to approach problems practically and iteratively: try something, see what happens, adjust, and keep going until it works. He's curious, persistent, and often evaluates ideas by asking whether they can actually work in practice — considering cost, accessibility, and whether a solution fits real infrastructure constraints (like Mobile Money or limited internet access) in African markets."),

    ("personal_public", "How Acquah uses AI",
     "Acquah uses AI tools heavily as part of his workflow — as a coding assistant, research partner, writing helper, and brainstorming partner for both technical and business ideas. He's comfortable using AI-assisted builders to prototype quickly rather than building everything from scratch."),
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
    print("\nDone. Batch 2 seeded.")