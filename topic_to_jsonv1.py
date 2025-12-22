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

    # Improved pattern to handle different table/list layouts
    # Matches: Number, Title, and Page Range (e.g., 1-17 or 18 to 48)
    pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)\s*[-–]\s*(\d+)"
    
    matches = re.findall(pattern, toc_text)
    
    # If standard range search fails, try searching for just start pages
    if not matches:
        pattern = r"(\d+)\.?\s+([A-Za-z\s,&-]+?)\s+(\d+)(?:\n|$)"
        matches = re.findall(pattern, toc_text)

    for match in matches:
        chap_id = int(match[0])
        title = match[1].strip()
        start = int(match[2])
        
        # Guard against small numbers in titles being misidentified as page numbers
        if len(title) < 3: continue 

        chapters.append({
            "id": chap_id,
            "title": title,
            "start_page": start,
            "end_page": None
        })

    chapters.sort(key=lambda x: x["id"])
    
    # Calculate end pages based on the start of the next chapter
    for i in range(len(chapters)):
        if i + 1 < len(chapters):
            chapters[i]["end_page"] = chapters[i + 1]["start_page"] - 1
        else:
            chapters[i]["end_page"] = len(doc)

    return chapters

# ---------- TOPICS ----------

def extract_topics(pdf_path, toc_page_index):
    doc = fitz.open(pdf_path)
    # Most textbooks have a page offset (PDF Page 1 is not Textbook Page 1)
    # We find the physical page index where Chapter 1 starts to calculate offset
    chapters_data = get_chapters(doc, toc_page_index)
    
    # Find Page Offset: Textbook Page 1 usually maps to some PDF index
    # We look for the page containing "Reproduction in Lower and Higher Plants" or similar
    # For simplicity, we assume the user provides the TOC index, and we find Chap 1
    offset = 0
    for p_idx in range(len(doc)):
        text = doc[p_idx].get_text().lower()
        if chapters_data[0]["title"].lower() in text and "chapter" not in text:
            offset = p_idx - chapters_data[0]["start_page"]
            break
            
    structure = []

    for chap in chapters_data:
        topics = []
        # Adjusting search range with offset
        p_start = max(0, chap['start_page'] + offset)
        p_end = min(len(doc), chap['end_page'] + offset + 1)

        # Regex to find "1.1", "1.1.1", etc.
        topic_regex = re.compile(rf"^\s*({chap['id']}\.\d+(?:\.\d+)*)\s+(.+)$")

        for p in range(p_start, p_end):
            page_text = doc[p].get_text("text")
            for line in page_text.split("\n"):
                line = clean_text(line)
                m = topic_regex.match(line)
                if m:
                    num = m.group(1)
                    title = m.group(2).strip()
                    if len(title.split()) < 15: # Ignore noise
                        topics.append({"number": num, "title": title, "page": p})

        structure.append({"chapter": chap, "topics": topics})
    return structure, offset

def flatten(structure):
    out = []
    for s in structure:
        for t in s["topics"]:
            t["chapter"] = s["chapter"]
            out.append(t)
    return out

# ---------- CONTENT ----------

def extract_between(pdf_path, source, dest, next_topic_in_chap=None):
    doc = fitz.open(pdf_path)
    blocks = []
    started = False
    
    end_page = dest["page"] if dest else source["page"] + 5 # Default limit
    if end_page >= len(doc): end_page = len(doc) - 1

    for p in range(source["page"], end_page + 1):
        lines = doc[p].get_text("text").split("\n")
        for line in lines:
            line = clean_text(line)
            if not line: continue

            if line.startswith(source["number"]):
                started = True
                continue
            
            # Stop if we hit the next topic
            if started and dest and line.startswith(dest["number"]):
                return blocks, p
            
            if started:
                # Basic noise filtering
                if any(x in line for x in ["Fig.", "Do you know", "Table", "Can you recall"]):
                    continue
                blocks.append(line)

    return blocks, end_page

def merge(lines):
    return " ".join(lines).replace(". ", ".\n\n").split("\n\n")

# ---------- MAIN ----------

def run():
    pdf_path = input("Enter PDF file path: ").strip()
    toc_page_index = int(input("Enter TOC page index (0-based): ").strip())
    output_dir = input("Enter output directory name: ").strip()

    if not os.path.exists(pdf_path):
        print("❌ File not found")
        return

    os.makedirs(output_dir, exist_ok=True)
    doc = fitz.open(pdf_path)
    
    structure, offset = extract_topics(pdf_path, toc_page_index)
    topics = flatten(structure)

    for i, src in enumerate(topics):
        dest = topics[i+1] if i+1 < len(topics) else None
        # Ensure we don't bleed into the next chapter if topics end
        if dest and dest["chapter"]["id"] != src["chapter"]["id"]:
            dest = None

        raw, end_p = extract_between(pdf_path, src, dest)
        paras = merge(raw)

        data = {
            "chapter": src["chapter"]["id"],
            "chapter_title": src["chapter"]["title"],
            "topic_number": src["number"],
            "topic_title": src["title"],
            "page_start": src["page"],
            "content": [p for p in paras if len(p) > 20] # Filter short fragments
        }

        filename = f"{output_dir}/{src['number'].replace('.', '_')}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        print(f"✅ Extracted: {src['number']}")

if __name__ == "__main__": run()