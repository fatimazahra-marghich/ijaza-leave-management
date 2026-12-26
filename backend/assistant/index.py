"""Embeddings e5 et base vectorielle Chroma (adapté de rag-eniad/src/embed.py et search.py)."""
import threading

from django.conf import settings

NOM_MODELE = "intfloat/multilingual-e5-small"
NOM_COLLECTION = "ijaza_regles"

_verrou = threading.Lock()
_modele = None
_client = None


def charger_modele():
    """Charge le modèle une seule fois, au premier appel (et non au démarrage de Django)."""
    global _modele
    if _modele is None:
        with _verrou:
            if _modele is None:
                from sentence_transformers import SentenceTransformer
                _modele = SentenceTransformer(NOM_MODELE, device="cpu")
    return _modele


def vectoriser_passages(textes: list[str]) -> list[list[float]]:
    # Le modèle e5 attend le préfixe "passage: " pour les documents...
    return charger_modele().encode(
        [f"passage: {t}" for t in textes], normalize_embeddings=True, batch_size=32,
    ).tolist()


def vectoriser_question(question: str) -> list[float]:
    # ... et "query: " pour les questions.
    return charger_modele().encode(f"query: {question}", normalize_embeddings=True).tolist()


def _client_chroma():
    global _client
    if _client is None:
        with _verrou:
            if _client is None:
                import chromadb
                _client = chromadb.PersistentClient(
                    path=str(settings.ASSISTANT_CHROMA_DIR),
                    settings=chromadb.Settings(anonymized_telemetry=False),
                )
    return _client


def obtenir_collection():
    return _client_chroma().get_or_create_collection(
        NOM_COLLECTION, configuration={"hnsw": {"space": "cosine"}},
    )


def reconstruire(morceaux: list[dict]) -> int:
    """Remplace tout l'index. Relancer l'ingestion ne crée donc aucun doublon."""
    # Vecteurs calculés avant la suppression : en cas d'échec, l'ancien index reste intact.
    vecteurs = vectoriser_passages([m["texte"] for m in morceaux])
    noms = [c if isinstance(c, str) else c.name for c in _client_chroma().list_collections()]
    if NOM_COLLECTION in noms:
        _client_chroma().delete_collection(NOM_COLLECTION)
    collection = obtenir_collection()
    collection.add(
        ids=[m["id"] for m in morceaux],
        embeddings=vecteurs,
        documents=[m["texte"] for m in morceaux],
        metadatas=[{"source": m["source"], "page": m["page"], "index": m["index"]}
                   for m in morceaux],
    )
    return collection.count()


def index_vide() -> bool:
    return obtenir_collection().count() == 0


def rechercher(question: str, k: int) -> list[dict]:
    """Passages les plus proches, du meilleur au moins bon (score = similarité cosinus)."""
    res = obtenir_collection().query(
        query_embeddings=[vectoriser_question(question)],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )
    return [
        {"texte": doc, "source": meta["source"], "page": meta["page"], "score": 1 - dist}
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]
