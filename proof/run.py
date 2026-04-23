#!/usr/bin/env python3
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import time
import urllib.request
import urllib.error
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-']+")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
ENTITY_LINE_RE = re.compile(r"^Entity:\s*(.+)$", re.IGNORECASE)
SUMMARY_LINE_RE = re.compile(r"^Summary:\s*(.+)$", re.IGNORECASE)

BENCHMARK_MODE = "whole-pipeline-comparison"
FREEZE_FILENAME = "publication_freeze.json"
DEFAULT_CONTEXT_LIMIT = 4096
DEFAULT_TIMEOUT_SECONDS = 120
WARMUP_PROMPT = "Reply with only OK."
AUDIT_SAMPLE_COUNT = 12
TEMPLE_CONFIG_PATH = Path.home() / ".temple" / "config.json"
TEMPLE_PROVIDER_KEYS_PATH = Path.home() / ".temple" / "provider_keys.json"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_OPENAI_KEY_PATH = Path(__file__).resolve().parent.parent / "key.txt"
XAI_DEFAULT_BASE_URL = "https://api.x.ai/v1/chat/completions"
DEFAULT_XAI_KEY_PATH = Path(__file__).resolve().parent.parent / "key.txt"
ANTHROPIC_DEFAULT_BASE_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_ANTHROPIC_KEY_PATH = Path(__file__).resolve().parent.parent / "key.txt"


@dataclass
class Question:
    question_id: str
    prompt: str
    answer: str
    evidence: List[str]


@dataclass
class Document:
    document_id: str
    title: str
    text: str


@dataclass
class Corpus:
    corpus_id: str
    title: str
    description: str
    documents: List[Document]
    questions: List[Question]


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    section_title: str
    order: int
    text: str
    entities: List[str]
    summary: str
    neighbors: List[str] = field(default_factory=list)


@dataclass
class RetrievalIndex:
    chunks: List[Chunk]
    vectors: Dict[str, Dict[str, float]]
    idf: Dict[str, float]
    entity_map: Dict[str, List[str]]
    chunk_by_id: Dict[str, Chunk]


def load_corpus(path: Path) -> Corpus:
    data = json.loads(path.read_text(encoding="utf-8"))
    documents = [
        Document(document_id=item["id"], title=item["title"], text=item["text"])
        for item in data["documents"]
    ]
    questions = [
        Question(
            question_id=item["id"],
            prompt=item["prompt"],
            answer=item["answer"],
            evidence=item["evidence"],
        )
        for item in data["questions"]
    ]
    return Corpus(
        corpus_id=data["id"],
        title=data["title"],
        description=data["description"],
        documents=documents,
        questions=questions,
    )


def normalize_whitespace(value: str) -> str:
    return " ".join(value.replace("\u2019", "'").split())


def normalize_answer(value: str) -> str:
    return normalize_whitespace(value).strip().strip('"').strip("'")


def tokenize(text: str) -> List[str]:
    return [token.lower() for token in TOKEN_RE.findall(text)]


def split_sections(document: Document) -> List[Tuple[str, str]]:
    sections: List[Tuple[str, List[str]]] = []
    current_title = document.title
    current_lines: List[str] = []

    for raw_line in document.text.splitlines():
        heading_match = HEADING_RE.match(raw_line)
        if heading_match:
            if current_lines:
                sections.append((current_title, current_lines))
            current_title = heading_match.group(1).strip()
            current_lines = []
        else:
            current_lines.append(raw_line)

    if current_lines:
        sections.append((current_title, current_lines))

    if not sections:
        return [(document.title, document.text)]

    return [(title, "\n".join(lines).strip()) for title, lines in sections if "\n".join(lines).strip()]


def chunk_words(text: str, chunk_size: int, overlap: int) -> List[str]:
    words = text.split()
    if not words:
        return []

    chunks: List[str] = []
    step = max(1, chunk_size - overlap)
    for start in range(0, len(words), step):
        slice_words = words[start:start + chunk_size]
        if not slice_words:
            continue
        chunks.append(" ".join(slice_words))
        if start + chunk_size >= len(words):
            break
    return chunks


def extract_entities(text: str) -> List[str]:
    entities: List[str] = []
    for line in text.splitlines():
        entity_match = ENTITY_LINE_RE.match(line.strip())
        if entity_match:
            entities.extend([part.strip() for part in entity_match.group(1).split(",") if part.strip()])

    entities.extend(re.findall(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b", text))
    entities.extend(re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b", text))

    seen = set()
    deduped = []
    for entity in entities:
        if entity not in seen:
            deduped.append(entity)
            seen.add(entity)
    return deduped[:12]


def extract_summary(text: str) -> str:
    for line in text.splitlines():
        summary_match = SUMMARY_LINE_RE.match(line.strip())
        if summary_match:
            return summary_match.group(1).strip()

    sentences = re.split(r"(?<=[.!?])\s+", normalize_whitespace(text))
    return sentences[0][:180] if sentences and sentences[0] else normalize_whitespace(text)[:180]


def strip_metadata_lines(text: str) -> str:
    kept = []
    for line in text.splitlines():
        if SUMMARY_LINE_RE.match(line.strip()) or ENTITY_LINE_RE.match(line.strip()):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def build_baseline_chunks(corpus: Corpus) -> List[Chunk]:
    chunks: List[Chunk] = []
    for document in corpus.documents:
        cleaned_text = strip_metadata_lines(document.text)
        pieces = chunk_words(cleaned_text, chunk_size=26, overlap=0)
        for order, piece in enumerate(pieces):
            chunk_id = f"{document.document_id}::flat::{order}"
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    doc_id=document.document_id,
                    doc_title=document.title,
                    section_title="flat",
                    order=order,
                    text=piece,
                    entities=extract_entities(piece),
                    summary=extract_summary(piece),
                )
            )
    return chunks


def build_temple_chunks(corpus: Corpus) -> List[Chunk]:
    chunks: List[Chunk] = []
    for document in corpus.documents:
        chunk_lookup: List[Chunk] = []
        for section_index, (section_title, section_text) in enumerate(split_sections(document)):
            cleaned_text = strip_metadata_lines(section_text)
            pieces = chunk_words(cleaned_text, chunk_size=42, overlap=8)
            if not pieces:
                continue

            for piece_index, piece in enumerate(pieces):
                order = len(chunk_lookup)
                chunk_id = f"{document.document_id}::section::{section_index}::{piece_index}"
                chunk = Chunk(
                    chunk_id=chunk_id,
                    doc_id=document.document_id,
                    doc_title=document.title,
                    section_title=section_title,
                    order=order,
                    text=piece,
                    entities=extract_entities(section_text),
                    summary=extract_summary(section_text),
                )
                chunk_lookup.append(chunk)
                chunks.append(chunk)

        for index, chunk in enumerate(chunk_lookup):
            neighbors: List[str] = []
            if index > 0:
                neighbors.append(chunk_lookup[index - 1].chunk_id)
            if index + 1 < len(chunk_lookup):
                neighbors.append(chunk_lookup[index + 1].chunk_id)
            chunk.neighbors = neighbors

    return chunks


def compute_tfidf(chunks: Sequence[Chunk]) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    document_frequency: Counter = Counter()
    chunk_term_counts: Dict[str, Counter] = {}

    for chunk in chunks:
        counts = Counter(tokenize(chunk.text))
        chunk_term_counts[chunk.chunk_id] = counts
        for token in counts:
            document_frequency[token] += 1

    total_docs = max(1, len(chunks))
    idf = {
        token: math.log((1 + total_docs) / (1 + df)) + 1.0
        for token, df in document_frequency.items()
    }

    vectors: Dict[str, Dict[str, float]] = {}
    for chunk_id, counts in chunk_term_counts.items():
        total_terms = sum(counts.values()) or 1
        vectors[chunk_id] = {
            token: (count / total_terms) * idf[token]
            for token, count in counts.items()
        }

    return vectors, idf


def build_index(chunks: Sequence[Chunk]) -> RetrievalIndex:
    vectors, idf = compute_tfidf(chunks)
    entity_map: Dict[str, List[str]] = defaultdict(list)
    chunk_by_id = {chunk.chunk_id: chunk for chunk in chunks}

    for chunk in chunks:
        for entity in chunk.entities:
            entity_map[entity.lower()].append(chunk.chunk_id)

    return RetrievalIndex(
        chunks=list(chunks),
        vectors=vectors,
        idf=idf,
        entity_map=dict(entity_map),
        chunk_by_id=chunk_by_id,
    )


def query_vector(question: str, idf: Dict[str, float]) -> Dict[str, float]:
    counts = Counter(tokenize(question))
    total_terms = sum(counts.values()) or 1
    return {
        token: (count / total_terms) * idf.get(token, math.log(2.0))
        for token, count in counts.items()
    }


def cosine_similarity(left: Dict[str, float], right: Dict[str, float]) -> float:
    if not left or not right:
        return 0.0

    shared = set(left).intersection(right)
    numerator = sum(left[token] * right[token] for token in shared)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return numerator / (left_norm * right_norm)


def baseline_retrieve(index: RetrievalIndex, question: str, attempt: int) -> List[Chunk]:
    top_k = 2 + (attempt * 2)
    q_vec = query_vector(question, index.idf)
    ranked = sorted(
        index.chunks,
        key=lambda chunk: cosine_similarity(q_vec, index.vectors.get(chunk.chunk_id, {})),
        reverse=True,
    )
    return ranked[:top_k]


def temple_retrieve(index: RetrievalIndex, question: str, attempt: int) -> List[Chunk]:
    seed_count = 2 + attempt
    q_vec = query_vector(question, index.idf)
    ranked = sorted(
        index.chunks,
        key=lambda chunk: cosine_similarity(q_vec, index.vectors.get(chunk.chunk_id, {})),
        reverse=True,
    )
    selected: Dict[str, Tuple[float, Chunk]] = {}

    for rank, chunk in enumerate(ranked[:seed_count]):
        score = cosine_similarity(q_vec, index.vectors.get(chunk.chunk_id, {})) + (0.1 / (rank + 1))
        selected[chunk.chunk_id] = (score, chunk)

    important_entities = extract_entities(question)
    for entity in important_entities:
        for chunk_id in index.entity_map.get(entity.lower(), []):
            chunk = index.chunk_by_id[chunk_id]
            base_score = cosine_similarity(q_vec, index.vectors.get(chunk.chunk_id, {})) + 0.08
            prior = selected.get(chunk_id)
            if prior is None or base_score > prior[0]:
                selected[chunk_id] = (base_score, chunk)

    for _, chunk in list(selected.values()):
        for neighbor_id in chunk.neighbors:
            neighbor = index.chunk_by_id[neighbor_id]
            base_score = cosine_similarity(q_vec, index.vectors.get(neighbor.chunk_id, {})) + 0.05
            prior = selected.get(neighbor_id)
            if prior is None or base_score > prior[0]:
                selected[neighbor_id] = (base_score, neighbor)

    ordered = sorted(selected.values(), key=lambda item: item[0], reverse=True)
    max_chunks = 2 + attempt
    return [chunk for _, chunk in ordered[:max_chunks]]


def format_context(chunks: Sequence[Chunk], include_summary: bool) -> str:
    parts = []
    for chunk in chunks:
        header = f"[{chunk.doc_id} | {chunk.doc_title} | {chunk.section_title}]"
        body = chunk.text
        if include_summary and chunk.summary:
            body = f"Section summary: {chunk.summary}\n{body}"
        parts.append(f"{header}\n{body}")
    return "\n\n".join(parts)


def call_ollama(model: str, prompt: str, context_limit: int, timeout_seconds: int) -> str:
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0,
                "num_ctx": context_limit,
            },
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        data = json.load(response)
    return data.get("response", "")


def resolve_provider_api_key(backend: str, key_file: str | None) -> str:
    if backend == "openai":
        env_name = "OPENAI_API_KEY"
        default_path = DEFAULT_OPENAI_KEY_PATH
    elif backend == "xai":
        env_name = "XAI_API_KEY"
        default_path = DEFAULT_XAI_KEY_PATH
    elif backend == "anthropic":
        env_name = "ANTHROPIC_API_KEY"
        default_path = DEFAULT_ANTHROPIC_KEY_PATH
    else:
        raise SystemExit(f"unsupported backend for API key resolution: {backend}")

    env_value = os.environ.get(env_name, "").strip()
    if env_value:
        return env_value

    if TEMPLE_PROVIDER_KEYS_PATH.exists():
        try:
            stored = json.loads(TEMPLE_PROVIDER_KEYS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            stored = {}
        if isinstance(stored, dict):
            stored_value = stored.get(backend)
            if isinstance(stored_value, str) and stored_value.strip():
                return stored_value.strip()

    candidate = Path(key_file).expanduser() if key_file else default_path
    if candidate.exists():
        value = candidate.read_text(encoding="utf-8").strip()
        if value:
            return value

    raise SystemExit(
        f"{backend} backend selected but no API key was found. "
        f"Set {env_name}, run `temple --configure-providers`, or provide the matching key file flag."
    )


def extract_openai_response_text(data: Dict[str, object]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""

    collected: List[str] = []
    for block in content:
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            collected.append(block["text"])
    return "".join(collected)


def call_openai_compatible_chat_completions(
    provider_name: str,
    model: str,
    prompt: str,
    timeout_seconds: int,
    api_key: str,
    base_url: str,
) -> str:
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            "temperature": 0,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        base_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    last_error: str | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            last_error = f"{provider_name} request failed with HTTP {exc.code}: {detail}"
            if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc
        except urllib.error.URLError as exc:
            last_error = f"{provider_name} request failed: {exc}"
            if attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc
    else:
        raise SystemExit(last_error or f"{provider_name} request failed")

    text = extract_openai_response_text(data)
    if text.strip():
        return text

    error = data.get("error")
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        raise SystemExit(f"{provider_name} request failed: {error['message']}")

    raise SystemExit(f"{provider_name} request failed: response did not contain output text")


def extract_anthropic_response_text(data: Dict[str, object]) -> str:
    content = data.get("content")
    if not isinstance(content, list):
        return ""

    collected: List[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            collected.append(block["text"])
    return "".join(collected)


def call_anthropic_messages(
    model: str,
    prompt: str,
    timeout_seconds: int,
    api_key: str,
    base_url: str,
) -> str:
    payload = json.dumps(
        {
            "model": model,
            "max_tokens": 64,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        base_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    last_error: str | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            last_error = f"Anthropic request failed with HTTP {exc.code}: {detail}"
            if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc
        except urllib.error.URLError as exc:
            last_error = f"Anthropic request failed: {exc}"
            if attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc
    else:
        raise SystemExit(last_error or "Anthropic request failed")

    text = extract_anthropic_response_text(data)
    if text.strip():
        return text

    error = data.get("error")
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        raise SystemExit(f"Anthropic request failed: {error['message']}")

    raise SystemExit("Anthropic request failed: response did not contain output text")


def call_backend(
    backend: str,
    model: str,
    prompt: str,
    context_limit: int,
    timeout_seconds: int,
    openai_api_key: str | None = None,
    openai_base_url: str = OPENAI_DEFAULT_BASE_URL,
    xai_api_key: str | None = None,
    xai_base_url: str = XAI_DEFAULT_BASE_URL,
    anthropic_api_key: str | None = None,
    anthropic_base_url: str = ANTHROPIC_DEFAULT_BASE_URL,
) -> str:
    if backend == "ollama":
        return call_ollama(model, prompt, context_limit, timeout_seconds)
    if backend == "openai":
        if not openai_api_key:
            raise SystemExit("OpenAI backend selected but no API key was resolved.")
        return call_openai_compatible_chat_completions(
            "OpenAI",
            model,
            prompt,
            timeout_seconds,
            openai_api_key,
            openai_base_url,
        )
    if backend == "xai":
        if not xai_api_key:
            raise SystemExit("xAI backend selected but no API key was resolved.")
        return call_openai_compatible_chat_completions(
            "xAI",
            model,
            prompt,
            timeout_seconds,
            xai_api_key,
            xai_base_url,
        )
    if backend == "anthropic":
        if not anthropic_api_key:
            raise SystemExit("Anthropic backend selected but no API key was resolved.")
        return call_anthropic_messages(
            model,
            prompt,
            timeout_seconds,
            anthropic_api_key,
            anthropic_base_url,
        )
    raise SystemExit(f"unsupported backend: {backend}")


def load_temple_runtime_config() -> Dict[str, object]:
    if not TEMPLE_CONFIG_PATH.exists():
        raise SystemExit(f"Temple config missing: {TEMPLE_CONFIG_PATH}. Run `temple` first.")
    try:
        return json.loads(TEMPLE_CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Temple config is invalid: {exc}") from exc


def get_temple_wrapper_path(config: Dict[str, object]) -> Path:
    runtime_name = str(config.get("runtime_name", "ollama")).strip() or "ollama"
    wrapper_path = (Path.home() / ".local" / "bin" / runtime_name).resolve()
    if not wrapper_path.exists():
        raise SystemExit(f"Temple wrapper missing: {wrapper_path}. Run `temple` first.")
    return wrapper_path


def call_temple_wrapper(
    wrapper_path: Path,
    model: str,
    prompt: str,
    context_limit: int,
    timeout_seconds: int,
) -> str:
    env = dict(os.environ)
    env["TEMPLE_CONTEXT_LIMIT"] = str(context_limit)
    env["TEMPLE_TIMEOUT_SECONDS"] = str(timeout_seconds)
    env["TEMPLE_ENABLE_SNAPSHOTS"] = "0"
    completed = subprocess.run(
        [str(wrapper_path), "run", model],
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout_seconds + 15,
    )
    if completed.returncode != 0:
        raise SystemExit(
            "Temple wrapper request failed:\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )
    return completed.stdout


def parse_answer(raw_text: str) -> str:
    text = normalize_answer(raw_text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    return normalize_answer(lines[0])


def exact_match(predicted: str, expected: str) -> bool:
    return normalize_answer(predicted) == normalize_answer(expected)


def citation_hit(citations: Iterable[str], expected_docs: Sequence[str]) -> bool:
    lowered = {item.lower() for item in citations}
    return all(doc.lower() in lowered for doc in expected_docs)


def score_reason(predicted: str, expected: str) -> str:
    normalized_predicted = normalize_answer(predicted)
    normalized_expected = normalize_answer(expected)
    if normalized_predicted == normalized_expected:
        return "normalized output exactly matched normalized expected answer"
    if normalized_predicted == "":
        return "raw output did not contain a non-empty answer line"
    if normalized_predicted == "UNKNOWN":
        return "model returned UNKNOWN and expected answer was different"
    return "normalized output differed from normalized expected answer"


def build_prompt(question_text: str, context: str) -> str:
    return (
        "You answer questions using only the provided context.\n"
        "Copy the final answer exactly from the context when possible.\n"
        "If the answer is missing, reply with UNKNOWN.\n"
        "Reply with only the answer text. No JSON. No explanation. No full sentence.\n"
        "Match the answer type to the question.\n"
        "If the question asks where, answer with the location phrase from the context, not a nearby codename, crate id, or other code.\n"
        "The answer will usually be a code, room id, day id, place name, sequence, or short proper name.\n\n"
        "Example:\n"
        "Question: What alias was kept from the old brief?\n"
        "Context:\n"
        "[doc_x | Example | Alias Line]\n"
        "The alias kept from the old brief was SABLE-12.\n"
        "Answer: SABLE-12\n\n"
        "Example:\n"
        "Question: What room stored the spare crystal?\n"
        "Context:\n"
        "[doc_y | Example | Shelf]\n"
        "The spare relay crystal was stored in ROOM-K7.\n"
        "Answer: ROOM-K7\n\n"
        "Example:\n"
        "Question: Where was the archives compact signed?\n"
        "Context:\n"
        "[doc_z | Example | Charter Link]\n"
        "The archives compact was signed at Slate Reach after the storm season.\n"
        "[doc_z | Example | Codename Slip]\n"
        "The codename written on the separate slip was POLAR-82.\n"
        "Answer: Slate Reach\n\n"
        f"Question: {question_text}\n\n"
        f"Context:\n{context}\n\n"
        "Answer:"
    )


def answer_question(
    backend: str,
    model: str,
    pipeline: str,
    index: RetrievalIndex,
    question: Question,
    max_attempts: int,
    context_limit: int,
    timeout_seconds: int,
    temple_wrapper_path: Path | None = None,
    openai_api_key: str | None = None,
    openai_base_url: str = OPENAI_DEFAULT_BASE_URL,
    xai_api_key: str | None = None,
    xai_base_url: str = XAI_DEFAULT_BASE_URL,
    anthropic_api_key: str | None = None,
    anthropic_base_url: str = ANTHROPIC_DEFAULT_BASE_URL,
) -> Dict[str, object]:
    attempt_logs: List[Dict[str, object]] = []
    total_query_seconds = 0.0
    total_retrieval_seconds = 0.0
    total_prompt_seconds = 0.0
    total_model_seconds = 0.0
    total_scoring_seconds = 0.0

    final_prediction = ""
    final_raw = ""
    final_context_docs: List[str] = []
    final_context = ""
    final_prompt = ""
    final_exact = False
    final_citation_hit = False
    final_score_reason = ""

    for attempt in range(1, max_attempts + 1):
        retrieval_started = time.perf_counter()
        if pipeline == "baseline":
            chunks = baseline_retrieve(index, question.prompt, attempt)
            include_summary = False
        else:
            chunks = temple_retrieve(index, question.prompt, attempt)
            include_summary = True
        retrieval_seconds = time.perf_counter() - retrieval_started

        prompt_started = time.perf_counter()
        context = format_context(chunks, include_summary=include_summary)
        prompt = build_prompt(question.prompt, context)
        prompt_seconds = time.perf_counter() - prompt_started

        model_started = time.perf_counter()
        if pipeline == "temple" and temple_wrapper_path is not None:
            raw_output = call_temple_wrapper(
                temple_wrapper_path,
                model,
                prompt,
                context_limit,
                timeout_seconds,
            )
        else:
            raw_output = call_backend(
                backend,
                model,
                prompt,
                context_limit,
                timeout_seconds,
                openai_api_key=openai_api_key,
                openai_base_url=openai_base_url,
                xai_api_key=xai_api_key,
                xai_base_url=xai_base_url,
                anthropic_api_key=anthropic_api_key,
                anthropic_base_url=anthropic_base_url,
            )
        model_seconds = time.perf_counter() - model_started

        scoring_started = time.perf_counter()
        normalized_output = parse_answer(raw_output)
        exact = exact_match(normalized_output, question.answer)
        context_docs = [chunk.doc_id for chunk in chunks]
        evidence_hit = citation_hit(context_docs, question.evidence)
        reason = score_reason(normalized_output, question.answer)
        scoring_seconds = time.perf_counter() - scoring_started

        attempt_total_seconds = retrieval_seconds + prompt_seconds + model_seconds + scoring_seconds
        total_query_seconds += attempt_total_seconds
        total_retrieval_seconds += retrieval_seconds
        total_prompt_seconds += prompt_seconds
        total_model_seconds += model_seconds
        total_scoring_seconds += scoring_seconds

        attempt_logs.append(
            {
                "attempt": attempt,
                "retrieved_chunk_ids": [chunk.chunk_id for chunk in chunks],
                "retrieved_doc_ids": context_docs,
                "retrieved_context": context,
                "full_prompt": prompt,
                "raw_model_output": raw_output,
                "normalized_output": normalized_output,
                "timing_components": {
                    "retrieval_seconds": retrieval_seconds,
                    "prompt_render_seconds": prompt_seconds,
                    "model_seconds": model_seconds,
                    "scoring_seconds": scoring_seconds,
                    "attempt_total_seconds": attempt_total_seconds,
                },
                "exact": exact,
                "citation_hit": evidence_hit,
                "score_reason": reason,
            }
        )

        final_prediction = normalized_output
        final_raw = raw_output
        final_context_docs = context_docs
        final_context = context
        final_prompt = prompt
        final_exact = exact
        final_citation_hit = evidence_hit
        final_score_reason = reason

        if exact:
            return {
                "attempts_used": attempt,
                "prediction": final_prediction,
                "raw_output": final_raw,
                "context_docs": final_context_docs,
                "retrieved_context": final_context,
                "full_prompt": final_prompt,
                "exact": final_exact,
                "citation_hit": final_citation_hit,
                "score_reason": final_score_reason,
                "attempt_logs": attempt_logs,
                "timing_components": {
                    "query_total_seconds": total_query_seconds,
                    "retrieval_seconds": total_retrieval_seconds,
                    "prompt_render_seconds": total_prompt_seconds,
                    "model_seconds": total_model_seconds,
                    "scoring_seconds": total_scoring_seconds,
                },
            }

    return {
        "attempts_used": max_attempts,
        "prediction": final_prediction,
        "raw_output": final_raw,
        "context_docs": final_context_docs,
        "retrieved_context": final_context,
        "full_prompt": final_prompt,
        "exact": final_exact,
        "citation_hit": final_citation_hit,
        "score_reason": final_score_reason,
        "attempt_logs": attempt_logs,
        "timing_components": {
            "query_total_seconds": total_query_seconds,
            "retrieval_seconds": total_retrieval_seconds,
            "prompt_render_seconds": total_prompt_seconds,
            "model_seconds": total_model_seconds,
            "scoring_seconds": total_scoring_seconds,
        },
    }


def build_corpus_indices(corpus: Corpus) -> Dict[str, Tuple[RetrievalIndex, float]]:
    results = {}

    started = time.perf_counter()
    results["baseline"] = (build_index(build_baseline_chunks(corpus)), time.perf_counter() - started)

    started = time.perf_counter()
    results["temple"] = (build_index(build_temple_chunks(corpus)), time.perf_counter() - started)

    return results


def summarize_pipeline(results: List[Dict[str, object]], ingest_seconds: float) -> Dict[str, float]:
    exact_count = sum(1 for item in results if item["exact"])
    query_seconds = sum(float(item["query_total_seconds"]) for item in results)
    total_seconds = ingest_seconds + query_seconds
    exact_rate = (exact_count / len(results)) * 100.0 if results else 0.0
    citation_rate = (sum(1 for item in results if item["citation_hit"]) / len(results)) * 100.0 if results else 0.0
    avg_attempts = statistics.mean(float(item["attempts"]) for item in results) if results else 0.0
    seconds_per_correct = total_seconds / exact_count if exact_count else float("inf")
    correct_per_minute = (exact_count / total_seconds) * 60.0 if total_seconds and exact_count else 0.0
    return {
        "questions": len(results),
        "exact_count": exact_count,
        "exact_rate": exact_rate,
        "citation_rate": citation_rate,
        "ingest_seconds": ingest_seconds,
        "query_seconds": query_seconds,
        "total_seconds": total_seconds,
        "avg_attempts": avg_attempts,
        "seconds_per_correct": seconds_per_correct,
        "correct_per_minute": correct_per_minute,
    }


def render_summary(run_dir: Path, model: str, aggregated: Dict[str, Dict[str, float]]) -> None:
    summary_path = run_dir / "summary.txt"
    with summary_path.open("w", encoding="utf-8") as handle:
        handle.write("Temple Proof Summary\n")
        handle.write(f"Model: {model}\n")
        handle.write(f"Run: {run_dir.name}\n")
        handle.write(f"Benchmark Mode: {BENCHMARK_MODE}\n\n")
        handle.write(
            f"{'Pipeline':<10} {'Qs':<4} {'Exact%':<8} {'Cite%':<8} {'Ingest':<10} "
            f"{'Query':<10} {'Total':<10} {'AvgTry':<8} {'Sec/Correct':<13} {'Correct/Min':<11}\n"
        )
        for pipeline in ("temple", "baseline"):
            metrics = aggregated[pipeline]
            sec_per_correct = "inf" if math.isinf(metrics["seconds_per_correct"]) else f"{metrics['seconds_per_correct']:.3f}s"
            handle.write(
                f"{pipeline:<10} {int(metrics['questions']):<4} {metrics['exact_rate']:<8.1f} "
                f"{metrics['citation_rate']:<8.1f} {metrics['ingest_seconds']:<10.3f} "
                f"{metrics['query_seconds']:<10.3f} {metrics['total_seconds']:<10.3f} "
                f"{metrics['avg_attempts']:<8.2f} {sec_per_correct:<13} {metrics['correct_per_minute']:<11.2f}\n"
            )


def render_report(run_dir: Path, model: str, rows: List[Dict[str, object]], aggregated: Dict[str, Dict[str, float]]) -> None:
    report_path = run_dir / "report.html"
    with report_path.open("w", encoding="utf-8") as handle:
        handle.write("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n")
        handle.write("<title>Temple Proof Report</title>\n")
        handle.write("<style>")
        handle.write(
            ":root{--bg:#f3efe6;--card:#fffdf8;--line:#d7cfbf;--ink:#1e2430;--muted:#5f6674;"
            "--temple:#17656f;--baseline:#ac4d3f;--pass:#26734d;--fail:#b13d33;}"
            "body{margin:0;font-family:Georgia,serif;background:linear-gradient(180deg,#efe4d0,#f8f5ef);color:var(--ink);}"
            "main{max-width:1120px;margin:0 auto;padding:36px 24px 56px;}"
            ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:18px;margin:24px 0;}"
            ".card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;box-shadow:0 12px 30px rgba(44,34,18,.08);}"
            ".metric{font-size:.84rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;}"
            ".value{font-size:1.9rem;margin:.3rem 0 1rem;}"
            "table{width:100%;border-collapse:collapse;background:var(--card);border-radius:18px;overflow:hidden;}"
            "th,td{padding:12px 14px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;}"
            "th{background:#f2ebdd;font-size:.82rem;text-transform:uppercase;letter-spacing:.05em;}"
            ".pass{color:var(--pass);font-weight:bold;}.fail{color:var(--fail);font-weight:bold;}"
        )
        handle.write("</style></head><body><main>")
        handle.write(
            f"<h1>Temple Proof Report</h1><p>Model: {model}. "
            f"Goal: compare exact-answer speed and correctness for Temple vs baseline as a {BENCHMARK_MODE}.</p>"
        )
        handle.write("<section class=\"grid\">")
        for pipeline in ("temple", "baseline"):
            metrics = aggregated[pipeline]
            color = "var(--temple)" if pipeline == "temple" else "var(--baseline)"
            sec_per_correct = "inf" if math.isinf(metrics["seconds_per_correct"]) else f"{metrics['seconds_per_correct']:.3f}s"
            handle.write("<article class=\"card\">")
            handle.write(f"<h2 style=\"margin:0 0 8px;text-transform:capitalize;color:{color};\">{pipeline}</h2>")
            handle.write(f"<div class=\"metric\">Exact Correct</div><div class=\"value\">{int(metrics['exact_count'])}/{int(metrics['questions'])}</div>")
            handle.write(f"<div class=\"metric\">Exact Match Rate</div><div class=\"value\">{metrics['exact_rate']:.1f}%</div>")
            handle.write(f"<div class=\"metric\">Seconds Per Exact Correct</div><div class=\"value\">{sec_per_correct}</div>")
            handle.write(f"<div class=\"metric\">Correct Answers Per Minute</div><div class=\"value\">{metrics['correct_per_minute']:.2f}</div>")
            handle.write("</article>")
        handle.write("</section>")
        handle.write("<table><thead><tr><th>Pipeline</th><th>Corpus</th><th>Question</th><th>Expected</th><th>Predicted</th><th>Exact</th><th>Attempts</th><th>Seconds</th><th>Evidence Hit</th></tr></thead><tbody>")
        for row in rows:
            handle.write(
                "<tr>"
                f"<td>{row['pipeline']}</td>"
                f"<td>{row['corpus_id']}</td>"
                f"<td>{row['question_id']}</td>"
                f"<td>{row['expected']}</td>"
                f"<td>{row['prediction']}</td>"
                f"<td class=\"{'pass' if row['exact'] else 'fail'}\">{'yes' if row['exact'] else 'no'}</td>"
                f"<td>{row['attempts']}</td>"
                f"<td>{row['query_total_seconds']:.3f}</td>"
                f"<td class=\"{'pass' if row['citation_hit'] else 'fail'}\">{'yes' if row['citation_hit'] else 'no'}</td>"
                "</tr>"
            )
        handle.write("</tbody></table></main></body></html>")


def compute_sha256_for_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def compute_sha256_for_file(path: Path) -> str:
    return compute_sha256_for_bytes(path.read_bytes())


def compute_corpus_manifest(corpora_dir: Path) -> Dict[str, object]:
    corpus_files = []
    total_questions = 0

    for path in sorted(corpora_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        corpus_files.append(
            {
                "filename": path.name,
                "sha256": compute_sha256_for_file(path),
                "corpus_id": data["id"],
                "question_count": len(data["questions"]),
            }
        )
        total_questions += len(data["questions"])

    question_set_identifier = compute_sha256_for_bytes(
        "\n".join(f"{item['filename']}:{item['sha256']}" for item in corpus_files).encode("utf-8")
    )

    return {
        "benchmark_mode": BENCHMARK_MODE,
        "total_corpora": len(corpus_files),
        "total_questions": total_questions,
        "question_set_identifier": question_set_identifier,
        "corpus_files": corpus_files,
    }


def load_publication_freeze(root: Path) -> Dict[str, object]:
    freeze_path = root / FREEZE_FILENAME
    if not freeze_path.exists():
        raise SystemExit(f"publication freeze file missing: {freeze_path}")
    return json.loads(freeze_path.read_text(encoding="utf-8"))


def verify_publication_freeze(current_manifest: Dict[str, object], frozen_manifest: Dict[str, object]) -> None:
    if current_manifest["benchmark_mode"] != frozen_manifest["benchmark_mode"]:
        raise SystemExit("publication freeze mismatch: benchmark mode changed")
    if current_manifest["question_set_identifier"] != frozen_manifest["question_set_identifier"]:
        raise SystemExit("publication freeze mismatch: question set identifier changed")
    if current_manifest["total_questions"] != frozen_manifest["total_questions"]:
        raise SystemExit("publication freeze mismatch: total question count changed")
    if current_manifest["corpus_files"] != frozen_manifest["corpus_files"]:
        raise SystemExit("publication freeze mismatch: corpus files or hashes changed")


def load_corpus_paths(corpora_dir: Path) -> List[Path]:
    corpus_paths = sorted(corpora_dir.glob("*.json"))
    if corpus_paths:
        return corpus_paths

    raise SystemExit(
        "no corpora found in "
        f"{corpora_dir}. Regenerate the full local corpus set with "
        "`python3 proof/regenerate.py corpora`."
    )


def run_cli_command(arguments: List[str]) -> str:
    result = subprocess.run(arguments, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def get_ollama_version() -> str:
    return run_cli_command(["ollama", "--version"])


def get_model_digest(model_name: str) -> str:
    output = run_cli_command(["ollama", "list"])
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[0] == model_name:
            return parts[1]
    raise SystemExit(f"unable to find model digest for {model_name}")


def get_backend_version(
    backend: str,
    openai_base_url: str,
    xai_base_url: str,
    anthropic_base_url: str,
) -> str:
    if backend == "ollama":
        return get_ollama_version()
    if backend == "openai":
        return f"chat-completions:{openai_base_url}"
    if backend == "xai":
        return f"chat-completions:{xai_base_url}"
    if backend == "anthropic":
        return f"messages:{anthropic_base_url}"
    raise SystemExit(f"unsupported backend: {backend}")


def get_backend_model_descriptor(
    backend: str,
    model_name: str,
    openai_base_url: str,
    xai_base_url: str,
    anthropic_base_url: str,
) -> str:
    if backend == "ollama":
        return get_model_digest(model_name)
    if backend == "openai":
        return f"{model_name} @ {openai_base_url}"
    if backend == "xai":
        return f"{model_name} @ {xai_base_url}"
    if backend == "anthropic":
        return f"{model_name} @ {anthropic_base_url}"
    raise SystemExit(f"unsupported backend: {backend}")


def warm_model(
    backend: str,
    model_name: str,
    context_limit: int,
    timeout_seconds: int,
    openai_api_key: str | None = None,
    openai_base_url: str = OPENAI_DEFAULT_BASE_URL,
    xai_api_key: str | None = None,
    xai_base_url: str = XAI_DEFAULT_BASE_URL,
    anthropic_api_key: str | None = None,
    anthropic_base_url: str = ANTHROPIC_DEFAULT_BASE_URL,
) -> None:
    call_backend(
        backend,
        model_name,
        WARMUP_PROMPT,
        context_limit,
        timeout_seconds,
        openai_api_key=openai_api_key,
        openai_base_url=openai_base_url,
        xai_api_key=xai_api_key,
        xai_base_url=xai_base_url,
        anthropic_api_key=anthropic_api_key,
        anthropic_base_url=anthropic_base_url,
    )


def warm_temple_wrapper(
    wrapper_path: Path,
    model_name: str,
    context_limit: int,
    timeout_seconds: int,
) -> None:
    call_temple_wrapper(wrapper_path, model_name, WARMUP_PROMPT, context_limit, timeout_seconds)


def render_audit_samples(run_dir: Path, rows: List[Dict[str, object]]) -> None:
    paired: Dict[Tuple[str, str], Dict[str, Dict[str, object]]] = {}
    for row in rows:
        paired.setdefault((row["corpus_id"], row["question_id"]), {})[row["pipeline"]] = row

    audit_path = run_dir / "AUDIT_SAMPLES.md"
    with audit_path.open("w", encoding="utf-8") as handle:
        handle.write("# Audit Samples\n\n")
        handle.write("| Corpus / Question | Question | Expected | Baseline Answer | Baseline Score | Temple Answer | Temple Score | Why |\n")
        handle.write("| --- | --- | --- | --- | --- | --- | --- | --- |\n")
        for key in sorted(paired)[:AUDIT_SAMPLE_COUNT]:
            baseline = paired[key]["baseline"]
            temple = paired[key]["temple"]
            why = (
                f"Baseline: {baseline['score_reason']}. "
                f"Temple: {temple['score_reason']}."
            )
            handle.write(
                f"| `{baseline['question_id']}` | {baseline['question']} | `{baseline['expected']}` | "
                f"`{baseline['prediction']}` | `{'PASS' if baseline['exact'] else 'FAIL'}` | "
                f"`{temple['prediction']}` | `{'PASS' if temple['exact'] else 'FAIL'}` | {why} |\n"
            )


def write_run_metadata(run_dir: Path, metadata: Dict[str, object]) -> None:
    (run_dir / "RUN_METADATA.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Temple proof harness for baseline vs Temple retrieval.")
    parser.add_argument("--backend", choices=("ollama", "openai", "xai", "anthropic"), default="ollama", help="Model backend to evaluate.")
    parser.add_argument("--model", default="qwen2.5:0.5b", help="Local Ollama model to use.")
    parser.add_argument("--max-attempts", type=int, default=3, help="Maximum retries per question.")
    parser.add_argument("--context-limit", type=int, default=DEFAULT_CONTEXT_LIMIT, help="Pinned Ollama num_ctx setting.")
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS, help="Per-request timeout for Ollama calls.")
    parser.add_argument("--publication-mode", action="store_true", help="Fail if the frozen publication corpus set has changed.")
    parser.add_argument("--openai-key-file", help="Path to a file containing the OpenAI API key.")
    parser.add_argument("--openai-base-url", default=OPENAI_DEFAULT_BASE_URL, help="OpenAI Chat Completions base URL.")
    parser.add_argument("--xai-key-file", help="Path to a file containing the xAI API key.")
    parser.add_argument("--xai-base-url", default=XAI_DEFAULT_BASE_URL, help="xAI Chat Completions base URL.")
    parser.add_argument("--anthropic-key-file", help="Path to a file containing the Anthropic API key.")
    parser.add_argument("--anthropic-base-url", default=ANTHROPIC_DEFAULT_BASE_URL, help="Anthropic Messages base URL.")
    parser.add_argument(
        "--installed-temple",
        action="store_true",
        help="Run the Temple side through the installed Temple wrapper instead of the internal shortcut.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    corpora_dir = root / "corpora"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = root / "results" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    corpus_paths = load_corpus_paths(corpora_dir)
    corpus_manifest = compute_corpus_manifest(corpora_dir)
    if args.publication_mode:
        frozen_manifest = load_publication_freeze(root)
        verify_publication_freeze(corpus_manifest, frozen_manifest)

    if args.backend in {"openai", "xai", "anthropic"} and args.installed_temple:
        raise SystemExit(
            f"{args.backend} backend broadening is currently supported through the proof harness path only. "
            f"Do not combine --backend {args.backend} with --installed-temple."
        )

    corpora = [load_corpus(path) for path in corpus_paths]
    temple_config = load_temple_runtime_config() if args.installed_temple else None
    temple_wrapper_path = get_temple_wrapper_path(temple_config) if temple_config is not None else None
    openai_api_key = resolve_provider_api_key("openai", args.openai_key_file) if args.backend == "openai" else None
    xai_api_key = resolve_provider_api_key("xai", args.xai_key_file) if args.backend == "xai" else None
    anthropic_api_key = resolve_provider_api_key("anthropic", args.anthropic_key_file) if args.backend == "anthropic" else None

    run_metadata = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "benchmark_mode": BENCHMARK_MODE,
        "publication_mode": args.publication_mode,
        "backend": args.backend,
        "model_name": args.model,
        "model_digest": get_backend_model_descriptor(
            args.backend,
            args.model,
            args.openai_base_url,
            args.xai_base_url,
            args.anthropic_base_url,
        ),
        "backend_version": get_backend_version(
            args.backend,
            args.openai_base_url,
            args.xai_base_url,
            args.anthropic_base_url,
        ),
        "temperature": 0,
        "context_limit": args.context_limit,
        "timeout_seconds": args.timeout_seconds,
        "max_attempts": args.max_attempts,
        "question_set_identifier": corpus_manifest["question_set_identifier"],
        "total_corpora": corpus_manifest["total_corpora"],
        "total_questions": corpus_manifest["total_questions"],
        "corpus_identifiers": [item["corpus_id"] for item in corpus_manifest["corpus_files"]],
        "corpus_files": corpus_manifest["corpus_files"],
        "freeze_file": str((root / FREEZE_FILENAME).resolve()) if args.publication_mode else None,
        "order_control_method": "one unmeasured warmup call before timing, then deterministic alternating pipeline order by corpus index",
        "timing_policy": {
            "ingest_included": "chunk building + index building for every corpus",
            "query_included": "retrieval + context rendering + prompt rendering + model call + parsing/scoring for every attempt",
            "excluded": "one warmup call, metadata writing, report rendering, audit file writing",
        },
        "comparison_target": BENCHMARK_MODE,
        "temple_execution_path": "installed-wrapper" if args.installed_temple else "internal-proof-shortcut",
        "baseline_execution_path": (
            "direct-ollama-api"
            if args.backend == "ollama"
            else (
                "openai-chat-completions-api"
                if args.backend == "openai"
                else ("xai-chat-completions-api" if args.backend == "xai" else "anthropic-messages-api")
            )
        ),
        "temple_wrapper_path": str(temple_wrapper_path) if temple_wrapper_path is not None else None,
        "temple_runtime_config_path": str(TEMPLE_CONFIG_PATH.resolve()) if args.installed_temple else None,
        "openai_base_url": args.openai_base_url if args.backend == "openai" else None,
        "xai_base_url": args.xai_base_url if args.backend == "xai" else None,
        "anthropic_base_url": args.anthropic_base_url if args.backend == "anthropic" else None,
        "pipeline_order_by_corpus": [],
    }

    warm_model(
        args.backend,
        args.model,
        args.context_limit,
        args.timeout_seconds,
        openai_api_key=openai_api_key,
        openai_base_url=args.openai_base_url,
        xai_api_key=xai_api_key,
        xai_base_url=args.xai_base_url,
        anthropic_api_key=anthropic_api_key,
        anthropic_base_url=args.anthropic_base_url,
    )
    if temple_wrapper_path is not None:
        warm_temple_wrapper(temple_wrapper_path, args.model, args.context_limit, args.timeout_seconds)
        run_metadata["order_control_method"] = (
            "one unmeasured direct warmup call and one unmeasured Temple wrapper warmup call before timing, "
            "then deterministic alternating pipeline order by corpus index"
        )

    rows: List[Dict[str, object]] = []
    pipeline_rows: Dict[str, List[Dict[str, object]]] = {"baseline": [], "temple": []}
    pipeline_ingest_totals: Dict[str, float] = {"baseline": 0.0, "temple": 0.0}

    audit_log_path = run_dir / "per_question_logs.jsonl"
    with audit_log_path.open("w", encoding="utf-8") as audit_handle:
        for corpus_index, corpus in enumerate(corpora):
            indices = build_corpus_indices(corpus)
            pipeline_order = ["baseline", "temple"] if corpus_index % 2 == 0 else ["temple", "baseline"]
            run_metadata["pipeline_order_by_corpus"].append(
                {"corpus_id": corpus.corpus_id, "order": pipeline_order}
            )

            for pipeline_position, pipeline in enumerate(pipeline_order, start=1):
                index, ingest_seconds = indices[pipeline]
                pipeline_ingest_totals[pipeline] += ingest_seconds

                for question in corpus.questions:
                    result = answer_question(
                        args.backend,
                        args.model,
                        pipeline,
                        index,
                        question,
                        args.max_attempts,
                        args.context_limit,
                        args.timeout_seconds,
                        temple_wrapper_path=temple_wrapper_path,
                        openai_api_key=openai_api_key,
                        openai_base_url=args.openai_base_url,
                        xai_api_key=xai_api_key,
                        xai_base_url=args.xai_base_url,
                        anthropic_api_key=anthropic_api_key,
                        anthropic_base_url=args.anthropic_base_url,
                    )

                    row = {
                        "pipeline": pipeline,
                        "corpus_id": corpus.corpus_id,
                        "question_id": question.question_id,
                        "question": question.prompt,
                        "expected": question.answer,
                        "prediction": result["prediction"],
                        "exact": result["exact"],
                        "attempts": result["attempts_used"],
                        "query_total_seconds": result["timing_components"]["query_total_seconds"],
                        "retrieval_seconds": result["timing_components"]["retrieval_seconds"],
                        "prompt_render_seconds": result["timing_components"]["prompt_render_seconds"],
                        "model_seconds": result["timing_components"]["model_seconds"],
                        "scoring_seconds": result["timing_components"]["scoring_seconds"],
                        "citation_hit": result["citation_hit"],
                        "score_reason": result["score_reason"],
                    }
                    rows.append(row)
                    pipeline_rows[pipeline].append(row)

                    audit_record = {
                        "run_id": run_id,
                        "benchmark_mode": BENCHMARK_MODE,
                        "publication_mode": args.publication_mode,
                        "pipeline": pipeline,
                        "pipeline_position_for_corpus": pipeline_position,
                        "corpus_id": corpus.corpus_id,
                        "question_id": question.question_id,
                        "question": question.prompt,
                        "expected_answer_raw": question.answer,
                        "expected_answer_normalized": normalize_answer(question.answer),
                        "evidence": question.evidence,
                        "raw_model_output": result["raw_output"],
                        "normalized_output": result["prediction"],
                        "retrieved_context": result["retrieved_context"],
                        "full_prompt": result["full_prompt"],
                        "retrieved_doc_ids": result["context_docs"],
                        "score_result": {
                            "exact": result["exact"],
                            "citation_hit": result["citation_hit"],
                            "score_reason": result["score_reason"],
                        },
                        "timing_components": {
                            "corpus_ingest_seconds": ingest_seconds,
                            **result["timing_components"],
                        },
                        "attempt_logs": result["attempt_logs"],
                    }
                    audit_handle.write(json.dumps(audit_record) + "\n")

    aggregated = {
        pipeline: summarize_pipeline(pipeline_rows[pipeline], pipeline_ingest_totals[pipeline])
        for pipeline in ("temple", "baseline")
    }

    results_payload = {
        "benchmark_mode": BENCHMARK_MODE,
        "publication_mode": args.publication_mode,
        "question_set_identifier": corpus_manifest["question_set_identifier"],
        "rows": rows,
        "aggregated": aggregated,
    }
    (run_dir / "results.json").write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")

    write_run_metadata(run_dir, run_metadata)
    render_summary(run_dir, args.model, aggregated)
    render_report(run_dir, args.model, rows, aggregated)
    render_audit_samples(run_dir, rows)

    print(f"Temple proof results written to {run_dir}")
    print(f"Summary: {run_dir / 'summary.txt'}")
    print(f"Report: {run_dir / 'report.html'}")
    print(f"Run metadata: {run_dir / 'RUN_METADATA.json'}")
    print(f"Per-question audit log: {audit_log_path}")


if __name__ == "__main__":
    main()
