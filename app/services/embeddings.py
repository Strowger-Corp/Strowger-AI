"""Embeddings and vector store modules — moved from src/embeddings.py and src/vector_store.py."""
from typing import List, Dict, Any, Optional
import hashlib


class MockEmbedder:
    """Mock embedder using deterministic hashing.
    
    Perfect for dev/testing - no downloads, no API calls, reproducible.
    Embeddings are fake but consistent for each text.
    """

    def __init__(self, model_name: str = "mock"):
        self.model_name = model_name
        self.dimension = 384  # Mimic real embedder dimension

    def embed_text(self, text: str) -> List[float]:
        """Generate deterministic embedding (fake but consistent).
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats representing text embedding
        """
        hash_obj = hashlib.sha256(text.lower().encode())
        hash_bytes = hash_obj.digest()
        
        embedding = []
        for i in range(self.dimension):
            byte_val = hash_bytes[i % len(hash_bytes)]
            embedding.append((byte_val / 127.5) - 1.0)
        
        return embedding

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts at once."""
        return [self.embed_text(text) for text in texts]


class RealEmbedder:
    """Real embedder using sentence-transformers (semantic embeddings)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError("sentence-transformers required. Install with: pip install sentence-transformers")
        
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.dimension = self.model.get_sentence_embedding_dimension()

    def embed_text(self, text: str) -> List[float]:
        embedding = self.model.encode(text, convert_to_tensor=False)
        return embedding.tolist()

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        embeddings = self.model.encode(texts, convert_to_tensor=False)
        return [e.tolist() for e in embeddings]


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = sum(a * a for a in vec1) ** 0.5
    norm2 = sum(b * b for b in vec2) ** 0.5
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    sim = dot_product / (norm1 * norm2)
    return max(0.0, min(1.0, (sim + 1) / 2))


class MockVectorStore:
    """In-memory vector store using mock embeddings (dev mode)."""

    def __init__(self, embedder):
        self.embedder = embedder
        self.items = []

    def add_items(self, items: List[Dict[str, Any]]):
        """Add items to the vector store."""
        for item in items:
            text = item.get("text", "")
            embedding = self.embedder.embed_text(text)
            self.items.append({
                "id": item.get("id"),
                "text": text,
                "embedding": embedding,
                "metadata": item,
            })

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Search for similar items by semantic similarity."""
        query_embedding = self.embedder.embed_text(query)
        
        scored = []
        for item in self.items:
            similarity = cosine_similarity(query_embedding, item["embedding"])
            scored.append((similarity, item))
        
        scored.sort(key=lambda x: x[0], reverse=True)
        
        results = []
        for sim, item in scored[:top_k]:
            result = dict(item["metadata"])
            result["_embedding_score"] = round(sim, 4)
            results.append(result)
        
        return results


class ChromaVectorStore:
    """Chroma-based vector store for persistent semantic search."""

    def __init__(self, embedder, collection_name: str = "recommendations"):
        try:
            import chromadb
        except ImportError:
            raise ImportError("chromadb required. Install with: pip install chromadb")
        
        self.embedder = embedder
        self.client = chromadb.Client()
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )

    def add_items(self, items: List[Dict[str, Any]]):
        """Add items to Chroma collection."""
        texts = [item.get("text", "") for item in items]
        ids = [str(item.get("id")) for item in items]
        metadatas = [{k: v for k, v in item.items() if k not in ["id", "text"]} 
                     for item in items]
        
        embeddings = self.embedder.embed_batch(texts)
        
        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=texts
        )

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Search for similar items using Chroma."""
        query_embedding = self.embedder.embed_text(query)
        
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )
        
        formatted = []
        if results["ids"] and len(results["ids"]) > 0:
            for i, item_id in enumerate(results["ids"][0]):
                distance = results["distances"][0][i]
                similarity = 1 - distance
                metadata = results["metadatas"][0][i] if results["metadatas"] else {}
                result = dict(metadata)
                result["id"] = item_id
                result["text"] = results["documents"][0][i]
                result["_embedding_score"] = round(max(0, similarity), 4)
                formatted.append(result)
        
        return formatted

__all__ = ["MockEmbedder", "RealEmbedder", "cosine_similarity", "MockVectorStore", "ChromaVectorStore"]
