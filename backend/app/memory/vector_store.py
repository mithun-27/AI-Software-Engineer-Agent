import os
import json
import math
from typing import List, Dict, Any, Tuple
import logging

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

logger = logging.getLogger(__name__)

def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two vectors."""
    if len(v1) != len(v2) or not v1:
        return 0.0
    if HAS_NUMPY:
        arr1 = np.array(v1, dtype=np.float32)
        arr2 = np.array(v2, dtype=np.float32)
        norm1 = np.linalg.norm(arr1)
        norm2 = np.linalg.norm(arr2)
        if norm1 == 0.0 or norm2 == 0.0:
            return 0.0
        return float(np.dot(arr1, arr2) / (norm1 * norm2))
    else:
        # Pure python fallback
        dot_product = sum(a * b for a, b in zip(v1, v2))
        norm_a = math.sqrt(sum(a * a for a in v1))
        norm_b = math.sqrt(sum(b * b for b in v2))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot_product / (norm_a * norm_b)


class VectorStore:
    def __init__(self, project_path: str):
        self.project_path = os.path.abspath(project_path)
        self.index_file = os.path.join(self.project_path, ".ai_vector_index.json")
        self.entries: List[Dict[str, Any]] = []
        self.load_index()

    def load_index(self):
        """Loads index entries from local project store."""
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    self.entries = json.load(f)
                logger.info(f"Loaded {len(self.entries)} code chunks from index.")
            except Exception as e:
                logger.error(f"Failed to load vector index: {e}")
                self.entries = []
        else:
            self.entries = []

    def save_index(self):
        """Persists the current vector index to JSON file."""
        try:
            with open(self.index_file, "w", encoding="utf-8") as f:
                json.dump(self.entries, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save vector index: {e}")

    def add_chunk(self, file_path: str, chunk_content: str, embedding: List[float], metadata: Dict[str, Any] = None):
        """Adds a chunk to the vector database."""
        # Find if duplicate file path and chunk index exists to replace or append
        rel_path = os.path.relpath(file_path, self.project_path)
        metadata = metadata or {}
        
        self.entries.append({
            "rel_path": rel_path,
            "content": chunk_content,
            "embedding": embedding,
            "metadata": metadata
        })

    def clear(self):
        """Wipes the index."""
        self.entries = []
        if os.path.exists(self.index_file):
            try:
                os.remove(self.index_file)
            except Exception:
                pass

    def search(self, query_embedding: List[float], k: int = 5) -> List[Dict[str, Any]]:
        """
        Computes cosine similarity of query against index.
        Returns top-k closest matches.
        """
        if not self.entries or not query_embedding:
            return []

        scored_entries = []
        for entry in self.entries:
            sim = cosine_similarity(query_embedding, entry["embedding"])
            scored_entries.append((sim, entry))

        # Sort descending by similarity
        scored_entries.sort(key=lambda x: x[0], reverse=True)
        
        results = []
        for score, entry in scored_entries[:k]:
            results.append({
                "rel_path": entry["rel_path"],
                "content": entry["content"],
                "similarity": score,
                "metadata": entry.get("metadata", {})
            })
            
        return results

    def chunk_file_content(self, content: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Splits file content into overlapping string blocks."""
        chunks = []
        lines = content.splitlines()
        
        current_chunk = []
        current_size = 0
        
        for line in lines:
            current_chunk.append(line)
            current_size += len(line) + 1
            if current_size >= chunk_size:
                chunks.append("\n".join(current_chunk))
                # Keep some lines for overlap
                overlap_lines = max(1, int(len(current_chunk) * (overlap / chunk_size)))
                current_chunk = current_chunk[-overlap_lines:]
                current_size = sum(len(l) + 1 for l in current_chunk)
                
        if current_chunk:
            chunks.append("\n".join(current_chunk))
            
        return chunks

    def index_project(self, llm_client: Any, exclude_dirs: List[str] = None):
        """Scans workspace directory, chunks files, and populates index."""
        self.clear()
        exclude_dirs = exclude_dirs or [".git", "__pycache__", ".venv", "venv", "node_modules", ".ai_vector_index.json"]
        
        for root, dirs, files in os.walk(self.project_path):
            # Prune directory trees
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for file in files:
                if file in exclude_dirs or file.endswith((".pyc", ".db", ".json", ".png", ".jpg", ".zip", ".tar.gz")):
                    continue
                    
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        
                    if not content.strip():
                        continue
                        
                    chunks = self.chunk_file_content(content)
                    for i, chunk in enumerate(chunks):
                        embedding = llm_client.generate_embedding(chunk)
                        self.add_chunk(
                            file_path=file_path,
                            chunk_content=chunk,
                            embedding=embedding,
                            metadata={"chunk_index": i, "total_chunks": len(chunks)}
                        )
                except Exception as e:
                    logger.error(f"Could not index file {file_path}: {e}")
                    
        self.save_index()
