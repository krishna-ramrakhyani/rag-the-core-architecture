import os
import json
import psycopg2
from sentence_transformers import SentenceTransformer
from tiktoken import get_encoding
import time

# ================= CONFIG =================
# JSON_DIR is now handled inside main() via user input
MODEL_NAME = "BAAI/bge-large-en-v1.5"
MAX_TOKENS = 6000
OVERLAP = 200
# =========================================

# ---- MODEL ----
print("🔹 Loading embedding model...")
model = SentenceTransformer(MODEL_NAME)
print("✅ Model loaded")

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
print("🔹 Connecting to database...")
conn = psycopg2.connect(
    dbname="book_rag",
    user="book_user",
    password="abcd123",
    host="localhost",
    port=5432
)
cur = conn.cursor()
print("✅ Database connected")


def main():
    # ---- USER INPUT FOR DIRECTORY ----
    json_dir = input("📂 Enter the directory name containing JSON files: ").strip()

    if not os.path.isdir(json_dir):
        print(f"❌ Error: The directory '{json_dir}' does not exist.")
        return

    files = sorted(
        f for f in os.listdir(json_dir) if f.endswith(".json")
    )

    total_files = len(files)
    if total_files == 0:
        print(f"⚠ No JSON files found in '{json_dir}'.")
        return

    print(f"\n📚 Found {total_files} topic files\n")

    start_time = time.time()

    for idx, file in enumerate(files, start=1):
        print(f"\n▶️  [{idx}/{total_files}] Processing file: {file}", flush=True)

        with open(os.path.join(json_dir, file), "r", encoding="utf-8") as f:
            data = json.load(f)

        full_text = "\n".join(data["content"])
        chunks = chunk_text(full_text)

        print(f"   🔹 Topic {data['topic_number']} → {len(chunks)} chunks")

        embeddings = model.encode(
            chunks,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        for i, (chunk, emb) in enumerate(zip(chunks, embeddings), start=1):
            cur.execute("""
                INSERT INTO books_chunks 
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

            if i % 5 == 0 or i == len(chunks):
                print(f"      ✔ Inserted chunk {i}/{len(chunks)}", flush=True)

        conn.commit()
        print(f"   ✅ Finished {file}", flush=True)

    total_time = time.time() - start_time
    print(f"\n🎉 All files processed successfully in {total_time:.1f} seconds")

    cur.close()
    conn.close()
    print("🔒 Database connection closed")


if __name__ == "__main__":
    main()