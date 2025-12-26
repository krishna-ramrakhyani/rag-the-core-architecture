import fitz  # PyMuPDF
import re
import os
import json

# ---------- UTILITIES ----------

def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()

def topic_level(num):
    return num.count(".") + 1

def is_chapter_heading(line, chap_id):
    """
    Detects chapter heading like:
    15 Biodiversity, Conservation and Environmental Issues
    """
    return bool(re.match(rf"^\s*{chap_id}\s+[A-Za-z]", line))

# ---------- CHAPTERS ----------

def get_chapters(doc, toc_page_index):
    toc_text = doc[toc_page_index].get_text("text")
    chapters = []

    pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)\s*[-–]\s*(\d+)"
    matches = re.findall(pattern, toc_text)

    if not matches:
        pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)"
        matches = re.findall(pattern, toc_text)

    for m in matches:
        chapters.append({
            "id": int(m[0]),
            "title": m[1].strip(),
            "start_page": int(m[2]),
            "end_page": int(m[3]) if len(m) > 3 else None
        })

    chapters.sort(key=lambda x: x["id"])
    return chapters

# ---------- TOPICS ----------

def extract_topics(pdf_path, toc_page_index):
    doc = fitz.open(pdf_path)
    chapters = get_chapters(doc, toc_page_index)

    first_chap_title = chapters[0]["title"].lower()
    offset = 0
    for i in range(len(doc)):
        if first_chap_title in doc[i].get_text().lower():
            offset = i - chapters[0]["start_page"]
            break

    structure = []

    for chap in chapters:
        print(f"\nChapter {chap['id']}: {chap['title']}")
        topics = []

        p_start = max(0, chap["start_page"] + offset)

        topic_regex = re.compile(
            rf"^\s*({chap['id']}\.\d+(?:\.\d+)*)\s*[:\-]?\s*(.+)$"
        )

        next_chap_id = chap["id"] + 1

        for p in range(p_start, len(doc)):
            lines = doc[p].get_text("text").split("\n")

            for line in lines:
                line = clean_text(line)
                if is_chapter_heading(line, next_chap_id):
                    break

                m = topic_regex.match(line)
                if m:
                    title = m.group(2).strip()
                    title = re.sub(r"\s*:\s*$", "", title)

                    print(f"  topic -> {m.group(1)} {title}")
                    topics.append({
                        "number": m.group(1),
                        "title": title,
                        "page": p
                    })
            else:
                continue
            break

        structure.append({
            "chapter": chap,
            "topics": topics
        })

    return structure

# ---------- CONTENT ----------

def extract_content(doc, current_topic, next_topic):
    blocks = []
    start_p = current_topic["page"]
    end_p = next_topic["page"] if next_topic else start_p + 12
    end_p = min(end_p, len(doc) - 1)

    started = False
    last_page_visited = start_p

    for p in range(start_p, end_p + 1):
        lines = doc[p].get_text("text").split("\n")

        for line in lines:
            line = clean_text(line)
            if not line:
                continue

            if line.startswith(current_topic["number"]):
                started = True
                continue

            if started and next_topic and line.startswith(next_topic["number"]):
                return blocks, p

            if started:
                if any(x.lower() in line.lower() for x in [
                    "fig.", "table", "activity", "do you know",
                    "recall", "exercise"
                ]):
                    continue
                blocks.append(line)

        last_page_visited = p

    return blocks, last_page_visited

# ---------- MAIN ----------

def run():
    pdf_path = input("Enter PDF path: ").strip()
    toc_idx = int(input("Enter TOC page index (0-based): ").strip())
    output_dir = input("Enter output directory: ").strip()

    os.makedirs(output_dir, exist_ok=True)
    doc = fitz.open(pdf_path)

    print("\nAnalyzing structure...")
    structure = extract_topics(pdf_path, toc_idx)

    all_topics = []
    for s in structure:
        for t in s["topics"]:
            t["chapter_info"] = s["chapter"]
            all_topics.append(t)

    print(f"\nFound {len(all_topics)} topics. Extracting content...")

    for i, topic in enumerate(all_topics):
        next_topic = None
        if i + 1 < len(all_topics):
            if all_topics[i + 1]["chapter_info"]["id"] == topic["chapter_info"]["id"]:
                next_topic = all_topics[i + 1]

        content_lines, page_end = extract_content(doc, topic, next_topic)

        content = " ".join(content_lines)
        content = content.replace(". ", ".\n\n").split("\n\n")
        content = [c.strip() for c in content if len(c.strip()) > 20]

        data = {
            "chapter": topic["chapter_info"]["id"],
            "chapter_title": topic["chapter_info"]["title"],
            "topic_number": topic["number"],
            "topic_title": topic["title"],
            "page_start": topic["page"],
            "page_end": page_end,
            "content": content
        }

        fname = f"{topic['number'].replace('.', '_')}.json"
        with open(os.path.join(output_dir, fname), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"\nDone! Files saved to: {output_dir}")

if __name__ == "__main__":
    run()
