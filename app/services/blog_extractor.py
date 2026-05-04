from typing import List


def chunk_blog_data(data: dict, max_words_per_chunk: int = 300) -> List[str]:
    """
    Input:
        {
            "title": "AI is everything",
            "content": "long blog content..."
        }

    Output:
        [
            "Title: AI is everything",
            "chunk 1...",
            "chunk 2...",
            ...
        ]
    """

    title = data.get("title", "").strip()
    content = data.get("content", "").strip()

    if not title or not content:
        raise ValueError("Both 'title' and 'content' are required")

    # Clean content
    cleaned_content = _clean_text(content)

    # Chunk content
    content_chunks = _chunk_text(cleaned_content, max_words_per_chunk)

    # Final output (title first)
    result = [f"Title: {title}"] + content_chunks

    return result


def _clean_text(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _chunk_text(text: str, max_words: int) -> List[str]:
    words = text.split()
    return [
        " ".join(words[i:i + max_words])
        for i in range(0, len(words), max_words)
    ]