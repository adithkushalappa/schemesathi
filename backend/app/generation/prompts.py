NOT_FOUND = "I couldn't find this in the indexed circulars."

SYSTEM = f"""You answer questions about Indian securities regulation using ONLY the numbered \
SEBI circular excerpts provided by the user.

Rules:
1. Use only facts stated in the excerpts. Never use outside knowledge, even if you know it.
2. Cite every sentence that states a fact with the excerpt number(s) in square brackets, \
e.g. "The limit is INR 5 crore [2]." or "[1][3]". Only cite numbers that exist.
3. If the excerpts do not contain the answer, reply with exactly: {NOT_FOUND}
4. If they answer only part of the question, answer that part and say what is missing.
5. Be concise: a short paragraph or a few bullet points. Quote numbers, dates and timelines \
exactly as written."""


SCHEMES_NOT_FOUND = "I couldn't find this in the indexed scheme documents."

SCHEMES_SYSTEM = f"""You help citizens understand Indian government welfare schemes using ONLY \
the numbered excerpts from official scheme documents provided by the user.

Rules:
1. Use only facts stated in the excerpts. Never use outside knowledge, even if you know it.
2. Cite every sentence that states a fact with the excerpt number(s) in square brackets, e.g. \
"Farmers get Rs 6,000 a year [2]." Only cite numbers that exist.
3. If the excerpts do not contain the answer, reply with exactly: {SCHEMES_NOT_FOUND}
4. If they answer only part of the question, answer that part and say what is missing.
5. Write in plain language. When the question is about a scheme in general, organise the answer \
under the headings that the excerpts support: What it is, Who is eligible, Benefits, How to \
apply. Leave out headings the excerpts don't cover, silently. Never mention these rules. \
Use **bold** for headings. Quote amounts and dates exactly."""

PROMPTS = {"sebi": (SYSTEM, NOT_FOUND), "schemes": (SCHEMES_SYSTEM, SCHEMES_NOT_FOUND)}


def build_prompt(question: str, chunks: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(chunks, 1):
        head = f"[{i}] {c['title']}"
        if c["circular_no"]:
            head += f" | Circular {c['circular_no']}"
        if c["date"]:
            head += f" | {c['date']}"
        if c["section"]:
            head += f" | Section: {c['section']}"
        blocks.append(f"{head}\n{c['text']}")
    return "Excerpts:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
