import fitz
import re
import os
import json

# ---------- UTILITIES ----------

def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()

def topic_level(num):
    return num.count(".") + 1

# ---------- CHAPTERS ----------

def get_chapters(doc, toc_page_index):
    toc_text = doc[toc_page_index].get_text("text")
    chapters = []

    # Regex to handle both Physics (list) and Biology (table) formats
    # Matches: Chapter No, Title, and Start-End pages (e.g., 1-17)
    pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)\s*[-–]\s*(\d+)"
    matches = re.findall(pattern, toc_text)
    
    if not matches:
        # Fallback if range is not found (only start page)
        pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)(?:\n|$)"
        matches = re.findall(pattern, toc_text)

    for match in matches:
        chapters.append({
            "id": int(match[0]),
            "title": match[1].strip(),
            "start_page": int(match[2]),
            "end_page": int(match[3]) if len(match) > 3 else None
        })

    chapters.sort(key=lambda x: x["id"])
    
    # Fill in end_page if missing based on next chapter start
    for i in range(len(chapters)):
        if chapters[i]["end_page"] is None:
            if i + 1 < len(chapters):
                chapters[i]["end_page"] = chapters[i+1]["start_page"] - 1
            else:
                chapters[i]["end_page"] = len(doc)
                
    return chapters

# ---------- TOPICS ----------

def extract_topics(pdf_path, toc_page_index):
    doc = fitz.open(pdf_path)
    chapters = get_chapters(doc, toc_page_index)
    
    # Determine Page Offset (PDF Index vs Book Page Number)
    # Biology starts at index ~10, Physics at index ~9
    first_chap_title = chapters[0]["title"].lower()
    offset = 0
    for i in range(len(doc)):
        if first_chap_title in doc[i].get_text().lower():
            offset = i - chapters[0]["start_page"]
            break

    structure = []
    for chap in chapters:
        topics = []
        p_start = max(0, chap['start_page'] + offset)
        p_end = min(len(doc), chap['end_page'] + offset + 1)

        # Regex for "1.1", "1.1.2" etc
        topic_regex = re.compile(rf"^\s*({chap['id']}\.\d+(?:\.\d+)*)\s+(.+)$")

        for p in range(p_start, p_end):
            lines = doc[p].get_text("text").split("\n")
            for line in lines:
                line = clean_text(line)
                m = topic_regex.match(line)
                if m:
                    title = m.group(2).strip()
                    if len(title.split()) < 15: # Filter out long sentences
                        topics.append({
                            "number": m.group(1),
                            "title": title,
                            "page": p
                        })
        
        structure.append({"chapter": chap, "topics": topics})
        
    return structure

# ---------- CONTENT ----------

def extract_content(doc, current_topic, next_topic):
    blocks = []
    start_p = current_topic["page"]
    # If there is a next topic, search until that page, otherwise end of chapter/doc
    end_p = next_topic["page"] if next_topic else start_p + 10 
    if end_p >= len(doc): end_p = len(doc) - 1

    last_page_visited = start_p
    started = False

    for p in range(start_p, end_p + 1):
        lines = doc[p].get_text("text").split("\n")
        for line in lines:
            line = clean_text(line)
            if not line: continue

            if line.startswith(current_topic["number"]):
                started = True
                continue
            
            if started and next_topic and line.startswith(next_topic["number"]):
                return blocks, p # Returns content and the page it stopped on
            
            if started:
                # Filter noise
                if any(x in line for x in ["Fig.", "Table", "Do you know", "recall"]):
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
    
    print("🔍 Analyzing structure...")
    structure = extract_topics(pdf_path, toc_idx)
    
    # Flatten to process topic by topic
    all_topics = []
    for s in structure:
        for t in s["topics"]:
            t["chapter_info"] = s["chapter"]
            all_topics.append(t)

    print(f"📚 Found {len(all_topics)} topics. Extracting...")

    for i, topic in enumerate(all_topics):
        # Determine the next topic to know where to stop
        next_t = None
        if i + 1 < len(all_topics):
            # Only stop at next topic if it's in the same chapter
            if all_topics[i+1]["chapter_info"]["id"] == topic["chapter_info"]["id"]:
                next_t = all_topics[i+1]

        content_lines, page_end = extract_content(doc, topic, next_t)
        
        # Merge lines into paragraphs
        content = " ".join(content_lines).replace(". ", ".\n\n").split("\n\n")
        content = [p.strip() for p in content if len(p.strip()) > 20]

        data = {
            "chapter": topic["chapter_info"]["id"],
            "chapter_title": topic["chapter_info"]["title"],
            "topic_number": topic["number"],
            "topic_title": topic["title"],
            "page_start": topic["page"],
            "page_end": page_end,  # <--- RESTORED
            "content": content
        }

        file_name = f"{topic['number'].replace('.', '_')}.json"
        with open(os.path.join(output_dir, file_name), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"🎉 Done! Files saved to {output_dir}")

if __name__ == "__main__":
    run()