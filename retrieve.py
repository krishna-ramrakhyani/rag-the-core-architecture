import psycopg2
from sentence_transformers import SentenceTransformer

# ============== CONFIG ==============
MODEL_NAME = "BAAI/bge-large-en-v1.5"
TOP_K = 5
# ====================================

# ---- MODEL ----
print("🔹 Loading embedding model...")
model = SentenceTransformer(MODEL_NAME)
print("✅ Model loaded")

# ---- DB CONNECTION ----
conn = psycopg2.connect(
    dbname="book_rag",
    user="book_user",
    password="abcd123",
    host="localhost",
    port=5432
)
cur = conn.cursor()


def retrieve(question):
    print(f"\n🔍 Question: {question}")

    # Generate query embedding
    query_embedding = model.encode(
        question,
        normalize_embeddings=True
    ).tolist()

    # IMPORTANT: cast to vector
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


def main():
    question = input("Ask a physics question: ").strip()
    results = retrieve(question)

    print("\n========== TOP RESULTS ==========\n")

    for i, row in enumerate(results, start=1):
        chapter, topic, p_start, p_end, content = row
        print(f"[{i}] Chapter {chapter}, Topic {topic} (pages {p_start}-{p_end})")
        print(content)
        print("-" * 80)


if __name__ == "__main__":
    main()
