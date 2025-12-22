import os
import json
import psycopg2
from sentence_transformers import SentenceTransformer
from tiktoken import get_encoding

# ================= CONFIG =================
JSON_DIR = "topic_json"
MODEL_NAME = "BAAI/bge-large-en-v1.5"
MAX_TOKENS = 6000
OVERLAP = 200
# =========================================

# ---- MODEL ----
model = SentenceTransformer(MODEL_NAME)

# ---- TOKENIZER ----
enc = get_encoding("cl100k_base")


def chunk_text(text, max_tokens=MAX_TOKENS, overlap=OVERLAP):
    tokens = enc.encode(text)
    chunks = []
    start = 0
    while start < len(tokens):
        end = start + max_tokens
        chunks.append(enc.decode(tokens[start:end]))
        start = end - overlap
    return chunks


# ---- DB CONNECTION ----
conn = psycopg2.connect(
    dbname="book_rag",
    user="book_user",
    password="abcd123",
    host="localhost",
    port=5432
)
cur = conn.cursor()


def main():
    for file in os.listdir(JSON_DIR):
        if not file.endswith(".json"):
            continue

        with open(os.path.join(JSON_DIR, file), "r", encoding="utf-8") as f:
            data = json.load(f)

        full_text = "\n".join(data["content"])
        chunks = chunk_text(full_text)

        embeddings = model.encode(
            chunks,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        for chunk, emb in zip(chunks, embeddings):
            cur.execute("""
                INSERT INTO physics_chunks
                (chapter, topic, page_start, page_end, content, embedding)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                data["chapter"],
                data["topic_number"],
                data["page_start"],
                data["page_end"],
                chunk,
                emb.tolist()
            ))

    conn.commit()
    cur.close()
    conn.close()
    print("✅ Local embeddings stored successfully")


if __name__ == "__main__":
    main()
