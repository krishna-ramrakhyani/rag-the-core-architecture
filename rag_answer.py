import os
import psycopg2
from sentence_transformers import SentenceTransformer
from groq import Groq

# ================= CONFIG =================
EMBED_MODEL = "BAAI/bge-large-en-v1.5"
LLM_MODEL = "llama-3.3-70b-versatile"   # or llama-3.1-8b-instant
TOP_K = 5
# =========================================

# ---- EMBEDDING MODEL ----
print("🔹 Loading embedding model...")
embedder = SentenceTransformer(EMBED_MODEL)
print("✅ Embedding model loaded")

# ---- GROQ CLIENT ----
client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

# ---- DB CONNECTION ----
conn = psycopg2.connect(
    dbname="book_rag",
    user="book_user",
    password="abcd123",
    host="localhost",
    port=5432
)
cur = conn.cursor()


def retrieve_chunks(question):
    """Retrieve top-K relevant chunks from PGVector"""
    query_embedding = embedder.encode(
        question,
        normalize_embeddings=True
    ).tolist()

    cur.execute(
        """
        SELECT
            chapter,
            topic,
            page_start,
            page_end,
            content
        FROM books_chunks
        ORDER BY embedding <-> %s::vector
        LIMIT %s;
        """,
        (query_embedding, TOP_K)
    )

    return cur.fetchall()


def build_prompt(question, chunks):
    """Build a strict citation-aware RAG prompt"""

    context_blocks = []

    for i, (chapter, topic, p_start, p_end, content) in enumerate(chunks, start=1):
        context_blocks.append(
            f"[S{i}] Chapter {chapter}, Topic {topic}, pages {p_start}-{p_end}\n"
            f"{content}"
        )

    context_text = "\n\n".join(context_blocks)

    prompt = f"""
You are a physics tutor.

Rules (VERY IMPORTANT):
1. Use ONLY the textbook content provided below.
2. Do NOT use outside knowledge.
3. Every sentence in your answer MUST end with a source tag like [S1], [S2], etc.
4. Do NOT alter or paraphrase the source tags.
5. If the answer is not present in the content, say:
   "I could not find this in the provided textbook material."

Question:
{question}

Textbook Content:
{context_text}

Answer:
""".strip()

    return prompt


def generate_answer(prompt):
    """Generate answer using Groq LLaMA"""
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
        max_tokens=800
    )

    return response.choices[0].message.content.strip()


def print_sources(chunks):
    """Print full source content verbatim"""
    print("\n========== SOURCE CONTENT ==========\n")

    for i, (chapter, topic, p_start, p_end, content) in enumerate(chunks, start=1):
        print(f"[S{i}] Chapter {chapter}, Topic {topic}, pages {p_start}-{p_end}")
        print(content)
        print("-" * 100)


def main():
    question = input("\nAsk a physics question: ").strip()

    print("\n🔍 Retrieving relevant textbook content...")
    chunks = retrieve_chunks(question)

    if not chunks:
        print("❌ No relevant content found.")
        return

    print(f"✅ Retrieved {len(chunks)} chunks")

    # Show sources FIRST (transparent RAG)
    print_sources(chunks)

    prompt = build_prompt(question, chunks)

    print("\n🧠 Generating answer using Groq...")
    answer = generate_answer(prompt)

    print("\n========== ANSWER ==========\n")
    print(answer)

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
